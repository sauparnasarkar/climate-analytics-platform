"""One record of each question's general shape, without its text -- SPEC.md §15.26.

Every value written comes from a list in this code or is a number it counted: nothing is copied from the question, the answer or a tool call. A value on
no list is "(other)". Off unless AGENT_QUESTION_SHAPES_DIR is set.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import random
import re
import tempfile
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any

from .assumptions import asked_countries, country_key, named_regions
from .demand import _GROUP, _ISO, _plain, unrecognised_groups
from .places import _KNOWN, _NAMES, listed_places
from .regions import _BY_NAME
from .state import ToolCallRecord
from .ui_selection import is_error_result

logger = logging.getLogger(__name__)

OTHER = "(other)"
KEEP_MONTHS = 12
MAX_NAMED = 10  # a question about more countries records how many, not which

TOOLS = frozenset({
    "list_countries", "get_country_profile", "get_historical_emissions", "get_gas_composition_by_decade", "get_top_emitters", "get_forecast", "get_forecast_summary",
    "get_forecast_comparison", "get_model_comparison", "get_scenario_projection", "get_scenario_cumulative_impact", "compare_scenarios_across_countries", "get_emissions_change_summary",
    "get_methodology_notes", "get_co2_concentration", "get_temperature_anomaly", "get_correlation_metadata", "get_emissions_temperature_relationship", "get_ghg_composition",
    "get_country_cumulative_share", "get_scenario_temperature",
})
CLASSES = frozenset({"off_topic", "opinion", "general_climate", "data_query"})
# Our field -> (the arguments it is read from, the first one given; the values it may hold).
CATEGORIES = {
    "scope": (("scope", "view"), frozenset({"featured", "expanded", "sovereign", "single", "global"})),
    "gas": (("gas", "gas_scope", "variant", "source"), frozenset({"co2", "methane", "nitrous_oxide", "total_ghg", "total", "fossil", "owid_co2", "primap_hist", "primap_ghg"})),
    "rank": (("rank_by", "sort_by"), frozenset({"absolute", "percent", "actual_2020", "forecast_2030", "forecast_2035", "forecast_2040", "pct_change_2020_2040", "BAU", "Moderate", "Aggressive"})),
}
YEARS = {"start": ("start_year", "since_year"), "end": ("end_year", "year")}
# The kind of a tool's error, by the fixed part of the server's wording. Only the kind is written.
ERRORS = (
    ("not in dataset", re.compile(r"is not among the countries in this dataset")), ("ambiguous name", re.compile(r"could mean more than one country")),
    ("outside scope", re.compile(r"exists but is outside")), ("no data for year", re.compile(r"No data for year|No country shares are published for")),
    ("unavailable", re.compile(r"Climate data is currently unavailable")),
    ("unknown tool", re.compile(r"^Unknown tool: ")), ("rejected", re.compile(r"^Error executing tool \w+: |validation error")),
)
NOTES = (
    ("region", re.compile(r"^The dataset has no regional total for ")), ("ambiguous name", re.compile(r"^“.+” could mean .+\. This answer assumes |^This answer covers .+ only, not ")),
    ("last year", re.compile(r"^“\w+ year” is taken as \d{4}, the latest year in the data")),
)
_NOT_COVERED = re.compile(r"(?:is|are) not in this dataset, so there (?:is|are) no figures? for (?:it|them) here\.")
_PARTIAL = re.compile(r"this response may be based on partial data|^The underlying data service didn't return results")
_CALL_CAP = re.compile(r"^Stopped after \d+ tool calls")
TIMES = ((5, "under 5 s"), (10, "5-10 s"), (20, "10-20 s"), (40, "20-40 s"), (80, "40-80 s"))


def _category(args: dict, keys: tuple[str, ...], allowed: frozenset[str]) -> str | None:
    value = next((args[k] for k in keys if args.get(k) is not None), None)
    return None if value is None else value if isinstance(value, str) and value in allowed else OTHER


def _year(args: dict, keys: tuple[str, ...]) -> int | str | None:
    value = next((args[k] for k in keys if args.get(k) is not None), None)
    if value is None:
        return None
    text = str(value)
    return int(text) if re.fullmatch(r"[0-9]{4}", text) and 1750 <= int(text) <= 2100 else OTHER


def _place(name: str) -> str:
    """The listed name that `name` is as a whole: "Jordan Smith" is not Jordan."""
    if listed := _ISO.get(_plain(name)) or _ISO.get(_plain(_BY_NAME.get(country_key(name), ""))):
        return listed
    if m := _KNOWN.fullmatch(name.strip()):
        return list(_NAMES)[int(m.lastgroup[1:])]
    return OTHER


def _group(name: str) -> str | None:
    """The same for a region or a bloc, which a model can also send where a country belongs."""
    region = next((r for r in named_regions(name) if _plain(r) == _plain(name)), None)
    return region or next((group for group, pattern in _GROUP.items() if pattern.fullmatch(name.strip())), None)


def _error_kind(error: object) -> str:
    return next((kind for kind, pattern in ERRORS if pattern.search(str(error))), "crash")


def _call(record: ToolCallRecord) -> dict[str, Any]:
    args = record.args if isinstance(record.args, dict) else {}
    out = {"tool": record.tool_name if record.tool_name in TOOLS else OTHER, "countries": len(asked_countries(record))}
    out |= {field: _category(args, *spec) for field, spec in CATEGORIES.items()} | {field: _year(args, keys) for field, keys in YEARS.items()}
    out["failed"] = _error_kind(record.result["error"]) if is_error_result(record.result) else None
    return {k: v for k, v in out.items() if v is not None}


def shape(query: str, turn: dict[str, Any], *, follow_up: bool, outcome: str, seconds: float, today: date) -> dict[str, Any]:
    """`turn`: what this turn's graph steps returned, so that a failed turn never shows the one before."""
    calls: list[ToolCallRecord] = turn.get("tool_calls") or []
    notes, answer = turn.get("scope_notes") or [], turn.get("response_text") or ""
    asked = {n for r in calls for n in asked_countries(r)}
    groups = {g for n in asked if (g := _group(n))}
    places = {_place(n) for n in asked if not _group(n)} if len(asked) <= MAX_NAMED else set()
    added = {kind for kind, pattern in NOTES if any(pattern.search(n) for n in notes)} | ({"not in dataset"} if _NOT_COVERED.search(answer) else set())
    return {
        "date": today.isoformat(), "turn": "follow-up" if follow_up else "first", "class": c if (c := turn.get("classification")) in CLASSES else None,
        "tools": [_call(r) for r in calls], "places": sorted(places | set(listed_places(query))), "groups": sorted({*groups, *named_regions(query), *unrecognised_groups(query)}),
        "outcome": outcome, "partial": any(_PARTIAL.search(n) for n in notes), "answer_cap": bool(turn.get("output_cap_hit")), "call_cap": any(_CALL_CAP.search(n) for n in notes),
        "notes": sorted(added), "time": next((label for limit, label in TIMES if seconds < limit), "80 s or more"),
    }


