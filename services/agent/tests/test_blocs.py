"""A question that names a bloc is looked up for every member -- SPEC.md §15.21. The fake tools refuse what the real ones refuse."""

import json

import pytest
from langchain_core.messages import AIMessage
from langchain_core.tools import StructuredTool, ToolException

from agent.assumptions import named_regions
from agent.blocs import CHANGES, FORECASTS, GASES, HISTORICAL, SCENARIOS, SHARE, TOP, named_blocs, widen_calls
from agent.graph import build_graph
from agent.regions import BLOCS, COUNTRIES, MEMBERS
from agent.state import ToolCallRecord

from .fakes import ScriptedChatModel

EXPANDED = frozenset(
    "Algeria, Argentina, Australia, Bangladesh, Brazil, Canada, China, Egypt, France, Germany, India, Indonesia, Iran, Iraq, Italy, Japan, Kazakhstan, Kuwait, Malaysia, Mexico, Netherlands, Nigeria, "
    "Pakistan, Philippines, Poland, Russia, Saudi Arabia, South Africa, South Korea, Spain, Taiwan, Thailand, Turkey, Ukraine, United Kingdom, United States, Uzbekistan, Venezuela, Vietnam".split(", ")
)
SCOPES = {"expanded": EXPANDED, "sovereign": COUNTRIES}
YEARS = list(range(1990, 2026))
SIZE = {c: 10.0 + i for i, c in enumerate(sorted(COUNTRIES))}
FALLING = {"Germany", "Russia", "Malta", "Italy"}
ALL_TOOLS = {HISTORICAL, CHANGES, TOP, SHARE, GASES, FORECASTS, SCENARIOS}


def _value(country, year):
    if country == "East Timor" and year < 1994:
        return None
    step = -0.004 * (1 + sorted(FALLING).index(country)) if country in FALLING else 0.02
    return round(SIZE[country] * (1 + step * (year - 1990)), 3)


def _tools(log):
    def check(countries, scope="sovereign", most=250):
        if len(countries) > most:
            raise ToolException(f"at most {most} countries per request ({len(countries)} given)")
        for c in countries:
            if c not in SCOPES[scope]:
                raise ToolException(f"'{c}' is a real country, but it is outside this tool's scope.")

    def list_countries():
        return json.dumps({"featured": [], "expanded": sorted(EXPANDED), "sovereign": sorted(COUNTRIES)})

    def get_historical_emissions(countries: list[str] | None = None, gas: str = "co2", scope: str = "expanded"):
        log.append((HISTORICAL, countries))
        check(countries, scope)
        return json.dumps({"gas": gas, "series": [{"name": c, "years": YEARS, "values": [_value(c, y) for y in YEARS], "in_expanded_scope": c in EXPANDED} for c in countries]})

    def get_emissions_change_summary(scope: str = "sovereign", top_n: int = 10, start_year: int = 1990, rank_by: str = "absolute"):
        if scope != "featured":  # that one is the agent reading the latest year
            log.append((CHANGES, None))
        if top_n > 25 or start_year > 2024:
            raise ToolException("start_year must be from 1990 to 2024.")
        return json.dumps({"scope": scope, "baseline_year": start_year, "latest_year": 2025, "rank_by": rank_by, "countries_with_data": 214, "increased_count": 159, "decreased_count": 55,
                           "min_start_mt": 5.0 if rank_by == "percent" else None, "top_increases": [], "top_decreases": []})

    def get_top_emitters(year: int | None = None, n: int = 10):
        log.append((TOP, None))
        rows = sorted(({"country": c, "iso_code": "X", "co2": v} for c in COUNTRIES if (v := _value(c, year or 2025)) is not None), key=lambda r: -r["co2"])
        return json.dumps({"year": year or 2025, "emitters": rows[:n], "n_ranked": len(rows), "total_mt": 1.0, "top_n_share_pct": 50.0})

    def get_country_cumulative_share(countries: list[str] | None = None, start_year: int | None = None, end_year: int | None = None, since_year: int | None = None, year: int | None = None, limit: int | None = None):
        log.append((SHARE, countries))
        check(countries, most=10)
        assert year is None and limit is None
        since = {"since": {"year": since_year, "period": f"{since_year}–2025", "rest_of_world": {"emitted_gt": 1}, "countries": [{"name": c, "emitted_gt": 1.0, "base_cumulative_mt": 1.0} for c in countries]}} if since_year else {}
        return json.dumps({"source": "owid_co2", "mode": "series", "remainder_series": [{"year": 2025}], "series": [{"country": c, "name": c, "points": [{"year": 2025, "share_pct": 1.0}]} for c in countries],
                           "summary": {"mode": "series", "rest_of_world": {"share_pct": 1}, "trend_window": [1990, 2025], "countries": [{"name": c, "last_share_pct": 1.0} for c in countries]} | since})

    def get_forecast_comparison(countries: list[str] | None = None, scope: str = "expanded"):
        log.append((FORECASTS, countries))
        check(countries, "expanded")
        return json.dumps({"forecasts": [{"country": c, "hist_years": [2024], "hist_co2": [1.0], "forecast_years": [2035], "forecast_co2": [2.0]} for c in countries]})

    def compare_scenarios_across_countries(countries: list[str]):
        log.append((SCENARIOS, countries))
        check(countries, "expanded")
        return json.dumps({"countries": countries, "scenarios": {"BAU": [{"name": c, "years": [2026, 2040], "values": [1.0, 2.0]} for c in countries]}})

    def get_gas_composition_by_decade(countries: list[str] | None = None, scope: str = "expanded"):
        log.append((GASES, countries))
        check(countries, scope)
        return json.dumps({"decades": [1990], "series": [{"gas": "co2", "gas_label": "CO2", "share": [100.0]}]})

    def get_country_profile(country: str):
        log.append(("get_country_profile", [country]))
        return json.dumps({"country": country})

    fns = [list_countries, get_historical_emissions, get_emissions_change_summary, get_top_emitters, get_country_cumulative_share, get_forecast_comparison, compare_scenarios_across_countries,
           get_gas_composition_by_decade, get_country_profile]
    return [StructuredTool.from_function(f, name=f.__name__, description=f.__name__, handle_tool_error=True) for f in fns]


