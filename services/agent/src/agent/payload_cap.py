"""Model-facing payload cap -- SPEC.md §15.4.

The widget needs a tool's full series; the model does not. `tools_node` stores every result in
full in `ToolCallRecord.result` (the widget's source and the thread cache's value) and hands the
model the capped copy built here. The MCP tools deliberately return full data (mcp-server
SPEC.md §5.1 convention 3), so this server-agnostic trimming lives on the agent side.

What is capped is only what the model cannot use: long evenly-sampled series (its `summary`,
`fit` and envelope already describe the full series), and bulky provenance/diagnostic blocks that
answer no question (per-source methodology prose, the land-use weight scan). Envelope fields
(`note`, `caveats`, `attribution`) and every `summary` are never touched. Yearly emissions for more
than MAX_FULL_SERIES countries become one row per country: in full, 39 countries were 67,000 tokens.
Tools not listed here pass through unchanged, and prompt_limit.py bounds the whole prompt.
"""

from __future__ import annotations

import copy
import json
import re
from typing import Any

from .summaries import _start_year

MODEL_POINT_CAP = 25
MAX_FULL_SHARES = 10  # country-share series shown point by point: more only happens for a bloc (SPEC.md §15.21)
SAMPLE_NOTE = (
    "Long series are shown to you as an evenly spaced sample (first and last always included); "
    "`summary`, `fit` and the `*_total` counts describe the full series."
)
# Source-record fields that are long prose or URLs, not answer material; the licence, coverage,
# release and caveats stay.
_SOURCE_DROP = ("methodology", "citations", "required_citation_format", "source_urls", "land_use_license_note")


def compact_json(value: Any) -> str:
    """JSON as every model sees it: no layout, and "CO₂" as itself instead of an escape."""
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def sample_evenly(items: list, cap: int = MODEL_POINT_CAP) -> list:
    n = len(items)
    if n <= cap:
        return items
    indices = sorted({round(i * (n - 1) / (cap - 1)) for i in range(cap)})
    return [items[i] for i in indices]


def _cap_list(container: dict, key: str, total_key: str, shown_key: str) -> bool:
    items = container.get(key)
    if not isinstance(items, list) or len(items) <= MODEL_POINT_CAP:
        return False
    container[total_key], container[shown_key] = len(items), MODEL_POINT_CAP
    container[key] = sample_evenly(items)
    container[shown_key] = len(container[key])
    return True


def _cap_points(result: dict) -> bool:
    return _cap_list(result, "points", "points_total", "points_shown")


def _cap_relationship(result: dict) -> bool:
    changed = _cap_points(result)
    ctx = result.get("fit_context")
    if isinstance(ctx, dict) and "land_use_weight_scan" in ctx:
        ctx["land_use_weight_scan"] = "omitted from this view (diagnostic); ask for the methodology to see it"
        changed = True
    return changed


def _cap_composition(result: dict) -> bool:
    return _cap_list(result, "years", "years_total", "years_shown")


def _cap_share(result: dict) -> bool:
    changed = False
    if len(result.get("series") or []) > MAX_FULL_SHARES:
        result["series"] = "omitted from this view; `summary.countries` has every country's figures"
        changed = True
    for series in result.get("series") or []:
        if isinstance(series, dict):
            changed |= _cap_points(series)
    # One World-total entry per year (about 175 from 1850): the widget draws Rest of world from them, the model does not need them -- `summary.rest_of_world` and
    # `summary.world_cumulative_gt` already carry what it can quote. (This runs on the model's copy; the widget keeps the full result.)
    remainder = result.get("remainder_series")
    if isinstance(remainder, list) and remainder:
        result["remainder_series"] = f"omitted from this view ({len(remainder)} yearly World totals); use summary.rest_of_world"
        changed = True
    return changed


def _cap_metadata(result: dict) -> bool:
    changed = False
    for source in result.get("sources") or []:
        if isinstance(source, dict):
            for field in _SOURCE_DROP:
                changed |= source.pop(field, None) is not None
    return changed


def _cap_methodology(result: dict) -> bool:
    ctx = (result.get("headline_derivation") or {}).get("fit_context")
    if isinstance(ctx, dict) and "land_use_weight_scan" in ctx:
        ctx["land_use_weight_scan"] = "omitted from this view (diagnostic)"
        return True
    return False


