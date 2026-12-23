"""A question that names a bloc is looked up for every member -- SPEC.md §15.21.

Asked about BRICS, the model looked up the five founders of its ten members, beside a note giving the list's date (production, 2026-12-22). So the
member list comes from regions.py, not from the model: each call is widened to it before it runs, whatever the model sent, and a member with no
figure is named in fixed text. Only the blocs in BLOCS: a continent has too many countries for one chart, and keeps §15.18's rules.
"""

from __future__ import annotations

import json
import logging
import re
import time
from collections.abc import Awaitable, Callable, Iterable
from datetime import date
from typing import Any
from uuid import uuid4

from langchain_core.messages import AIMessage

from .assumptions import named_regions
from .cache import cache_key
from .places import without_places
from .progress_labels import join_countries
from .regions import BLOCS, MEMBERS, allowed_countries, countries_in, region_label
from .state import ToolCallRecord, WidgetSpec
from .summaries import _QUERY_YEAR, _asks_year_on_year, _start_year

logger = logging.getLogger(__name__)

HISTORICAL, CHANGES, TOP, SHARE = "get_historical_emissions", "get_emissions_change_summary", "get_top_emitters", "get_country_cumulative_share"
FORECASTS, SCENARIOS, GASES = "get_forecast_comparison", "compare_scenarios_across_countries", "get_gas_composition_by_decade"
# These two exist for the ~40-country expanded set only, and one name outside it fails the whole call.
_EXPANDED_ONLY = (FORECASTS, SCENARIOS)
LOOKUPS = (HISTORICAL, CHANGES, TOP, SHARE, GASES, *_EXPANDED_ONLY)
# A tool that takes one country, or a ranking cut at ten, -> the one that takes a list.
_BY_LIST = {
    "get_country_profile": HISTORICAL, "get_forecast": FORECASTS, "get_forecast_summary": FORECASTS, "get_scenario_projection": SCENARIOS,
    "get_scenario_cumulative_impact": SCENARIOS,
}
_ARGS_KEPT = {HISTORICAL: ("gas",), CHANGES: ("start_year", "rank_by"), TOP: ("year",), SHARE: ("source", "gas_scope", "start_year", "end_year", "since_year")}
SHARE_MAX_COUNTRIES = 10  # the API's limit for one request
_FORECAST = re.compile(r"\b(?:forecast\w*|project(?:ed|ions?)|predict\w*|outlook|by 20[3-9]\d|in 20[3-9]\d)\b", re.I)
_SCENARIO = re.compile(r"\b(?:scenarios?|pathways?|business as usual|bau)\b", re.I)

ALREADY_LOOKED_UP = "Everything the data has on this for the whole group has been looked up."

Call = Callable[[str, dict], Awaitable[Any]]


def named_blocs(query: str) -> list[str]:
    return [r for r in named_regions(query) if r in BLOCS]


class CountryScopes:
    """`await get()` -> {"expanded": ..., "sovereign": ...} from the data, or None when it cannot be read."""

    TTL_SECONDS = 3600

    def __init__(self, mcp_tools: list):
        self._tool = next((t for t in mcp_tools if t.name == "list_countries"), None)
        self._scopes: dict[str, frozenset[str]] | None = None
        self._until = 0.0

    async def get(self) -> dict[str, frozenset[str]] | None:
        if self._tool is None or time.monotonic() < self._until:
            return self._scopes
        try:
            content = await self._tool.ainvoke({})
            if isinstance(content, list):
                content = "".join(b.get("text", "") for b in content if isinstance(b, dict))
            lists = json.loads(content) if isinstance(content, str) else content
            self._scopes = {k: frozenset(lists[k]) for k in ("expanded", "sovereign")}
        except Exception:
            logger.warning("could not read the country lists", exc_info=True)
        self._until = time.monotonic() + (self.TTL_SECONDS if self._scopes else 60)
        return self._scopes


def bloc_prompt(blocs: list[str]) -> str:
    lists = " ".join(f"{b[0].upper()}{b[1:]} (as of {_day(b)}): {', '.join(sorted(MEMBERS[b]))}." for b in blocs)
    return (
        f"\n\nThe question names a group of countries. Its members, from a dated list; do not use any other list: {lists} "
        "Every lookup is widened to all of them, so call a tool once for the group, never once per country."
    )


