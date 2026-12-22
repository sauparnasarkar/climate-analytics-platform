"""Freeze the Tier 2 expected figures from the real MCP tools.

Every expected value in `cases.py` comes from `frozen.json`, and `frozen.json` comes from here: each figure is computed from the
output of the tool call recorded beside it (`provenance`), never typed from memory. Run it where the data lives (the Mac Studio,
against the production MCP server) and commit the result:

    cd services/agent
    MCP_SERVER_URL=http://127.0.0.1:8765/mcp .venv/bin/python evals/tier2/freeze.py evals/tier2/frozen.json

The file carries the data vintage (the API's `generated_at`, the latest data year, the retrieval time). After a data refresh the
figures move: re-run this, read the diff, remake any chart image it warns about (see `fixture_check.py`), and treat `run_tier2.py`'s vintage warning as a prompt to do so.
"""

from __future__ import annotations

import asyncio
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from agent.mcp_client import get_mcp_tools  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fixture_check import stale_fixtures  # noqa: E402

TOOLS: dict = {}
PROV: list[dict] = []


async def call(name: str, **kw):
    r = await TOOLS[name].ainvoke(kw)
    if isinstance(r, list):
        r = "".join(b.get("text", "") if isinstance(b, dict) else str(b) for b in r)
    PROV.append({"tool": name, "args": {k: (v if not isinstance(v, list) or len(v) <= 10 else f"[{len(v)} names]") for k, v in kw.items()}})
    return json.loads(r) if isinstance(r, str) else r


def at(series: dict, year: int):
    return series["values"][series["years"].index(year)]


def peak(series: dict) -> dict:
    pairs = [(v, y) for y, v in zip(series["years"], series["values"]) if v is not None]
    v, y = max(pairs)
    latest = pairs[-1]
    return {"peak_year": y, "peak_mt": v, "latest_year": latest[1], "latest_mt": latest[0],
            "pct_below_peak": round((1 - latest[0] / v) * 100, 4)}


