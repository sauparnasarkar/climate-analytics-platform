"""The week's most common question shapes and how often each failed -- SPEC.md §15.26.

    AGENT_QUESTION_SHAPES_DIR=... python -m agent.question_shapes_report [YYYY-MM-DD]

The week (Monday to Sunday) holding that day; by default the last full one.
"""

from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from .question_shapes import folder


def records(where: Path, first: date, last: date) -> list[dict[str, Any]]:
    out = []
    for month in sorted({f"{d:%Y-%m}" for d in (first, last)}):
        if (path := where / f"{month}.jsonl").exists():
            out += [r for line in path.read_text().splitlines() if first.isoformat() <= (r := json.loads(line))["date"] <= last.isoformat()]
    return out


def failed(r: dict[str, Any]) -> bool:
    return r["outcome"] in ("timeout", "error") or r["answer_cap"] or r["partial"]


def _countries(n: int) -> str:
    return "" if not n else "1 country" if n == 1 else "2-5 countries" if n <= 5 else "6-10 countries" if n <= 10 else "over 10 countries"


def label(r: dict[str, Any]) -> str:
    """The shape in words, without which countries and which years."""
    calls = []
    for c in r["tools"]:
        about = [_countries(c["countries"]), c.get("scope"), c.get("gas"), f"by {c['rank']}" if "rank" in c else "", "years given" if "start" in c or "end" in c else ""]
        calls.append(c["tool"] + (f" ({', '.join(a for a in about if a)})" if any(about) else ""))
    steps = [f"{c} x{n}" if n > 1 else c for c, n in Counter(calls).items()]
    return f"{r['class'] or 'not classified'}: {' + '.join(steps) or 'no lookup'}"


def report(rs: list[dict[str, Any]], first: date, last: date) -> str:
    out = [f"# Question shapes, {first} to {last}", "", f"{len(rs)} questions"]
    if not rs:
        return "\n".join(out)
    share = lambda n, d: f"{n} of {d} ({100 * n / d:.0f}%)"  # noqa: E731
    out[-1] += f": {share(sum(map(failed, rs)), len(rs))} failed, {sum(r['outcome'] == 'abandoned' for r in rs)} abandoned, {sum(r['turn'] == 'follow-up' for r in rs)} follow-ups"
    groups = defaultdict(list)
    for r in rs:
        groups[label(r)].append(r)
    out += ["", "| Shape | Questions | Failed | Timeout | Error | Answer cap | Partial data |", "|---|---|---|---|---|---|---|"]
    for name, g in sorted(groups.items(), key=lambda kv: (-len(kv[1]), kv[0]))[:25]:
        out.append(f"| {name} | {len(g)} | {share(sum(map(failed, g)), len(g))} | {sum(r['outcome'] == 'timeout' for r in g)} | {sum(r['outcome'] == 'error' for r in g)} | "
                   f"{sum(r['answer_cap'] for r in g)} | {sum(r['partial'] for r in g)} |")
    if len(groups) > 25:
        out.append(f"\n{len(groups) - 25} rarer shapes are not shown.")
    for title, values in (
        ("Places", (p for r in rs for p in r["places"])), ("Regions and groups", (g for r in rs for g in r["groups"])), ("Fixed sentences added", (n for r in rs for n in r["notes"])),
        ("Tool errors", (c["failed"] for r in rs for c in r["tools"] if "failed" in c)), ("Answer time", (r["time"] for r in rs)),
    ):
        out += ["", f"**{title}:** " + (", ".join(f"{v} {n}" for v, n in sorted(Counter(values).items(), key=lambda vn: (-vn[1], vn[0]))[:15]) or "none")]
    return "\n".join(out)


def main() -> int:
    if (where := folder()) is None:
        sys.exit("AGENT_QUESTION_SHAPES_DIR is not set")
    day = date.fromisoformat(sys.argv[1]) if len(sys.argv) > 1 else date.today() - timedelta(days=7)
    first = day - timedelta(days=day.weekday())
    last = first + timedelta(days=6)
    print(report(records(where, first, last), first, last))
    return 0


if __name__ == "__main__":
    sys.exit(main())