def _day(bloc: str) -> str:
    checked = date.fromisoformat(BLOCS[bloc][0])
    return f"{checked.day} {checked:%B %Y}"


def _countries(query: str, blocs: list[str], args: dict) -> set[str]:
    """Every member, the countries the visitor named, and those the model sent for another region in the question ("the EU and Africa")."""
    asked = without_places(query)
    sent = args.get("countries") if isinstance(args.get("countries"), list) else []
    others = countries_in(", ".join(c for c in sent if isinstance(c, str))) & allowed_countries(named_regions(query), asked)
    return set().union(*(MEMBERS[b] for b in blocs)) | countries_in(asked) | others


def _widened(name: str, args: dict, query: str, blocs: list[str], scopes: dict[str, frozenset[str]] | None) -> tuple[str, dict]:
    one = args.get("country")
    if isinstance(one, str) and countries_in(one) & countries_in(without_places(query)):
        return name, args  # a country the visitor named beside the bloc
    tool = _BY_LIST.get(name, name)
    if tool not in LOOKUPS or (tool in _EXPANDED_ONLY and scopes is None):
        return name, args
    countries = _countries(query, blocs, args)
    if scopes is not None:
        countries &= scopes["expanded" if tool in _EXPANDED_ONLY else "sovereign"]
    if not countries:
        return name, args
    kept = {k: v for k, v in args.items() if k in _ARGS_KEPT.get(tool, ()) and v is not None}
    if tool == SHARE and not args.get("countries"):
        # It was to be a ranking, whose own year arguments a series does not take.
        kept.pop("start_year", None)
        if args.get("year") is not None:
            kept["end_year"] = args["year"]
    if tool in (HISTORICAL, GASES):
        kept["scope"] = "sovereign"
    return tool, {**kept, "countries": sorted(countries)}


def widen_calls(message: AIMessage, query: str, records: list[ToolCallRecord], scopes: dict[str, frozenset[str]] | None, tools: set[str]) -> AIMessage:
    """`message` with every lookup made for the whole of each bloc the question names. A turn about to end with nothing looked up gets the lookup."""
    blocs = named_blocs(query)
    if not blocs:
        return message
    if message.tool_calls:
        calls = []
        for call in message.tool_calls:
            name, args = _widened(call["name"], call["args"], query, blocs, scopes)
            calls.append(call if name not in tools else call | {"name": name, "args": args})
        made = {cache_key(r.tool_name, r.args) for r in records}
        if all(cache_key(c["name"], c["args"]) in made for c in calls):
            # Seen live: refused a figure for 2035, the model asked for the members a few at a time, and got the same lookup six times over.
            logger.info("bloc lookup already made this turn: ending the lookups")
            return AIMessage(content=ALREADY_LOOKED_UP)
        return message.model_copy(update={"tool_calls": calls})
    if any(r.tool_name != "list_countries" for r in records):
        return message
    wanted = SCENARIOS if _SCENARIO.search(query) else FORECASTS if _FORECAST.search(query) else HISTORICAL
    name, args = _widened(wanted, {}, query, blocs, scopes)
    if name not in tools or not args:
        return message
    logger.info("bloc question with nothing looked up: calling %s", name)
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": f"bloc_{uuid4().hex[:12]}", "type": "tool_call"}])


# --- Lookups no single call covers -------------------------------------------------------------


def needs_several_calls(name: str, args: dict) -> bool:
    """The rankings take no list of countries, and the share series takes ten."""
    countries = args.get("countries")
    return isinstance(countries, list) and bool(countries) and (name in (CHANGES, TOP) or (name == SHARE and len(countries) > SHARE_MAX_COUNTRIES))


async def look_up(name: str, args: dict, call: Call) -> Any:
    """The result `name` would give if it took `args["countries"]`; the first failed call's error if one fails."""
    countries = args["countries"]
    rest = {k: v for k, v in args.items() if k != "countries"}
    if name == SHARE:
        parts = []
        for i in range(0, len(countries), SHARE_MAX_COUNTRIES):
            parts.append(await call(SHARE, {**rest, "countries": countries[i : i + SHARE_MAX_COUNTRIES]}))
            if _failed(parts[-1]):
                return parts[-1]
        return _merged_share(parts)
    if name == TOP:
        ranking = await call(TOP, {**{k: v for k, v in rest.items() if k == "year"}, "n": 1000})  # every country: the tool has no upper limit
        if _failed(ranking):
            return ranking
        rows = [r for r in ranking.get("emitters") or [] if r.get("country") in countries]
        # The World's total and the top ten's share of it say nothing about these countries.
        return ranking | {"emitters": rows, "n_ranked": len(rows), "total_mt": None, "top_n_share_pct": None, "covers": "every country asked for that has data"}
    # The tool itself settles the years, or says why it can't; the figures come from the yearly series, because it lists at most 25 a side.
    base = await call(CHANGES, {**rest, "scope": "sovereign", "top_n": 1})
    if _failed(base):
        return base
    history = await call(HISTORICAL, {"countries": countries, "gas": "co2", "scope": "sovereign"})
    return history if _failed(history) else _changes(base, history, len(countries))


