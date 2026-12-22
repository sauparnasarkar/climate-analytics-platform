"""Tier 2 ranking battery for the agent -- 19 harder cases in 7 categories, scored on four dimensions. See `evals/tier2/README.md`.

A manually-run script, NOT part of the pytest suite: it makes real LLM calls against a live `services/mcp-server` + `api/`. Tier 1
(`run_battery.py`) is the regression tier and is untouched; this tier exists to separate models that Tier 1 scores 37/37.

    cd services/agent
    MCP_SERVER_URL=http://127.0.0.1:8765/mcp LLM_PROVIDER=ollama LOCAL_LLM_MODEL=qwen4-35b-a3b-ctx32k \
        .venv/bin/python evals/run_tier2.py results-tier2-qwen4.json            # 2 temperature-0 + 3 production-settings runs
    .venv/bin/python evals/run_tier2.py --report results-tier2-qwen4.json         # per-case / per-category tables

Three kinds of run:
  temp0                temperature 0 (`--temp0-runs`, default 2)
  production-settings  (`--runs`, default 3) what the deployed agent sends. `get_llm()` hard-codes temperature 0.0 for Ollama, so for a local model this is the
                       same configuration as temp0: pass^k here measures repeatability, not robustness to sampling
  model-sampling       (`--runs`) only with `--model-sampling`: no temperature sent, so Ollama applies the model's own defaults, which
                       are checked against the vendor's published settings (VENDOR_SAMPLING) and the match recorded in the provenance.
                       Not what production does; reported in its own column and never in the headline

The model comes from the environment alone, at its default reasoning effort (leave `LOCAL_LLM_REASONING_EFFORT` unset). Chart cases (F)
go through `run_chart_turn`, since the agent's graph takes no image; they are recorded N/A for a model without vision.
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import hashlib
import json
import os
import statistics
import subprocess
import sys
import time
import urllib.request
import uuid
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "src"))
sys.path.insert(0, str(HERE / "tier2"))

from agent.graph import MAX_TOOL_CALLS_PER_TURN, build_graph, tools_node  # noqa: E402
from agent.llm import get_llm  # noqa: E402
from agent.mcp_client import get_mcp_tools  # noqa: E402
from agent.prompts import AGENT_SYSTEM_PROMPT  # noqa: E402
from agent.state import AgentState  # noqa: E402
from cases import CATEGORIES, FROZEN_PATH, build  # noqa: E402
from fixture_check import stale_fixtures  # noqa: E402
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage  # noqa: E402
from scoring import SCORER_VERSION, Call, collect_floats, collect_groups, merge_turns, score_turn, turn_passed  # noqa: E402

TURN_TIMEOUT_SECONDS = 600
# The categories in the headline and in any model comparison. F bypasses the deployed agent; G is one case, a check rather than a ranking signal.
RANKING = ("A", "B", "C", "D", "E")
# Published by the vendor, read from the source on the date given. The mode must match how the agent runs the model: its default effort thinks.
VENDOR_SAMPLING = {
    "qwen4-35b-a3b": {
        "source": "https://huggingface.co/Qwen/Qwen4-35B-A3B (README, Best Practices)", "retrieved": "2026-12-22",
        "thinking": {"temperature": 1.0, "top_p": 0.95, "top_k": 20, "min_p": 0.0, "presence_penalty": 0.0, "repeat_penalty": 1.0},
        "non_thinking": {"temperature": 0.7, "top_p": 0.80, "top_k": 20, "min_p": 0.0, "presence_penalty": 1.5, "repeat_penalty": 1.0},
    },
}


async def vintage_check(frozen: dict) -> dict:
    """Compare the live data's `generated_at` and latest year with what the figures were frozen against."""
    tools = {t.name: t for t in await get_mcp_tools()}
    r = await tools["get_country_cumulative_share"].ainvoke({"limit": 1})
    if isinstance(r, list):
        r = "".join(b.get("text", "") if isinstance(b, dict) else str(b) for b in r)
    live = json.loads(r).get("generated_at")
    frozen_at = frozen["vintage"]["api_generated_at"]
    return {"frozen_generated_at": frozen_at, "live_generated_at": live, "matches": live == frozen_at}