def _call(name, id="c1", **args):
    return {"name": name, "args": args, "id": id, "type": "tool_call"}


async def _ask(query, *calls, fixed_text=False):
    """The whole graph; the model makes `calls` in one step (none: it answers at once), then stops."""
    log = []
    script = [{"classification": "data_query"}, AIMessage(content="" if calls else "I can't do that.", tool_calls=list(calls)), AIMessage(content="done"), {"response_text": "See the chart."}]
    llm = ScriptedChatModel(script)
    graph = await build_graph(llm=llm, mcp_tools=_tools(log))
    out = await graph.ainvoke({"current_query": query}, config={"configurable": {"thread_id": "t"}})
    assert llm.exhausted is not fixed_text
    return out, log, llm


def _summary(out, i=0):
    return out["widgets"][i].summary


NAME = {"the European Union": "EU", "the G7": "G7", "the G20": "G20", "BRICS": "BRICS", "the OECD": "OECD", "ASEAN": "ASEAN"}


@pytest.mark.parametrize("bloc", BLOCS)
async def test_every_member_is_looked_up_however_few_the_model_asked_for(bloc):
    members = MEMBERS[bloc]
    out, _, _ = await _ask(f"How have {NAME[bloc]} emissions changed since 1990?", _call(HISTORICAL, countries=sorted(members)[:3], gas="co2"))
    [record] = out["tool_calls"]
    assert {s["name"] for s in record.result["series"]} == members == set(record.args["countries"])
    assert f"(all {len(members)} member countries)" in out["widgets"][0].title
    [figures] = _summary(out)["blocs"]
    compared = len(members - {"East Timor"})
    assert figures["member_countries"] == figures["with_figures"] == len(members) and "no_figure" not in figures
    assert figures["members_compared"] == compared == figures["rose_1990_to_2025"] + figures["fell_1990_to_2025"] and figures["fell_1990_to_2025"] == len(members & FALLING)