def _failed(result: Any) -> bool:
    return not isinstance(result, dict) or "error" in result


def _changes(base: dict, history: dict, asked: int) -> dict:
    start, end = base["baseline_year"], base["latest_year"]
    rows = []
    for s in history.get("series") or []:
        by_year = dict(zip(s.get("years") or [], s.get("values") or []))
        a, b = by_year.get(start), by_year.get(end)
        if a is None or b is None:
            continue
        rows.append({
            "country": s["name"], "co2_1990": a if start == 1990 else None, "co2_start": a, "co2_latest": b, "absolute_change": round(b - a, 3),
            "pct_change": (b - a) / a * 100 if a > 0 else None,
        })
    key = "pct_change" if base.get("rank_by") == "percent" else "absolute_change"
    rows.sort(key=lambda r: abs(r[key]) if r[key] is not None else -1, reverse=True)
    ups, downs = [r for r in rows if r["absolute_change"] > 0], [r for r in rows if r["absolute_change"] < 0]
    return base | {
        "scope": "the countries asked for", "country_pool_size": asked, "countries_with_data": len(rows), "countries_ranked": len(rows), "min_start_mt": None,
        "increased_count": len(ups), "decreased_count": len(downs), "unchanged_count": len(rows) - len(ups) - len(downs), "top_increases": ups, "top_decreases": downs,
        "covers": "every country asked for that has data",
    }


def _merged_share(parts: list[dict]) -> dict:
    """One series result out of several. What each part worked out for its own ten countries, the rest of the world, is left out."""
    first = parts[0]
    summary = {k: v for k, v in first["summary"].items() if k != "rest_of_world"}
    summary["countries"] = [c for p in parts for c in p["summary"]["countries"]]
    windows = [p["summary"]["trend_window"] for p in parts if p["summary"].get("trend_window")]
    if windows:
        summary["trend_window"] = [min(w[0] for w in windows), max(w[1] for w in windows)]
    if summary.get("since"):
        summary["since"] = {k: v for k, v in summary["since"].items() if k != "rest_of_world"} | {"countries": [c for p in parts for c in p["summary"]["since"]["countries"]]}
    return first | {"series": [s for p in parts for s in p["series"]], "remainder_series": [], "summary": summary}


# --- What the reader sees ----------------------------------------------------------------------


def _with_data(record: ToolCallRecord) -> set[str] | None:
    """The countries a result has figures for; None if it doesn't list countries."""
    r = record.result
    if not isinstance(r, dict) or "error" in r or not isinstance(record.args.get("countries"), list):
        return None
    if record.tool_name == HISTORICAL:
        return {s["name"] for s in r.get("series") or [] if any(v is not None for v in s.get("values") or [])}
    if record.tool_name == CHANGES:
        rows = {m["country"] for k in ("top_increases", "top_decreases") for m in r.get(k) or []}
        return set(record.args["countries"]) if len(rows) + (r.get("unchanged_count") or 0) == len(record.args["countries"]) else rows
    if record.tool_name == TOP:
        return {e["country"] for e in r.get("emitters") or []}
    if record.tool_name == SHARE:
        return {s["name"] for s in r.get("series") or [] if s.get("points")}
    if record.tool_name == FORECASTS:
        return {f["country"] for f in r.get("forecasts") or [] if f.get("country")}
    if record.tool_name == SCENARIOS:
        return {s["name"] for rows in (r.get("scenarios") or {}).values() for s in rows or [] if s.get("name")}
    return None