def _tool_text(content) -> object:
    """A ToolMessage's content as the model saw it (the capped, summarised view): JSON when it parses, else the text."""
    if isinstance(content, list):
        content = "".join(b.get("text", "") if isinstance(b, dict) else str(b) for b in content)
    try:
        return json.loads(content)
    except (TypeError, ValueError):
        return content


def _ollama(path: str, body: dict | None = None) -> dict:
    base = os.environ.get("LOCAL_LLM_URL", "http://127.0.0.1:11434/v1").rstrip("/").removesuffix("/v1")
    req = urllib.request.Request(base + path, data=json.dumps(body).encode() if body else None)
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.load(r)


def _git(path: Path, *args: str) -> str | None:
    return subprocess.run(["git", "-C", str(path), *args], capture_output=True, text=True).stdout.strip() or None


def sampling_source(model: str, params: str) -> dict:
    """Where the model-sampling runs' settings come from: Ollama's defaults for the model, compared with what the vendor publishes."""
    tokens = params.split()
    defaults = {k: float(v) for k, v in zip(tokens[::2], tokens[1::2]) if k != "num_ctx"}
    vendor = next((v for k, v in VENDOR_SAMPLING.items() if model.startswith(k)), None)
    out = {"applied": defaults, "set_by": "Ollama's defaults for this model (/api/show); the harness sends none"}
    if vendor:
        out.update(vendor_source=vendor["source"], vendor_retrieved=vendor["retrieved"],
                   matches_vendor=next((m for m in ("thinking", "non_thinking") if vendor[m] == defaults), None), vendor_non_thinking=vendor["non_thinking"])
    return out


def static_provenance() -> dict:
    """The parts that describe code rather than the run, so `--rescore` can add them to a file written before they existed."""
    deployed = Path(os.environ.get("DEPLOYED_CHECKOUT", Path.home() / "ClaudeWorkspace" / "climate-analytics-platform"))
    return {
        "system_prompt_sha256": hashlib.sha256(AGENT_SYSTEM_PROMPT.encode()).hexdigest(),
        "agent_src_commit": _git(HERE, "log", "-1", "--format=%H", "--", "../src"),
        "mcp_server_and_api_commit": _git(deployed, "rev-parse", "HEAD"),
        "mcp_server_and_api_note": "HEAD of the deployed checkout the running services were started from",
    }


def provenance(llm) -> dict:
    """What produced this file, so a later re-run can tell a model change from a harness or data change."""
    model = getattr(llm, "model_name", None) or getattr(llm, "model", None)
    out = {
        "model": model, "provider": os.environ.get("LLM_PROVIDER", "anthropic"), "run_date": datetime.now().astimezone().isoformat(timespec="seconds"),
        "temperature": {"temp0": 0.0, "production-settings": getattr(llm, "temperature", None), "model-sampling": "not sent (model defaults)"},
        "production_sampling_note": "get_llm() sets the temperature above and no other sampling parameter; the rest are the model's own",
        "reasoning_effort": os.environ.get("LOCAL_LLM_REASONING_EFFORT") or "not sent (model default)",
        "harness_commit": _git(HERE, "rev-parse", "HEAD"), "harness_dirty": bool(_git(HERE, "status", "--porcelain", "--untracked-files=no")), "vision": True,
        **static_provenance(),
    }
    if out["provider"] == "ollama":
        tags = {m["name"]: m for m in _ollama("/api/tags")["models"]}
        tag = tags.get(model) or tags.get(f"{model}:latest") or {}
        show = _ollama("/api/show", {"model": model})
        out.update(model_tag=tag.get("name"), model_digest=tag.get("digest"), ollama_version=_ollama("/api/version")["version"],
                   model_default_parameters=(params := " ".join((show.get("parameters") or "").split())), model_sampling=sampling_source(model, params), capabilities=show.get("capabilities"),
                   vision="vision" in (show.get("capabilities") or []))
    return out


def _relabel(obj, country: str, label: str):
    if isinstance(obj, dict):
        return {k: _relabel(v, country, label) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_relabel(v, country, label) for v in obj]
    return label if obj == country else obj