@pytest.mark.parametrize("bloc", BLOCS)
@pytest.mark.parametrize("tool, args", [
    (CHANGES, {"start_year": 2000}), (CHANGES, {"rank_by": "percent"}), (TOP, {"year": 2010, "n": 5}), (SHARE, {"countries": ["Germany", "Brazil"], "since_year": 1990}), (SHARE, {"limit": 10}),
    (GASES, {}), (FORECASTS, {}), (SCENARIOS, {"countries": ["Brazil"]}),
])
async def test_every_tool_covers_every_member_it_can(bloc, tool, args):
    out, _, _ = await _ask(f"Tell me about {NAME[bloc]} emissions", _call(tool, **args))
    [record] = out["tool_calls"]
    can = MEMBERS[bloc] & EXPANDED if tool in (FORECASTS, SCENARIOS) else MEMBERS[bloc]
    assert "error" not in record.result and set(record.args["countries"]) == can
    if args == {"rank_by": "percent"}:
        can -= {"East Timor"}  # nothing for 1990
    r = record.result
    got = {CHANGES: lambda: {m["country"] for k in ("top_increases", "top_decreases") for m in r[k]}, TOP: lambda: {e["country"] for e in r["emitters"]}, SHARE: lambda: {c["name"] for c in r["summary"]["countries"]},
           GASES: lambda: can, FORECASTS: lambda: {f["country"] for f in r["forecasts"]}, SCENARIOS: lambda: {s["name"] for s in r["scenarios"]["BAU"]}}[tool]()
    assert got == can and len(out["widgets"]) == 1
    if missing := sorted(MEMBERS[bloc] - can):
        note = next(n for n in out["scope_notes"] if n.startswith("No "))
        assert all(m in note for m in missing) and f"{len(missing)} of the {len(MEMBERS[bloc])} member countries of {bloc}" in note
        assert _summary(out)["blocs"][0]["no_figure"] == missing if _summary(out) else True
    else:
        assert not any(n.startswith("No ") for n in out["scope_notes"])


async def test_a_change_ranking_has_the_blocs_own_counts_and_every_mover():
    out, _, _ = await _ask("Which EU country cut emissions most since 1990?", _call(CHANGES))
    [w], [r] = out["widgets"], out["tool_calls"]
    assert w.title == "the European Union (all 27 member countries): emissions change since 1990, 24 up, 3 down"
    downs = r.result["top_decreases"]
    assert {d["country"] for d in downs} == {"Germany", "Italy", "Malta"} and downs == sorted(downs, key=lambda d: d["absolute_change"])
    assert downs[0]["co2_1990"] == downs[0]["co2_start"] and downs[0]["absolute_change"] == round(downs[0]["co2_latest"] - downs[0]["co2_start"], 3)
    assert w.summary["ranking"].startswith("by change in Mt") and w.summary["countries_with_data"] == 27 and "biggest" not in w.title


async def test_a_member_with_no_figure_is_named_in_fixed_text():
    out, _, _ = await _ask("Which ASEAN country's emissions rose most since 1990?", _call(CHANGES))
    assert "No figure for both 1990 and 2025 for 1 of the 11 member countries of ASEAN: East Timor." in out["scope_notes"] and "(10 of 11 member countries)" in out["widgets"][0].title
    out, _, _ = await _ask("How have ASEAN emissions changed since 1990?", _call(HISTORICAL))
    assert "East Timor's figures start in 1994, so it is not in the counts and rankings of changes since 1990." in out["scope_notes"]
    [b] = _summary(out)["blocs"]
    assert b["not_compared"] == "East Timor: no figure for 1990" and b["members_compared"] == 10
    out, _, _ = await _ask("Which ASEAN country's emissions rose most last year?", _call(HISTORICAL))
    assert not any("East Timor" in n for n in out["scope_notes"]) and _summary(out)["blocs"][0]["from_year"] == 2024
    out, _, _ = await _ask("Forecast BRICS emissions", _call(FORECASTS))
    assert "No forecast for 2 of the 10 member countries of BRICS: Ethiopia and United Arab Emirates." in out["scope_notes"]