MAX_FULL_SERIES = 5
_ROW_YEARS = (1990, 2000, 2010, 2020)
_YEAR_IN_QUERY = re.compile(r"\b(?:19|20)\d\d\b")


def _short(value: Any) -> Any:
    return value if not isinstance(value, (int, float)) else round(value, 1 if abs(value) >= 10 else 3)


def _cap_historical(result: dict, query: str) -> bool:
    """One row per country: selected yearly values, change and peak figures, plus per-capita,
    carbon-intensity and year-on-year rates. Named years are reselected for each question."""
    series = [s for s in result.get("series") or [] if isinstance(s, dict)]
    if len(series) <= MAX_FULL_SERIES:
        return False
    all_years = sorted({y for s in series for y in s.get("years") or []})
    if not all_years:
        return False
    first, last = all_years[0], all_years[-1]
    asked = {int(y) for y in _YEAR_IN_QUERY.findall(query)}
    years = sorted(({first, last, *_ROW_YEARS} | asked) & set(all_years))
    asked_years = sorted((asked & set(years)) - {last})
    shown = [y for y in years if y != last]  # latest_year and latest_value already say it
    start = _start_year(query)
    start = start if start in years else first
    rows = []
    for s in series:
        by_year = {
            k: dict(zip(s.get("years") or [], s.get(k) or []))
            for k in ("values", "per_capita", "per_gdp", "yoy_pct_change")
        }
        values = {y: v for y, v in by_year["values"].items() if v is not None}
        own_last = max(values, default=None)  # a country's data can end before the others'
        own_start = start if start in values else min(values, default=None)  # or begin after them
        a, b = values.get(own_start), values.get(own_last)
        peak = max(values, key=values.get, default=None)
        latest = {
            k: max(((y, v) for y, v in by_year[k].items() if v is not None), default=(None, None))
            for k in ("per_capita", "per_gdp", "yoy_pct_change")
        }
        rows.append(
            [
                s.get("name"),
                *(_short(values.get(y)) for y in shown),
                own_last,
                _short(b),
                own_start,
                round((b - a) / a * 100, 1) if a and b is not None and a > 0 else None,
                peak,
                _short(values.get(peak)),
                latest["per_capita"][0],
                _short(latest["per_capita"][1]),
                latest["per_gdp"][0],
                _short(latest["per_gdp"][1]),
                latest["yoy_pct_change"][0],
                _short(latest["yoy_pct_change"][1]),
                *(_short(by_year["per_capita"].get(y)) for y in asked_years),
                *(_short(by_year["per_gdp"].get(y)) for y in asked_years),
            ]
        )
    result["series"] = {
        "columns": [
            "country",
            *(str(y) for y in shown),
            "latest_year",
            "latest_value",
            "change_from_year",
            "change_pct_to_latest",
            "peak_year",
            "peak_value",
            "per_capita_latest_year",
            "per_capita_latest",
            "per_gdp_latest_year",
            "per_gdp_latest",
            "yoy_pct_latest_year",
            "yoy_pct_latest",
            *(f"per_capita_{y}" for y in asked_years),
            *(f"per_gdp_{y}" for y in asked_years),
        ],
        "rows": rows,
    }
    return True


ROWS_NOTE = (
    "One row per country instead of every year; the user's chart has them all. For other years, call again with at most "
    f"{MAX_FULL_SERIES} countries. Do not split a list you already have here into several calls."
)

_CAPPERS = {
    "get_co2_concentration": _cap_points,
    "get_temperature_anomaly": _cap_points,
    "get_emissions_temperature_relationship": _cap_relationship,
    "get_ghg_composition": _cap_composition,
    "get_country_cumulative_share": _cap_share,
    "get_correlation_metadata": _cap_metadata,
    "get_methodology_notes": _cap_methodology,
}


def cap_for_model(tool_name: str, result: Any, query: str = "") -> tuple[Any, bool]:
    """(what the model sees, whether anything was trimmed). The input is never mutated."""
    if tool_name == "get_historical_emissions" and isinstance(result, dict) and "error" not in result:
        view = dict(result)
        if not _cap_historical(view, query):
            return result, False
        view["model_view_note"] = ROWS_NOTE
        return view, True
    capper = _CAPPERS.get(tool_name)
    if capper is None or not isinstance(result, dict) or "error" in result:
        return result, False
    view = copy.deepcopy(result)
    if not capper(view):
        return result, False
    view["model_view_note"] = SAMPLE_NOTE
    return view, True