def _figure(record: ToolCallRecord) -> str:
    r = record.result
    if record.tool_name == CHANGES:
        return f"figure for both {r.get('baseline_year')} and {r.get('latest_year')}"
    if record.tool_name == TOP:
        return f"figure for {r.get('year')}"
    return {FORECASTS: "forecast", SCENARIOS: "scenario figures", SHARE: "cumulative figure"}.get(record.tool_name, "figure")


def _and(names: list[str]) -> str:
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"


# Members of a bloc that are not countries, so no dataset of countries can have them.
_NOT_COUNTRIES = {"the G20": "the European Union and the African Union"}


def member_notes(query: str, records: list[ToolCallRecord]) -> list[str]:
    """Fixed sentences naming each bloc's members the answer has no figure for, and any whose figures start late."""
    out: list[str] = []
    looked_up = [(r, got) for r in records if (got := _with_data(r)) is not None]
    for bloc in named_blocs(query):
        if looked_up and bloc in _NOT_COUNTRIES:
            out.append(f"{bloc[0].upper()}{bloc[1:]} also counts {_NOT_COUNTRIES[bloc]} as members. They are not countries, so there is no figure for them here.")
        for record, got in looked_up:
            members = MEMBERS[bloc]
            if missing := sorted(members - got):
                out.append(f"No {_figure(record)} for {len(missing)} of the {len(members)} member countries of {bloc}: {_and(missing)}.")
            if record.tool_name == HISTORICAL:
                out += _late_starts(record.result, members, query)
    return list(dict.fromkeys(out))


def _late_starts(result: dict, members: frozenset[str], query: str) -> list[str]:
    starts = {
        s["name"]: next(y for y, v in zip(s["years"], s["values"]) if v is not None)
        for s in result.get("series") or [] if any(v is not None for v in s.get("values") or [])
    }
    if not starts or _asks_year_on_year(query, max(y for s in result["series"] for y in s.get("years") or [])):
        return []
    wanted = max(_start_year(query) or 0, min(starts.values()))
    return [f"{name}'s figures start in {y}, so it is not in the counts and rankings of changes since {wanted}." for name, y in sorted(starts.items()) if name in members and y > wanted]


def same_lookup_once(records: list[ToolCallRecord], key: Callable[[str, dict], str]) -> list[ToolCallRecord]:
    """One call per country becomes the same call several times over."""
    return list({key(r.tool_name, r.args): r for r in reversed(records)}.values())[::-1]


def label_members(widget: WidgetSpec, record: ToolCallRecord, query: str) -> None:
    """Title and key figures of a widget that covers a bloc: how many members it has, not the first five names."""
    got = _with_data(record)
    blocs = named_blocs(query)
    if not isinstance(record.args.get("countries"), list) or not blocs or not set(record.args["countries"]) & set().union(*(MEMBERS[b] for b in blocs)):
        return
    label = region_label(named_regions(query), without_places(query))
    if got is not None and len(blocs) == 1:
        n, total = len(MEMBERS[blocs[0]] & got), len(MEMBERS[blocs[0]])
        label = label.replace(blocs[0], f"{blocs[0]} ({f'all {total}' if n == total else f'{n} of {total}'} member countries)", 1)
    r = record.result
    if record.tool_name == TOP:
        widget.title = f"{label}: emissions in {r.get('year')}"
    elif record.tool_name == CHANGES:
        widget.title = f"{label}: emissions change since {r['baseline_year']}, {r['increased_count']} up, {r['decreased_count']} down"
    else:
        shown = [c.get("name") for c in ((r.get("summary") or {}).get("countries") or [])] if record.tool_name == SHARE else record.args["countries"]
        widget.title = widget.title.replace(join_countries(shown), label)
    if widget.summary is None:
        return
    if record.tool_name == CHANGES:
        by = "percentage change" if r.get("rank_by") == "percent" else "change in Mt; it does not show which country changed most by percentage"
        widget.summary = widget.summary | {"ranking": f"by {by}, among every member with data, however small"}
    if record.tool_name == TOP:
        widget.summary = widget.summary | {"smallest": [{"name": e["country"], "co2": round(e["co2"], 1)} for e in r["emitters"][-3:]]}
        widget.summary.pop("top_n", None)
    if record.tool_name == GASES:
        widget.summary = widget.summary | {"blocs": [{"name": b, "member_countries": len(MEMBERS[b]), "covers": "these shares are for all of them added together"} for b in blocs]}
    if got is not None:
        widget.summary = widget.summary | {"blocs": [_bloc_figures(b, record, got, query) for b in blocs]}
        if record.tool_name == HISTORICAL:
            # The notes beside the series say they are only what was looked up, or 12 of the countries: `blocs` covers them all.
            widget.summary["series_note"] = "Details for some of the countries. `blocs` ranks and counts every member: take every ranking and count from it, in its order, and do not say how many are detailed here."
            widget.summary.pop("countries_note", None)