async def test_the_g20s_two_members_that_are_not_countries_are_named():
    out, _, _ = await _ask("Who emits most in the G20?", _call(TOP))
    assert "The G20 also counts the European Union and the African Union as members. They are not countries, so there is no figure for them here." in out["scope_notes"]


async def test_nothing_looked_up_makes_the_lookup():
    out, log, _ = await _ask("How have G20 emissions changed since 1990?")
    assert log == [(HISTORICAL, sorted(MEMBERS["the G20"]))] and out["response_text"] == "See the chart."
    assert (await _ask("What will BRICS emissions be by 2035?"))[1][0] == (FORECASTS, sorted(MEMBERS["BRICS"] & EXPANDED))
    assert (await _ask("Compare the scenarios for the G7"))[1][0][0] == SCENARIOS


async def test_one_call_per_country_becomes_one_lookup_and_one_chart():
    out, log, _ = await _ask("Show the profile of each BRICS country", *(_call("get_country_profile", id=f"c{i}", country=c) for i, c in enumerate(("Brazil", "Russia", "India"))))
    assert log == [(HISTORICAL, sorted(MEMBERS["BRICS"]))] and len(out["widgets"]) == 1
    answered = {m.tool_call_id for m in out["messages"] if getattr(m, "tool_call_id", None)}
    assert answered == {"c0", "c1", "c2"}  # every call still gets its reply


async def test_countries_named_beside_the_bloc_and_two_blocs():
    out, _, _ = await _ask("Compare BRICS with Japan since 1990", _call(HISTORICAL, countries=["Brazil", "Japan", "France"]))
    assert set(out["tool_calls"][0].args["countries"]) == MEMBERS["BRICS"] | {"Japan"}  # France was the model's own idea
    assert out["widgets"][0].title == "Historical emissions – BRICS (all 10 member countries) and Japan"
    out, _, _ = await _ask("Compare the G7 and BRICS since 1990", _call(HISTORICAL))
    assert set(out["tool_calls"][0].args["countries"]) == MEMBERS["the G7"] | MEMBERS["BRICS"] and [b["member_countries"] for b in _summary(out)["blocs"]] == [7, 10]
    out, _, _ = await _ask("Compare the EU with Nigeria and Africa", _call(HISTORICAL, countries=["Germany", "Nigeria", "Kenya"]))
    assert set(out["tool_calls"][0].args["countries"]) == MEMBERS["the European Union"] | {"Nigeria", "Kenya"}
    message = AIMessage(content="", tool_calls=[_call("get_country_profile", country="Germany")])
    assert widen_calls(message, "Show Germany's profile beside the EU", [], SCOPES, ALL_TOOLS).tool_calls == message.tool_calls


async def test_a_merged_share_keeps_no_figure_worked_out_for_ten_countries():
    out, log, _ = await _ask("How much has each EU country emitted since 1990?", _call(SHARE, since_year=1990))
    assert [len(c) for _, c in log] == [10, 10, 7]
    r = out["tool_calls"][0].result
    assert len(r["series"]) == len(r["summary"]["since"]["countries"]) == 27 and r["remainder_series"] == []
    assert "rest_of_world" not in r["summary"] and "rest_of_world" not in r["summary"]["since"] and out["widgets"][0].view == "emitted_lines"
    assert out["widgets"][0].title == "Emitted 1990–2025, GtCO₂ – the European Union (all 27 member countries)"


async def test_a_failed_part_fails_the_lookup_with_its_reason():
    out, _, _ = await _ask("EU changes", _call(CHANGES, start_year=2030), fixed_text=True)
    assert out["tool_calls"][0].result == {"error": "start_year must be from 1990 to 2024."} and out["widgets"] == []


async def test_a_link_never_opens_on_some_of_the_members():
    out, _, _ = await _ask("How have EU emissions changed since 1990?", _call(HISTORICAL))
    assert out["follow_up_links"] and not any("countries=" in link.route for link in out["follow_up_links"])
    out, _, _ = await _ask("How have G7 emissions changed since 1990?", _call(HISTORICAL))
    assert any(link.route.count("countries=") == 7 for link in out["follow_up_links"])