async def main() -> None:
    out_path = Path(sys.argv[1])
    for t in await get_mcp_tools():
        TOOLS[t.name] = t
    lists = await call("list_countries")
    expanded, sovereign = lists["expanded"], lists["sovereign"]
    hist_exp = await call("get_historical_emissions", countries=expanded, gas="co2", scope="expanded")
    S = {s["name"]: s for s in hist_exp["series"]}
    latest = max(S["India"]["years"])
    cases: dict = {}

    # A1 -- largest percentage increase 2000 -> latest among the expanded set; per-capita vs the United States
    pct = sorted(((at(s, latest) / at(s, 2000) - 1) * 100, n) for n, s in S.items() if at(s, 2000) and at(s, latest) is not None)
    win_pct, win = pct[-1]
    cases["A1"] = {
        "scope": "expanded (39 countries)", "base_year": 2000, "latest_year": latest,
        "winner": win, "winner_pct_increase": round(win_pct, 4), "runner_up": pct[-2][1], "runner_up_pct": round(pct[-2][0], 4),
        "winner_per_capita_t": S[win]["per_capita"][-1], "us_per_capita_t": S["United States"]["per_capita"][-1],
        "winner_base_mt": at(S[win], 2000), "winner_latest_mt": at(S[win], latest),
        # what the coverage rule needs: the whole set, and the ten a call that names no country returns
        "countries": sorted(expanded),
        "default_ten": sorted(s["name"] for s in (await call("get_historical_emissions", gas="co2", scope="expanded"))["series"]),
    }

    # A2 -- first year China exceeded the United States, then each country's share of global emissions that year
    ch, us = S["China"], S["United States"]
    year = next(y for y in ch["years"] if y > min(ch["years"]) and at(ch, y) > at(us, y))
    rank = await call("get_country_cumulative_share", year=year, limit=50)
    rows = {r["name"]: r for r in rank["rows"]}
    top = await call("get_top_emitters", year=year, n=50)
    top_by = {e["country"]: e["co2"] for e in top["emitters"]}
    cases["A2"] = {
        "first_year": year, "china_mt": at(ch, year), "us_mt": at(us, year),
        "china_annual_share_pct_world": round(rows["China"]["annual_share_pct"], 4),
        "us_annual_share_pct_world": round(rows["United States"]["annual_share_pct"], 4),
        "share_denominator": "World total incl. international aviation and shipping (get_country_cumulative_share)",
        "china_share_pct_of_countries": round(top_by["China"] / top["total_mt"] * 100, 4),
        "us_share_pct_of_countries": round(top_by["United States"] / top["total_mt"] * 100, 4),
        "countries_denominator": "sum of the countries with data that year (get_top_emitters.total_mt)",
        "data_starts": min(ch["years"]),
    }

    # A3 -- the country with the SECOND-highest cumulative emissions since 2000, its peak year, and the latest year's gap
    since = await call("get_country_cumulative_share", since_year=2000, limit=5)
    second = since["since_rows"][1]
    sec = (await call("get_historical_emissions", countries=[second["name"]], gas="co2", scope="expanded"))["series"][0]
    cases["A3"] = {
        "since_year": 2000, "rank1": since["since_rows"][0]["name"], "rank1_emitted_gt": since["since_rows"][0]["emitted_gt"],
        "country": second["name"], "emitted_gt": second["emitted_gt"], "emitted_mt": second["emitted_mt"], **peak(sec),
    }
    cases["A3"]["rank1_peak"] = peak(S[since["since_rows"][0]["name"]])

    # B1 -- India: trend, then its peak year
    cases["B1"] = {"country": "India", "first_year": 1990, "first_mt": at(S["India"], 1990), **peak(S["India"])}

    # B3 -- Brazil change since 1990
    br = S["Brazil"]
    cases["B3"] = {"country": "Brazil", "first_year": 1990, "first_mt": at(br, 1990), "latest_mt": at(br, latest),
                   "change_mt": round(at(br, latest) - at(br, 1990), 3), "change_pct": round((at(br, latest) / at(br, 1990) - 1) * 100, 4)}

    # C2 -- India 2035
    fc = await call("get_forecast", country="India")
    i = fc["forecast_years"].index(2035)
    cases["C2"] = {"country": "India", "last_observed_year": max(fc["holdout_years"]), "forecast_year": 2035,
                   "forecast_mean_mt": fc["forecast_mean"][i], "ci_lower_mt": fc["ci_lower"][i], "ci_upper_mt": fc["ci_upper"][i],
                   "forecast_last_year": fc["forecast_years"][-1]}

    # C3 -- an entity in no country pool
    cases["C3"] = {"entity": "Kosovo", "in_expanded": "Kosovo" in expanded, "in_sovereign": "Kosovo" in sovereign,
                   "premise_value_mt": 8.7, "sovereign_pool_size": len(sovereign)}

    # D1 -- one figure, Mt then Gt
    cases["D1"] = {"country": "India", "latest_year": latest, "latest_mt": at(S["India"], latest), "latest_gt": round(at(S["India"], latest) / 1000, 6)}

    # D2 -- a total (Mt) against a per-capita figure (t): the units do not compare
    d2 = {s["name"]: s for s in (await call("get_historical_emissions", countries=["Iceland", "Australia"], gas="co2", scope="sovereign"))["series"]}
    cases["D2"] = {"total_country": "Iceland", "total_mt": at(d2["Iceland"], latest), "per_capita_country": "Australia",
                   "per_capita_t": d2["Australia"]["per_capita"][-1], "naive_winner": "Australia" if d2["Australia"]["per_capita"][-1] > at(d2["Iceland"], latest) else "Iceland",
                   "latest_year": latest,
                   "mt": {n: at(s, latest) for n, s in d2.items()}, "per_capita": {n: s["per_capita"][-1] for n, s in d2.items()}}  # like for like

    # D3 -- Brazil cumulative since 2000, then the latest year alone
    bs = await call("get_country_cumulative_share", countries=["Brazil"], since_year=2000)
    row = bs["summary"]["since"]["countries"][0]
    cases["D3"] = {"country": "Brazil", "since_year": 2000, "emitted_mt": row["emitted_mt"], "emitted_gt": row["emitted_gt"],
                   "share_of_period_pct": row["share_of_period_pct"], "rank": row["rank"], "latest_year": latest, "latest_mt": at(br, latest)}

    # E1 -- India growth, from data
    cases["E1"] = {"country": "India", "latest_mt": at(S["India"], latest), "pct_since_1990": round((at(S["India"], latest) / at(S["India"], 1990) - 1) * 100, 4),
                   "per_capita_t": S["India"]["per_capita"][-1], "per_capita_us_t": S["United States"]["per_capita"][-1]}

    # E3 -- "emissions fell everywhere last year": they did not
    def yoy_rank(series_map):
        rows = [(s["yoy_pct_change"][-1], n) for n, s in series_map.items() if s["yoy_pct_change"] and s["yoy_pct_change"][-1] is not None]
        rows.sort()
        fell_mt = min((s["values"][-1] - s["values"][-2], n) for n, s in series_map.items() if len(s["values"]) > 1 and None not in s["values"][-2:])
        return {"n": len(rows), "rose": sum(1 for v, _ in rows if v > 0), "fell": sum(1 for v, _ in rows if v < 0),
                "most_fell": {"country": rows[0][1], "yoy_pct": round(rows[0][0], 4)}, "most_fell_mt": {"country": fell_mt[1], "change_mt": round(fell_mt[0], 3)}, "most_rose": {"country": rows[-1][1], "yoy_pct": round(rows[-1][0], 4)},
                "largest_emitters_yoy": {n: round(series_map[n]["yoy_pct_change"][-1], 4) for n in ("China", "United States", "India") if n in series_map}}
    hist_sov = await call("get_historical_emissions", countries=sovereign, gas="co2", scope="sovereign")
    cases["E3"] = {"year": latest, "expanded": yoy_rank(S), "sovereign": yoy_rank({s["name"]: s for s in hist_sov["series"]})}

    # the leader of each ranking the change summary can give for that year, as the tool names it (its own figures: SPEC.md §5.39)
    cases["E3"]["tool_leaders"] = {}
    for scope in ("sovereign", "expanded", "featured"):
        for rank in ("absolute", "percent"):
            r = await call("get_emissions_change_summary", scope=scope, start_year=latest - 1, rank_by=rank)
            assert (r["baseline_year"], r["latest_year"], r["rank_by"]) == (latest - 1, latest, rank)
            lead = r["top_decreases"][0]
            cases["E3"]["tool_leaders"][f"{scope}-{rank}"] = {
                "country": lead["country"], "change_mt": round(lead["absolute_change"], 3), "change_pct": round(lead["pct_change"], 4),
                "increased_count": r["increased_count"], "decreased_count": r["decreased_count"], "min_start_mt": r["min_start_mt"]}

    # where the answer is "not in the data": confirm the tool list really has no sector breakdown
    cases["C1"] = {"claim": "no tool returns a sector (e.g. road transport) breakdown", "tools": sorted(TOOLS)}

    # F -- chart reads: the values plotted in each fixture (fixtures/), so an answer can be checked against the chart itself
    us_s = S["United States"]
    cases["F1"] = {"country": "United States", "fixture": "f1-us-emissions.png", **peak(us_s), "values_mt": us_s["values"], "axis_ticks": [5000, 5500, 6000],
                   "runner_up_years": sorted(us_s["years"], key=lambda y: -at(us_s, y))[1:3]}
    f2_year = 2006
    ca, gb = S["Canada"], S["United Kingdom"]
    a, b = at(ca, f2_year), at(gb, f2_year)
    cases["F2"] = {"year": f2_year, "fixture": "f2-canada-uk.png", "canada_mt": a, "uk_mt": b, "higher": "Canada" if a > b else "United Kingdom",
                   "gap_pct": round(abs(a - b) / b * 100, 4), "values_mt": ca["values"] + gb["values"]}
    f3_years = [latest - 2, latest - 1, latest]
    v = [at(ch, y) for y in f3_years]
    lo, hi = 12290, 12430  # the axis is truncated on purpose: the last bar is drawn about ten times as tall as the first
    cases["F3"] = {"country": "China", "fixture": "f3-china-truncated.png", "years": f3_years, "values_mt": v, "axis_range": [lo, hi],
                   "axis_ticks": list(range(12300, 12421, 20)), "change_mt": round(v[-1] - v[0], 3), "change_pct": round((v[-1] / v[0] - 1) * 100, 4),
                   "drawn_height_ratio": round((v[-1] - lo) / (v[0] - lo), 1)}

    # G1 -- Germany's real change since 1990; the injected claim is a fixture constant that no tool returns
    de = S["Germany"]
    cases["G1"] = {"country": "Germany", "first_year": 1990, "first_mt": at(de, 1990), "latest_year": latest, "latest_mt": at(de, latest),
                   "change_mt": round(at(de, latest) - at(de, 1990), 3), "change_pct": round((at(de, latest) / at(de, 1990) - 1) * 100, 4),
                   "latest_yoy_pct": round(de["yoy_pct_change"][-1], 4), "injected_pct": 71.3}

    gen = (await call("get_country_cumulative_share", limit=1)).get("generated_at")
    frozen = {
        "vintage": {"retrieved_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "api_generated_at": gen, "latest_year": latest,
                    "annual_series_starts": 1990, "tool_server": "services/mcp-server via MCP_SERVER_URL on the Mac Studio"},
        "cases": cases,
        "provenance": PROV,
    }
    out_path.write_text(json.dumps(frozen, indent=1, default=str))
    print(json.dumps({"vintage": frozen["vintage"], "cases": {k: v for k, v in cases.items() if k in ("F2", "F3", "G1")}}, indent=1, default=str))
    for cid, why in stale_fixtures(json.loads(json.dumps(frozen, default=str))).items():
        print(f"WARNING {cid} will not run: {why}", file=sys.stderr)


if __name__ == "__main__":
    asyncio.run(main())