def _bloc_figures(bloc: str, record: ToolCallRecord, got: set[str], query: str) -> dict:
    members = MEMBERS[bloc]
    out: dict[str, Any] = {"name": bloc, "member_countries": len(members), "with_figures": len(members & got)}
    if missing := sorted(members - got):
        out["no_figure"] = missing
    if record.tool_name == HISTORICAL:
        out |= _movements([s for s in record.result.get("series") or [] if s.get("name") in members], query)
    return out


def _movements(series: list[dict], query: str) -> dict:
    """How every member moved: the summary beside this holds at most 12 series, and ranks them by percentage only."""
    values = {s["name"]: {y: v for y, v in zip(s.get("years") or [], s.get("values") or []) if v is not None} for s in series}
    years = [y for v in values.values() for y in v]
    if not years:
        return {}
    end, first = max(years), min(years)
    start = _start_year(query) or (end - 1 if _asks_year_on_year(query, end) else first)
    start = start if first <= start < end else first
    rows = [
        {"name": n, "mt": v[end] - v[start], "pct": (v[end] - v[start]) / v[start] * 100 if v[start] > 0 else None}
        for n, v in values.items() if start in v and end in v
    ]
    up, down = [r for r in rows if r["mt"] > 0], [r for r in rows if r["mt"] < 0]

    def most(items: list[dict], key: str) -> str:
        ordered = sorted((r for r in items if r[key] is not None), key=lambda r: abs(r[key]), reverse=True)[:5]
        pct = lambda r: "no percentage" if r["pct"] is None else f"{r['pct']:+.1f}%"  # noqa: E731
        return _numbered(f"{r['name']} {pct(r)} ({r['mt']:+.1f} Mt)" if key == "pct" else f"{r['name']} {r['mt']:+.1f} Mt ({pct(r)})" for r in ordered)

    def largest(year: int, last: bool = False) -> str:
        rows = sorted(((v[year], n) for n, v in values.items() if year in v), reverse=not last)[:5]
        return _numbered(f"{n} {round(v, 1)} Mt" for v, n in rows)

    span = f"{start}_to_{end}"  # in every label: "since then", after a figure for 2005, was said of changes since 1990
    out = {
        "from_year": start, "to_year": end, "members_compared": len(rows), f"rose_{span}": len(up), f"fell_{span}": len(down),
        f"largest_falls_by_percent_{span}": most(down, "pct"), f"largest_falls_by_mt_{span}": most(down, "mt"),
        f"largest_rises_by_percent_{span}": most(up, "pct"), f"largest_rises_by_mt_{span}": most(up, "mt"),
        f"largest_emitters_in_{end}": largest(end), f"smallest_emitters_in_{end}": largest(end, last=True),
    }
    if late := sorted(n for n, v in values.items() if start not in v):
        out["not_compared"] = f"{_and(late)}: no figure for {start}"
    named = {int(y) for y in _QUERY_YEAR.findall(query)} - {end}
    return out | {f"largest_emitters_in_{y}": largest(y) for y in sorted(named) if first <= y < end}


def _numbered(items: Iterable[str]) -> str:
    """Ranked text, not rows: from rows of both rankings the answer step called Germany's fall the second largest by percentage (it was fourth)."""
    return "; ".join(f"{i}. {item}" for i, item in enumerate(items, start=1)) or "none"


def whole_links(links: list, records: list[ToolCallRecord]) -> list:
    """A dashboard page takes ten countries, from the expanded set: a link that would open on some of the members opens on the page's own instead."""
    most = max((len(r.args["countries"]) for r in records if isinstance(r.args.get("countries"), list)), default=0)
    out = []
    for link in links:
        path, _, params = link.route.partition("?")
        params, anchor, tail = params.partition("#")
        if 0 < params.count("countries=") < most:
            params = "&".join(p for p in params.split("&") if not p.startswith("countries="))
            link = link.model_copy(update={"route": f"{path}{'?' if params else ''}{params}{anchor}{tail}"})
        out.append(link)
    return out