async def test_the_model_is_given_the_dated_list():
    seen = []

    class Spy(ScriptedChatModel):
        async def ainvoke(self, messages):
            seen.append(messages[0].content)
            return await super().ainvoke(messages)

    llm = Spy([AIMessage(content="", tool_calls=[_call(TOP)])])
    from agent.graph import agent_node
    from agent.state import AgentState

    await agent_node(AgentState(current_query="BRICS emitters"), llm=llm, mcp_tools=_tools([]))
    assert "BRICS (as of 22 December 2026): Brazil, China, Egypt, Ethiopia, India, Indonesia, Iran, Russia, South Africa, United Arab Emirates." in str(seen[0])


def test_other_questions_are_untouched():
    message = AIMessage(content="", tool_calls=[_call(HISTORICAL, countries=["Kenya"])])
    for query in ("How have Africa's emissions changed?", "Compare Germany and France", "Which non-EU country emits most?", "Which countries outside the G7 emit most?"):
        assert widen_calls(message, query, [], SCOPES, ALL_TOOLS) is message and named_blocs(query) == []
    assert named_regions("non-EU countries") == [] and named_regions("the EU") == ["the European Union"]


def test_without_the_country_lists_a_forecast_is_left_as_the_model_sent_it():
    message = AIMessage(content="", tool_calls=[_call(FORECASTS, countries=["Brazil"]), _call(HISTORICAL, id="c2")])
    got = widen_calls(message, "BRICS", [], None, ALL_TOOLS).tool_calls
    assert got[0]["args"] == {"countries": ["Brazil"]} and set(got[1]["args"]["countries"]) == MEMBERS["BRICS"]


def test_a_failed_lookup_is_not_made_again():
    failed = ToolCallRecord(tool_name=HISTORICAL, args={}, result={"error": "x"}, progress_label="")
    message = AIMessage(content="done")
    assert widen_calls(message, "BRICS", [failed], SCOPES, ALL_TOOLS) is message


def test_the_same_lookup_in_other_words_ends_the_lookups():
    first = widen_calls(AIMessage(content="", tool_calls=[_call(FORECASTS)]), "BRICS forecasts", [], SCOPES, ALL_TOOLS).tool_calls[0]
    made = [ToolCallRecord(tool_name=FORECASTS, args=first["args"], result={"forecasts": []}, progress_label="")]
    again = AIMessage(content="", tool_calls=[_call(FORECASTS, countries=["Brazil"]), _call("get_forecast", id="c2", country="India")])
    assert widen_calls(again, "BRICS forecasts", made, SCOPES, ALL_TOOLS).tool_calls == []
    more = AIMessage(content="", tool_calls=[_call(FORECASTS), _call(HISTORICAL, id="c2")])
    assert [c["name"] for c in widen_calls(more, "BRICS forecasts", made, SCOPES, ALL_TOOLS).tool_calls] == [FORECASTS, HISTORICAL]  # each call needs its reply


async def test_the_answer_step_gets_numbered_rankings_of_every_member():
    out, _, _ = await _ask("How have EU emissions changed since 2000, and which emitted most in 2005?", _call(HISTORICAL))
    [b] = _summary(out)["blocs"]
    values = {c: (_value(c, 2000), _value(c, 2025)) for c in MEMBERS["the European Union"]}
    by_pct = sorted((c for c in values if values[c][1] < values[c][0]), key=lambda c: values[c][1] / values[c][0])
    assert [x.split(". ")[1].split(" -")[0] for x in b["largest_falls_by_percent_2000_to_2025"].split("; ")] == by_pct
    top = max(MEMBERS["the European Union"], key=lambda c: _value(c, 2005))
    assert b["from_year"] == 2000 and b["largest_emitters_in_2005"].startswith(f"1. {top} {round(_value(top, 2005), 1)} Mt; 2. ") and b["largest_emitters_in_2005"].count(";") == 4
    assert "12 of" not in _summary(out)["series_note"] and "countries_note" not in _summary(out)


async def test_a_gas_mix_says_it_adds_every_member_together():
    out, _, _ = await _ask("What is the EU's gas mix by decade?", _call(GASES))
    assert _summary(out)["blocs"] == [{"name": "the European Union", "member_countries": 27, "covers": "these shares are for all of them added together"}]
