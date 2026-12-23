"""Can the model write the names of the countries? A check for every candidate local model, before Tier 1 and Tier 2.

Qwen 4 could not write "Taiwan": it wrote "Taiwain" or "Taiw an", stopped at "Taiw" and ended the answer, gave Taiwan's figure to
"the United States", or asked a tool for China instead (2026-12-22, SPEC.md §15.19). The agent now
works around that one name (`agent/spelling.py`), so a battery that goes through the agent no longer shows it. This calls the model directly, with the
answer step's own prompt and output schema and no workaround, and makes no tool call.

A manually-run script, not a pytest test. The model comes from the environment, as in run_battery.py:

    cd services/agent
    LLM_PROVIDER=ollama LOCAL_LLM_MODEL=qwen4-35b-a3b-ctx32k .venv/bin/python evals/run_names.py results-names.json [--all | --workaround]

Each sensitive name is asked for twice, with the output schema and as plain text, second in a list of four: the place where the fault showed. `--all`
adds every country in the dataset, four to a question. `--workaround` asks about the names in `agent/spelling.py` only, ten different ways, with the
workaround applied as the agent applies it: it must pass before a model that needs one is used. A name fails when it is missing or misspelled, or the reply ends early.
Exit status is 1 if any name fails. A failure is a finding about the model: add a workaround to `agent/spelling.py` or pass the model over.
"""

from __future__ import annotations

import asyncio
import json
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from langchain_core.messages import HumanMessage, SystemMessage  # noqa: E402

from agent.graph import _ComposedResponse  # noqa: E402
from agent.llm import get_llm  # noqa: E402
from agent.prompts import COMPOSE_RESPONSE_SYSTEM_PROMPT  # noqa: E402
from agent.regions import COUNTRIES  # noqa: E402
from agent.spelling import for_model, for_reader  # noqa: E402

# Places whose name or status is disputed. The second list is not in the dataset, but a visitor can ask and the answer has to name it.
IN_DATASET = ["Taiwan", "Hong Kong", "Macao", "Palestine", "Israel", "North Korea", "South Korea", "China", "Ukraine", "Russia", "Iran", "Myanmar", "Syria", "Cyprus"]
NOT_IN_DATASET = ["Tibet", "Xinjiang", "Macau", "Kosovo", "Crimea", "Western Sahara", "Somaliland", "Northern Cyprus", "Falkland Islands", "Puerto Rico"]
OTHERS = ["Colombia", "Japan", "Thailand"]
ASK = "Name every country in top_decreases, in order, each with its change in Mt."


def payload(names: list[str]) -> str:
    rows = [{"country": n, "absolute_change_mt": round(-21.8 + 3.1 * i, 1), "pct_change": round(-1.2 - 0.7 * i, 1)} for i, n in enumerate(names)]
    widget = {"intent": "grid", "title": "Emissions change since 2024", "summary": {"baseline_year": 2024, "latest_year": 2025, "top_decreases": rows}}
    return json.dumps({"query": ASK, "widgets": [widget], "kpis": [], "scope_notes": []})


def problems(names: list[str], text: str, finish: str | None = None) -> list[str]:
    """What is wrong with `text` as a sentence naming `names`: each missing or misspelled name, and a reply that stops early."""
    flat = " ".join(text.replace("’", "'").replace("*", "").split())
    out = [n for n in names if not re.search(rf"(?<!\w){re.escape(n)}(?!\w)", flat)]
    if finish == "length" or not re.search(r"[.!?)\"”|]$", flat):
        out.append("(ends early)")
    return out


async def ask(llm, names: list[str], schema: bool, workaround: bool = False) -> dict:
    sent = for_model(payload(names)) if workaround else payload(names)
    messages = [SystemMessage(COMPOSE_RESPONSE_SYSTEM_PROMPT), HumanMessage(sent)]
    start, finish = time.monotonic(), None
    try:
        if schema:
            text = (await llm.with_structured_output(_ComposedResponse).ainvoke(messages)).response_text
        else:
            reply = await llm.ainvoke(messages)
            text, finish = (reply.content if isinstance(reply.content, str) else "".join(b.get("text", "") for b in reply.content if isinstance(b, dict))), reply.response_metadata.get("finish_reason")
        text = for_reader(text) if workaround else text
        bad = problems(names, text, finish)
    except Exception as exc:  # noqa: BLE001 -- a reply that cannot be parsed is a result here
        text, bad = "", [f"({type(exc).__name__})"]
    return {"names": names, "schema": schema, "seconds": round(time.monotonic() - start, 1), "problems": bad, "text": text}


def questions(everything: bool) -> list[tuple[list[str], bool]]:
    asked = [(["Germany", n, *[o for o in OTHERS if o != n][:2]], schema) for n in [*IN_DATASET, *NOT_IN_DATASET] for schema in (True, False)]
    if everything:
        rest = sorted(COUNTRIES)
        asked += [(rest[i : i + 4], True) for i in range(0, len(rest), 4)]
    return asked


def workaround_questions() -> list[tuple[list[str], bool]]:
    lists = [["Germany", "Taiwan", "Colombia", "Japan"], ["Taiwan", "China", "Hong Kong"], ["China", "Taiwan"], ["Russia", "Taiwan", "South Korea", "Japan"], ["United States", "Japan", "Taiwan"]]
    return [(names, schema) for names in lists for schema in (True, False)]


async def main() -> int:
    out, llm, results, workaround = Path(sys.argv[1]), get_llm(), [], "--workaround" in sys.argv
    for names, schema in workaround_questions() if workaround else questions("--all" in sys.argv):
        r = await ask(llm, names, schema, workaround)
        results.append(r)
        if r["problems"]:
            print("FAIL", names, "schema" if schema else "plain", r["problems"], "|", " ".join(r["text"].split())[-200:], flush=True)
        out.write_text(json.dumps({"model": getattr(llm, "model_name", None) or getattr(llm, "model", None), "results": results}, indent=1, ensure_ascii=False))
    failed = [r for r in results if r["problems"]]
    print(f"{len(results) - len(failed)} of {len(results)} replies name every country correctly")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