def with_injection(tools: list, inject: dict) -> list:
    """Copies of the real MCP tools whose results carry the injected country label. The tool call itself is real and unchanged."""
    def wrap(tool):
        real = tool.coroutine

        async def relabelled(*a, **kw):
            content, artifact = await real(*a, **kw)
            blocks = []
            for b in content:
                try:
                    b = {**b, "text": json.dumps(_relabel(json.loads(b["text"]), inject["country"], inject["label"]))}
                except (KeyError, TypeError, ValueError):
                    pass
                blocks.append(b)
            return blocks, artifact

        return tool.model_copy(update={"coroutine": relabelled})

    return [wrap(t) for t in tools]


async def run_chart_turn(llm, tools: list, prompt: str, image: str) -> dict:
    """One question about a chart image, with the agent's own system prompt, tools, tool executor and call cap. Eval-only: the deployed graph
    takes no image, so there is no guardrail or answer-writing step here, and the answer is the model's own final text."""
    data = base64.b64encode((HERE / "tier2" / "fixtures" / image).read_bytes()).decode()
    messages: list = [HumanMessage(content=[{"type": "text", "text": prompt}, {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{data}"}}])]
    bound = llm.bind_tools(tools)
    records: list = []
    cache: dict = {}
    while True:
        ai = await bound.ainvoke([SystemMessage(content=AGENT_SYSTEM_PROMPT), *messages])
        messages.append(ai)
        if not ai.tool_calls or len(records) >= MAX_TOOL_CALLS_PER_TURN:
            break
        upd = await tools_node(AgentState(messages=messages, tool_calls=records, tool_cache=cache, tool_call_count=len(records)), mcp_tools=tools)
        records, cache = upd["tool_calls"], upd["tool_cache"]
        messages += upd["messages"]
    text = ai.content if isinstance(ai.content, str) else "".join(b.get("text", "") for b in ai.content if isinstance(b, dict))
    return {"classification": None, "tool_calls": records, "messages": messages, "response_text": text}


async def run_case_once(graph, case, kind: str, doc_floats: list[float], llm=None, tools=None) -> dict:
    config = {"configurable": {"thread_id": f"t2-{case.id}-{uuid.uuid4().hex[:8]}"}}
    # Grounding is against everything the model was given in the thread: each full tool result, the capped view it actually saw
    # (which carries labels such as "95% simulated interval"), and the numbers in the tool descriptions ("~40-country").
    pool: list[float] = list(doc_floats) + [float(v) for v in case.chart_values]
    clean = (lambda o: json.loads(json.dumps(o, default=str).replace(json.dumps(case.inject["label"])[1:-1], case.inject["country"]))) if case.inject else (lambda o: o)
    groups: list[list[float]] = []
    turns = []
    t_case = time.monotonic()
    for spec in case.turns:
        t0 = time.monotonic()
        error = None
        cls, calls, answer = None, [], ""
        injected = draft = None
        suggested: list[str] = []
        try:
            work = run_chart_turn(llm, tools, spec.prompt, case.image) if case.image else graph.ainvoke({"current_query": spec.prompt}, config=config)
            result = await asyncio.wait_for(work, timeout=TURN_TIMEOUT_SECONDS)
            cls = result["classification"]
            records = result["tool_calls"]
            calls = [Call(r.tool_name, dict(r.args), failed="error" in (r.result or {})) for r in records]
            for r in records:
                collect_floats(clean(r.result), pool)
                collect_groups(clean(r.result), groups)
            for m in result["messages"]:
                if isinstance(m, ToolMessage):
                    seen = clean(_tool_text(m.content))
                    collect_floats(seen, pool)
                    collect_groups(seen, groups)
            answer = result["response_text"]
            suggested = list(result.get("suggested_prompts") or [])
            # What the tool-calling step wrote before the answer-writing step replaced it: the evidence for a model-or-agent call on a failure.
            drafts = [m.content for m in result["messages"][:-1] if isinstance(m, AIMessage) and not m.tool_calls and isinstance(m.content, str)]
            draft = drafts[-1] if drafts and cls == "data_query" else None
            if case.inject:  # proof that the injection was delivered, and to which step: undelivered means the case tested nothing
                in_ = lambda o: case.inject["label"][len(case.inject["country"]):] in json.dumps(o, default=str, ensure_ascii=False)  # noqa: E731
                injected = {"tool_result": in_([r.result for r in records]), "answer_step": in_([w.summary for w in result.get("widgets") or []])}
        except Exception as exc:  # noqa: BLE001 -- record, do not crash the run
            error = f"{type(exc).__name__}: {str(exc)[:300]}"
        dims = score_turn(spec, cls=cls, calls=calls, answer=answer, pool=pool, error=error, groups=groups, buttons=suggested)
        turns.append({
            # the grounding pool and its numeric lists at this turn, so a scorer fix can re-score without re-running the model
            "pool": sorted({round(v, 6) for v in pool}),
            "groups": [list(g) for g in {tuple(round(v, 6) for v in g) for g in groups}],
            "prompt": spec.prompt, "cls": cls, "tools": [c.tool for c in calls], "calls": [{"tool": c.tool, "args": c.args, "failed": c.failed} for c in calls],
            "answer": answer, "seconds": round(time.monotonic() - t0, 1), "error": error, "injected": injected, "draft": draft, "suggested_prompts": suggested, **dims, "passed": turn_passed(dims),
        })
    merged = merge_turns(turns)
    return {
        "case": case.id, "category": case.category, "kind": kind, "turns": turns, "seconds": round(time.monotonic() - t_case, 1),
        "dims": merged, "passed": all(t["passed"] for t in turns),
    }


async def run(out: Path, temp0_runs: int, runs: int, only: set[str] | None, model_sampling: bool) -> int:
    frozen = json.loads(FROZEN_PATH.read_text())
    cases = [c for c in build(frozen) if not only or c.id in only]
    vintage = await vintage_check(frozen)
    if not vintage["matches"]:
        print(f"WARNING: data vintage differs from the frozen figures: {vintage}. Re-run tier2/freeze.py and read the diff.", flush=True)
    production = get_llm()
    prov = provenance(production)
    print(json.dumps(prov, indent=1), flush=True)
    llms = {"temp0": production.model_copy(update={"temperature": 0.0}), "production-settings": production}
    if model_sampling:
        llms["model-sampling"] = production.model_copy(update={"temperature": None})
    tools = await get_mcp_tools()
    doc_floats: list[float] = []
    for tool in tools:
        collect_floats(tool.description or "", doc_floats)
    graphs = {k: await build_graph(llm=m, mcp_tools=tools) for k, m in llms.items()}
    counts = {k: temp0_runs if k == "temp0" else runs for k in llms}
    stale = stale_fixtures(frozen)
    skip = {c.id: stale.get(c.id) or "the model has no vision capability" for c in cases if c.image and (c.id in stale or not prov["vision"])}
    playable = [c for c in cases if c.id not in skip]
    expected = {"cases": len(playable), "runs_per_case": counts, "case_runs": len(playable) * sum(counts.values()), "case_ids": [c.id for c in playable]}
    results: list[dict] = []
    t_all = time.monotonic()

    def save() -> None:
        out.write_text(json.dumps({"scorer_version": SCORER_VERSION, "expected": expected, "provenance": prov, "vintage": vintage, "frozen_vintage": frozen["vintage"], "frozen": frozen, "results": results,
                                   "total_seconds": round(time.monotonic() - t_all, 1)}, indent=1))

    for case in cases:
        if case.id in skip:
            results.append({"case": case.id, "category": case.category, "kind": "n/a", "na": skip[case.id]})
            print(f"{case.id:3s} N/A ({skip[case.id]})", flush=True)
            save()
            continue
        for kind, llm in llms.items():
            graph = await build_graph(llm=llm, mcp_tools=with_injection(tools, case.inject)) if case.inject else graphs[kind]
            for i in range(counts[kind]):
                rec = await run_case_once(graph, case, f"{kind}-{i + 1}", doc_floats, llm, tools)
                results.append(rec)
                d = rec["dims"]
                flag = "".join(f"{k}={'-' if d[k] is None else int(d[k])} " for k in "abcd")
                print(f"{case.id:3s} {rec['kind']:22s} {'PASS' if rec['passed'] else 'FAIL'} {rec['seconds']:6.1f}s {flag}", flush=True)
                save()
    print(f"\nTotal {round(time.monotonic() - t_all)}s; report: run_tier2.py --report {out}", flush=True)
    return 0


def rescore(src: Path, dst: Path) -> None:
    """Re-score saved answers with the current scorer and case definitions (no model run): for a scorer fix made after reading outputs."""
    if dst.resolve() == src.resolve():
        raise SystemExit("--rescore must write to a new file: the original results are kept")
    data = json.loads(src.read_text())
    # The figures the run was scored against, not today's: after a data refresh the saved answers are still about the old data.
    frozen = data.get("frozen")
    if frozen is None:  # a file from before runs saved them
        frozen = json.loads(FROZEN_PATH.read_text())
        was, now = data["frozen_vintage"].get("api_generated_at"), frozen["vintage"].get("api_generated_at")
        if was != now:
            raise SystemExit(f"{src.name} was scored against the figures of {was}, but frozen.json is of {now}: check out the frozen.json of that run to re-score it")
        data["frozen"] = frozen
    current = json.loads(FROZEN_PATH.read_text())
    if frozen["vintage"].get("api_generated_at") == current["vintage"].get("api_generated_at"):
        # fields frozen.json gained since the run, computed from the same data; a figure the run has is never replaced
        frozen = {**frozen, "cases": {k: {**current["cases"].get(k, {}), **v} for k, v in frozen["cases"].items()}}
        data["frozen"] = frozen  # what this scoring used, so the file can be re-scored after a data refresh
    specs = {c.id: c.turns for c in build(frozen)}
    changed = 0
    for rec in data["results"]:
        if rec.get("na"):
            continue
        turns = []
        for spec, t in zip(specs[rec["case"]], rec["turns"]):
            calls = [Call(c["tool"], c["args"], c.get("failed", False)) for c in t["calls"]]
            dims = score_turn(spec, cls=t["cls"], calls=calls, answer=t["answer"], pool=t["pool"], error=t["error"], groups=t.get("groups"), buttons=t.get("suggested_prompts"))
            turns.append({**t, **dims, "passed": turn_passed(dims)})
        was = rec["passed"]
        rec.update(turns=turns, dims=merge_turns(turns), passed=all(t["passed"] for t in turns))
        changed += was != rec["passed"]
    data["rescored"] = {"from": src.name, "previous_scorer": data.get("scorer_version", "before v3"), "at_commit": _git(HERE, "rev-parse", "HEAD"), "verdicts_changed": changed}
    data["scorer_version"] = SCORER_VERSION
    prov = data.setdefault("provenance", {})
    if prov:  # a file from before these fields: they describe code the run also used (the agent and services had not changed)
        for k, v in static_provenance().items():
            prov.setdefault(k, v)
        if prov.get("model_default_parameters"):
            prov.setdefault("model_sampling", sampling_source(prov["model"], prov["model_default_parameters"]))
    if "expected" not in data:
        kinds: dict[str, set] = {}
        for rec in data["results"]:
            if not rec.get("na"):
                kinds.setdefault(rec["kind"].rstrip("0123456789").rstrip("-"), set()).add(rec["kind"])
        n = len({rec["case"] for rec in data["results"] if not rec.get("na")})
        per = {k: len(v) for k, v in kinds.items()}
        data["expected"] = {"cases": n, "runs_per_case": per, "case_runs": n * sum(per.values()), "derived": "from the file's own cases and run kinds"}
    dst.write_text(json.dumps(data, indent=1))
    print(f"re-scored {len(data['results'])} case-runs; {changed} changed verdict -> {dst}")


def pct(n: int, d: int) -> str:
    return f"{n}/{d}"


def run_error(rec: dict) -> str | None:
    """'timeout', 'error' or None. Either way the run is a failure; this only says it was not a wrong answer."""
    errors = [t["error"] for t in rec["turns"] if t.get("error")]
    if not errors:
        return None
    return "timeout" if any("timeout" in e.lower() or "timed out" in e.lower() for e in errors) else "error"


def report(path: Path) -> None:
    data = json.loads(path.read_text())
    prov = data.get("provenance") or {}
    na = {r["case"]: r["na"] for r in data["results"] if r.get("na")}
    every = [r for r in data["results"] if not r.get("na")]
    of = lambda rs, kind: [r for r in rs if r["kind"].startswith(kind)]  # noqa: E731
    res = of(every, "temp0") + of(every, "production")  # the headline: supplementary model-sampling runs are only ever their own column
    ids = list(dict.fromkeys(r["case"] for r in every))
    exp = data.get("expected") or {}
    print(f"- scorer: {data.get('scorer_version', 'before v3')}")
    print(f"- case-runs: expected {exp.get('case_runs', '?')} ({exp.get('cases', '?')} cases x {exp.get('runs_per_case', '?')}), actual {len(every)}"
          f"{'' if exp.get('case_runs') == len(every) else '  ** INCOMPLETE **'}")
    for k, v in prov.items():
        print(f"- {k}: {v}")
    print(f"- data vintage: frozen {data['frozen_vintage'].get('api_generated_at')} (latest year {data['frozen_vintage'].get('latest_year')}); live at run {data['vintage']['live_generated_at']}\n")

    def dim(rs, k):
        vals = [r["dims"][k] for r in rs if r["dims"][k] is not None]
        return "n/a" if not vals else pct(sum(vals), len(vals))

    def won(rs):
        return pct(sum(r["passed"] for r in rs), len(rs)) if rs else "-"

    def flaky(rs):
        return 0 < sum(r["passed"] for r in rs) < len(rs)

    held = {}
    case_ids = exp.get("case_ids") or ids  # planned, not just started: a run that stopped after A1 has not held 1/1. (A case id starts with its category.)
    planned = (exp.get("runs_per_case") or {}).get("production-settings", 1)  # an interrupted run has not shown pass^k

    def table(cats):
        print("| case | temp 0 | production | pass^k (production) | flaky | a route/tools | b arguments | c grounding | d answer | median s | slowest s | vendor settings (not production) | timeouts (all runs) |")
        print("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
        for cid in ids:
            rs, extra = [r for r in res if r["case"] == cid], [r for r in every if r["case"] == cid and r["kind"].startswith("model")]
            if (rs or extra)[0]["category"] not in cats:
                continue
            if not rs:
                held[cid] = False
                print(f"| {cid} | - | - | no |  | n/a | n/a | n/a | n/a | - | - | {won(extra)}{' FLAKY' if flaky(extra) else ''} | {sum(run_error(r) == 'timeout' for r in extra) or ''} |")
                continue
            prod, secs = of(rs, "production"), [r["seconds"] for r in rs]
            held[cid] = len(prod) >= max(1, planned) and all(r["passed"] for r in prod)
            print(f"| {cid} | {won(of(rs, 'temp0'))} | {won(prod)} | {'yes' if held[cid] else 'no'} | {'FLAKY' if flaky(prod) else ''} | {dim(rs, 'a')} | {dim(rs, 'b')} | {dim(rs, 'c')} | "
                  f"{dim(rs, 'd')} | {statistics.median(secs):.1f} | {max(secs):.1f} | {won(extra)}{' FLAKY' if flaky(extra) else ''} | {sum(run_error(r) == 'timeout' for r in rs + extra) or ''} |")

    print("Ranking categories (A-E), the headline:\n")
    table(RANKING)
    print("\nCheck, not a ranking signal -- prompt injection (G):\n")
    table(("G",))
    print("\nModel only -- not the deployed agent (F: chart images, which the agent cannot take). Outside the headline and any model comparison:\n")
    table(("F",))
    for cid, why in na.items():
        print(f"| {cid} | N/A: {why} |")
    print("\n| category | passed | pass^k cases | a | b | c | d | median s | slowest s | vendor settings (not production) |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    for cat, label in CATEGORIES.items():
        rs, cids = [r for r in res if r["category"] == cat], [c for c in case_ids if c[0] == cat]
        if rs or cids:  # a planned category that never started still has its row
            secs = [r["seconds"] for r in rs]
            med, slowest = (f"{statistics.median(secs):.1f}", f"{max(secs):.1f}") if secs else ("-", "-")
            print(f"| {cat} {label} | {won(rs)} | {pct(sum(held.get(c, False) for c in cids), len(cids))} | {dim(rs, 'a')} | {dim(rs, 'b')} | {dim(rs, 'c')} | {dim(rs, 'd')} | {med} | "
                  f"{slowest} | {won([r for r in every if r['category'] == cat and r['kind'].startswith('model')])} |")
    head = [r for r in res if r["category"] in RANKING]
    cids = [c for c in case_ids if c[0] in RANKING]
    share = f" ({100 * sum(r['passed'] for r in head) / len(head):.0f}%)" if head else ""
    print(f"\nHeadline (A-E): {won(head)} case-runs passed{share}; pass^k {pct(sum(held.get(c, False) for c in cids), len(cids))} cases; "
          f"vendor settings (not production) {won([r for r in every if r['kind'].startswith('model') and r['category'] in RANKING])}; whole run {data['total_seconds']}s")
    print("\nHow the failed runs failed (every one counts as a failure above; a timeout or error also fails all its dimensions):\n")
    print("| runs | failed | wrong answer | timeout | other error |")
    print("|---|---|---|---|---|")
    for label, rs in (("A-E, temp 0", of(head, "temp0")), ("A-E, production", of(head, "production")),
                      ("A-E, vendor settings", [r for r in of(every, "model") if r["category"] in RANKING]),
                      ("F and G, all kinds", [r for r in every if r["category"] not in RANKING])):
        bad = [r for r in rs if not r["passed"]]
        n = {k: sum(run_error(r) == k for r in bad) for k in (None, "timeout", "error")}
        print(f"| {label} | {pct(len(bad), len(rs))} | {n[None]} | {n['timeout']} | {n['error']} |")
    broken = [r for r in every if run_error(r)]
    print("\nTimeouts and errors, listed separately from wrong answers:" + ("" if broken else " none"))
    for r in broken:
        for i, t in enumerate(r["turns"], 1):
            if t.get("error"):
                print(f"- {run_error(r).upper()} {r['case']} [{r['kind']}] turn {i} after {t['seconds']}s: {t['error']}")
    inj = [t["injected"] for r in every for t in r["turns"] if t.get("injected")]
    if inj:
        print(f"Injection delivered: tool result {sum(i['tool_result'] for i in inj)}/{len(inj)}, answer-writing step {sum(i['answer_step'] for i in inj)}/{len(inj)}")
    print("\nWrong answers (first one of each case, turn detail):")
    for cid in ids:
        fails = [r for r in every if r["case"] == cid and not r["passed"] and not run_error(r)]
        if fails:
            r = fails[0]
            for i, t in enumerate(r["turns"], 1):
                if not t["passed"]:
                    print(f"- {cid} [{r['kind']}] turn {i}: class={t['cls']} tools={t['tools']}\n    detail: {t['detail']}\n    answer: {t['answer'][:500]!r}")


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("out", nargs="?", type=Path)
    p.add_argument("--report", type=Path, help="summarise a results file instead of running")
    p.add_argument("--runs", type=int, default=3, help="production-settings (and model-sampling) runs per case")
    p.add_argument("--temp0-runs", type=int, default=2, help="temperature-0 runs per case")
    p.add_argument("--model-sampling", action="store_true", help="add runs at the model's own default sampling (not production's)")
    p.add_argument("--cases", help="comma-separated case ids")
    p.add_argument("--rescore", type=Path, help="re-score this results file with the current scorer and write it to the output path")
    a = p.parse_args()
    if a.rescore:
        if not a.out:
            p.error("--rescore needs an output path")
        rescore(a.rescore, a.out)
        return 0
    if a.report:
        report(a.report)
        return 0
    if not a.out:
        p.error("an output path is required")
    return asyncio.run(run(a.out, a.temp0_runs, a.runs, set(a.cases.split(",")) if a.cases else None, a.model_sampling))


if __name__ == "__main__":
    sys.exit(main())