def is_timeout(exc: BaseException) -> bool:
    seen: BaseException | None = exc
    while seen is not None:
        if isinstance(seen, TimeoutError) or "timeout" in type(seen).__name__.lower():
            return True
        seen = seen.__cause__ or seen.__context__
    return False


def folder() -> Path | None:
    raw = os.environ.get("AGENT_QUESTION_SHAPES_DIR", "").strip()
    return Path(raw).expanduser() if raw else None


def write(record: dict[str, Any], where: Path) -> None:
    """Adds the record at a random place among its day's, so that counting lines doesn't match them to the access log."""
    where.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = where / f"{record['date'][:7]}.jsonl"
    lines = path.read_text().splitlines() if path.exists() else []
    today = [i for i, line in enumerate(lines) if json.loads(line)["date"] == record["date"]]
    lines.insert(random.randint(today[0], today[-1] + 1) if today else len(lines), json.dumps(record, ensure_ascii=False))
    fd, temporary = tempfile.mkstemp(dir=where, prefix=".writing-")  # readable by the owner only
    try:
        with os.fdopen(fd, "w") as f:
            f.write("\n".join(lines) + "\n")
        os.replace(temporary, path)
    except BaseException:
        os.unlink(temporary)
        raise


def prune(where: Path, today: date) -> None:
    """A month goes on the first day of the same month a year later. So does any copy that a crash left half-way through `write`: both run without a
    pause in one event loop, so none found here is still being written."""
    for path in where.glob("????-??.jsonl"):
        first = date.fromisoformat(f"{path.stem}-01")
        if (today.year - first.year) * 12 + today.month - first.month >= KEEP_MONTHS:
            path.unlink()
    for path in where.glob(".writing-*"):
        path.unlink()


async def prune_daily() -> None:
    while where := folder():
        try:
            prune(where, date.today())
        except (OSError, ValueError) as exc:
            logger.warning("question shapes: could not remove old records (%s)", type(exc).__name__)
        midnight = datetime.combine(date.today() + timedelta(days=1), time(0, 1))
        await asyncio.sleep(max(60, (midnight - datetime.now()).total_seconds()))


def remember(query: str, turn: dict[str, Any], *, follow_up: bool, outcome: str, seconds: float) -> None:
    """Never raises, and logs the type of a failure only: its message could hold what was asked."""
    if (where := folder()) is None:
        return
    try:
        write(shape(query, turn, follow_up=follow_up, outcome=outcome, seconds=seconds, today=date.today()), where)
    except Exception as exc:
        logger.warning("question shapes: a record could not be written (%s)", type(exc).__name__)
