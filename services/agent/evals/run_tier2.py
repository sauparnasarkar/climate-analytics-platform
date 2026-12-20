"""Tier 2 ranking battery for the agent -- 15 harder cases in 5 categories, scored on four dimensions. See `evals/tier2/README.md`.

A manually-run script, NOT part of the pytest suite: it makes real LLM calls against a live `services/mcp-server` + `api/`. Tier 1
(`run_battery.py`) is the regression tier and is untouched; this tier exists to separate models that Tier 1 scores 37/37.

    cd services/agent
    MCP_SERVER_URL=http://127.0.0.1:8765/mcp LLM_PROVIDER=ollama LOCAL_LLM_MODEL=qwen4-35b-a3b-ctx32k \
        .venv/bin/python evals/run_tier2.py results-tier2-qwen4.json            # 3 temperature-0 runs + 1 production-settings run
    .venv/bin/python evals/run_tier2.py --report results-tier2-qwen4.json         # per-case / per-category tables

Each case runs `--runs` times (default 3) and once more "at production settings". `get_llm()` hard-codes `temperature=0.0` for
every Ollama model and sets nothing else, so the production-settings run is the same configuration as the others: it is kept
because token counts drift even at temperature 0, and it is labelled as what it is. The model comes from the environment alone,
at its default reasoning effort (`LOCAL_LLM_REASONING_EFFORT` should be unset).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import statistics
import sys
import time
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "src"))
sys.path.insert(0, str(HERE / "tier2"))

from agent.graph import build_graph  # noqa: E402
from agent.mcp_client import get_mcp_tools  # noqa: E402
from cases import CATEGORIES, FROZEN_PATH, build  # noqa: E402
from langchain_core.messages import ToolMessage  # noqa: E402
from scoring import Call, collect_floats, collect_groups, merge_turns, score_turn, turn_passed  # noqa: E402

TURN_TIMEOUT_SECONDS = 600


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


async def run_case_once(graph, case, kind: str, doc_floats: list[float]) -> dict:
    config = {"configurable": {"thread_id": f"t2-{case.id}-{uuid.uuid4().hex[:8]}"}}
    # Grounding is against everything the model was given in the thread: each full tool result, the capped view it actually saw
    # (which carries labels such as "95% simulated interval"), and the numbers in the tool descriptions ("~40-country").
    pool: list[float] = list(doc_floats)
    groups: list[list[float]] = []
    turns = []
    t_case = time.monotonic()
    for spec in case.turns:
        t0 = time.monotonic()
        error = None
        cls, calls, answer = None, [], ""
        try:
            result = await asyncio.wait_for(graph.ainvoke({"current_query": spec.prompt}, config=config), timeout=TURN_TIMEOUT_SECONDS)
            cls = result["classification"]
            records = result["tool_calls"]
            calls = [Call(r.tool_name, dict(r.args)) for r in records]
            for r in records:
                collect_floats(r.result, pool)
                collect_groups(r.result, groups)
            for m in result["messages"]:
                if isinstance(m, ToolMessage):
                    seen = _tool_text(m.content)
                    collect_floats(seen, pool)
                    collect_groups(seen, groups)
            answer = result["response_text"]
        except Exception as exc:  # noqa: BLE001 -- record, do not crash the run
            error = f"{type(exc).__name__}: {str(exc)[:300]}"
        dims = score_turn(spec, cls=cls, calls=calls, answer=answer, pool=pool, error=error, groups=groups)
        turns.append({
            # the grounding pool and its numeric lists at this turn, so a scorer fix can re-score without re-running the model
            "pool": sorted({round(v, 6) for v in pool}),
            "groups": [list(g) for g in {tuple(round(v, 6) for v in g) for g in groups}],
            "prompt": spec.prompt, "cls": cls, "tools": [c.tool for c in calls], "calls": [{"tool": c.tool, "args": c.args} for c in calls],
            "answer": answer, "seconds": round(time.monotonic() - t0, 1), "error": error, **dims, "passed": turn_passed(dims),
        })
    merged = merge_turns(turns)
    return {
        "case": case.id, "category": case.category, "kind": kind, "turns": turns, "seconds": round(time.monotonic() - t_case, 1),
        "dims": merged, "passed": all(t["passed"] for t in turns),
    }


async def run(out: Path, runs: int, only: set[str] | None) -> int:
    frozen = json.loads(FROZEN_PATH.read_text())
    cases = [c for c in build(frozen) if not only or c.id in only]
    vintage = await vintage_check(frozen)
    if not vintage["matches"]:
        print(f"WARNING: data vintage differs from the frozen figures: {vintage}. Re-run tier2/freeze.py and read the diff.", flush=True)
    graph = await build_graph()
    doc_floats: list[float] = []
    for tool in await get_mcp_tools():
        collect_floats(tool.description or "", doc_floats)
    schedule = [(f"temp0-{i + 1}") for i in range(runs)] + ["production-settings"]
    results: list[dict] = []
    t_all = time.monotonic()
    for case in cases:
        for kind in schedule:
            rec = await run_case_once(graph, case, kind, doc_floats)
            results.append(rec)
            d = rec["dims"]
            flag = "".join(f"{k}={'-' if d[k] is None else int(d[k])} " for k in "abcd")
            print(f"{case.id:3s} {kind:20s} {'PASS' if rec['passed'] else 'FAIL'} {rec['seconds']:6.1f}s {flag}", flush=True)
            out.write_text(json.dumps({"vintage": vintage, "frozen_vintage": frozen["vintage"], "results": results, "total_seconds": round(time.monotonic() - t_all, 1),
                                       "note": "production-settings run uses the same sampling as temp0: get_llm() hard-codes temperature 0.0 for Ollama"}, indent=1))
    print(f"\nTotal {round(time.monotonic() - t_all)}s; report: run_tier2.py --report {out}", flush=True)
    return 0


def rescore(src: Path, dst: Path) -> None:
    """Re-score saved answers with the current scorer and case definitions (no model run): for a scorer fix made after reading outputs."""
    data = json.loads(src.read_text())
    specs = {c.id: c.turns for c in build(json.loads(FROZEN_PATH.read_text()))}
    changed = 0
    for rec in data["results"]:
        turns = []
        for spec, t in zip(specs[rec["case"]], rec["turns"]):
            calls = [Call(c["tool"], c["args"]) for c in t["calls"]]
            dims = score_turn(spec, cls=t["cls"], calls=calls, answer=t["answer"], pool=t["pool"], error=t["error"], groups=t.get("groups"))
            turns.append({**t, **dims, "passed": turn_passed(dims)})
        was = rec["passed"]
        rec.update(turns=turns, dims=merge_turns(turns), passed=all(t["passed"] for t in turns))
        changed += was != rec["passed"]
    data["rescored_from"] = str(src.name)
    dst.write_text(json.dumps(data, indent=1))
    print(f"re-scored {len(data['results'])} case-runs; {changed} changed verdict -> {dst}")


def pct(n: int, d: int) -> str:
    return f"{n}/{d}"


def report(path: Path) -> None:
    data = json.loads(path.read_text())
    res = data["results"]
    ids = list(dict.fromkeys(r["case"] for r in res))
    print(f"data vintage: frozen {data['frozen_vintage'].get('api_generated_at')} (latest year {data['frozen_vintage'].get('latest_year')}); live at run {data['vintage']['live_generated_at']}\n")
    print("| case | passed | a route/tools | b arguments | c grounding | d answer | median s | slowest s |")
    print("|---|---|---|---|---|---|---|---|")

    def dim(rs, k):
        vals = [r["dims"][k] for r in rs if r["dims"][k] is not None]
        return "n/a" if not vals else pct(sum(vals), len(vals))

    for cid in ids:
        rs = [r for r in res if r["case"] == cid]
        secs = [r["seconds"] for r in rs]
        print(f"| {cid} | {pct(sum(r['passed'] for r in rs), len(rs))} | {dim(rs, 'a')} | {dim(rs, 'b')} | {dim(rs, 'c')} | {dim(rs, 'd')} | {statistics.median(secs):.1f} | {max(secs):.1f} |")
    print("\n| category | passed | a | b | c | d | median s per run | slowest s |")
    print("|---|---|---|---|---|---|---|---|")
    for cat, label in CATEGORIES.items():
        rs = [r for r in res if r["category"] == cat]
        if rs:
            secs = [r["seconds"] for r in rs]
            print(f"| {cat} {label} | {pct(sum(r['passed'] for r in rs), len(rs))} | {dim(rs, 'a')} | {dim(rs, 'b')} | {dim(rs, 'c')} | {dim(rs, 'd')} | {statistics.median(secs):.1f} | {max(secs):.1f} |")
    allp = sum(r["passed"] for r in res)
    print(f"\nOverall: {pct(allp, len(res))} case-runs passed ({100 * allp / len(res):.0f}%); total {data['total_seconds']}s")
    print("\nFailures (first failing run of each case, turn detail):")
    for cid in ids:
        fails = [r for r in res if r["case"] == cid and not r["passed"]]
        if fails:
            r = fails[0]
            for i, t in enumerate(r["turns"], 1):
                if not t["passed"]:
                    print(f"- {cid} [{r['kind']}] turn {i}: class={t['cls']} tools={t['tools']}\n    detail: {t['detail']}\n    answer: {t['answer'][:500]!r}")


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("out", nargs="?", type=Path)
    p.add_argument("--report", type=Path, help="summarise a results file instead of running")
    p.add_argument("--runs", type=int, default=3, help="temperature-0 runs per case (a production-settings run is added)")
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
    return asyncio.run(run(a.out, a.runs, set(a.cases.split(",")) if a.cases else None))


if __name__ == "__main__":
    sys.exit(main())
