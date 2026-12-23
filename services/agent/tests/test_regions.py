"""An answer about a region names only that region's countries -- SPEC.md §15.18."""

import json
from datetime import date

import pytest
from langchain_core.messages import AIMessage, HumanMessage

from agent.assumptions import _REGIONS, named_regions
from agent.graph import _ComposedResponse, compose_response_node, route_after_ui_selection, ui_selection_node
from agent.regions import BLOCS, COUNTRIES, MEMBERS, allowed_countries, classification_note, countries_in, keep_region, region_fallback
from agent.state import AgentState, ToolCallRecord

from .fakes import ScriptedChatModel


def _mover(country, mt):
    return {"country": country, "co2_1990": 100.0, "co2_start": 100.0, "co2_latest": 100.0 + mt, "absolute_change": mt, "pct_change": mt}


def _rec(tool, result, **args):
    return ToolCallRecord(tool_name=tool, args=args, result=result, progress_label="Looking")


def _changes(ups, downs):
    return _rec("get_emissions_change_summary", {
        "scope": "sovereign", "baseline_year": 1990, "latest_year": 2025, "countries_with_data": 214, "increased_count": 159, "decreased_count": 55, "rank_by": "absolute",
        "top_increases": [_mover(c, 50.0) for c in ups], "top_decreases": [_mover(c, -50.0) for c in downs]})


WORLD = _changes(["China", "India", "Indonesia"], ["Russia", "Ukraine", "Germany"])
TOP = _rec("get_top_emitters", {"year": 2025, "n_ranked": 214, "top_n_share_pct": 71.1, "total_mt": 37000.0, "emitters": [{"country": c, "co2": 900.0} for c in ("China", "United States", "India")]}, n=3)


async def _answer(query, records, *replies):
    state = AgentState(current_query=query, messages=[HumanMessage(query), AIMessage("done")], tool_calls=records)
    state = state.model_copy(update=await ui_selection_node(state, llm=None))
    if records:
        state = state.model_copy(update=await compose_response_node(state, llm=ScriptedChatModel(replies)))
    return state


def _seen(state):
    return json.dumps([w.model_dump() for w in state.widgets] + [k.model_dump() for k in state.kpis] + state.follow_up_prompts) + state.response_text


async def test_a_world_ranking_with_no_african_country_gives_the_fixed_text_and_nothing_else():
    query = "How have Africa's CO2 emissions changed since 1990?"
    state = await _answer(query, [WORLD, TOP])  # no scripted reply: the model is not asked
    assert state.response_text == region_fallback("Africa") and state.widgets == [] and state.kpis == []
    assert countries_in(_seen(state)) == set() and state.scope_notes[0].startswith("The dataset has no regional total for Africa")


async def test_a_ranking_is_cut_to_the_region_and_drops_the_worlds_counts():
    state = await _answer("Which Asian country increased its emissions most?", [WORLD, TOP], _ComposedResponse(response_text="China rose most."))
    assert state.response_text == "China rose most."
    assert [w.title for w in state.widgets] == ["Asia: countries among the world's 6 biggest movers since 1990", "Asia: countries among the world's top 3 emitters (2025)"]
    assert countries_in(_seen(state)) <= MEMBERS["Asia"]
    for w in state.widgets:
        assert not {"increased_count", "countries_with_data", "n_ranked", "top_n_share_pct"} & set(w.summary) and "Asia" in w.summary["covers"]
    assert len(WORLD.result["top_decreases"]) == 3  # the saved result is not changed


async def test_a_country_from_outside_in_the_answers_text_is_replaced():
    nigeria = _rec("get_historical_emissions", {"gas": "co2", "unit": "Mt", "series": [{"name": "Nigeria", "years": [1990, 2025], "values": [40.0, 130.0]}]}, countries=["Nigeria"])
    query = "How have Africa's emissions changed?"
    ok = await _answer(query, [nigeria], _ComposedResponse(response_text="Nigeria's rose."))
    assert ok.response_text == "Nigeria's rose." and len(ok.widgets) == 1
    bad = await _answer(query, [nigeria], _ComposedResponse(response_text="Nigeria's rose, unlike the US."))
    assert bad.response_text == region_fallback("Africa") and len(bad.widgets) == 1


async def test_a_country_the_visitor_names_is_allowed():
    state = await _answer("Compare Africa with China since 1990", [WORLD], _ComposedResponse(response_text="China's rose."))
    assert state.response_text == "China's rose." and countries_in(_seen(state)) == {"China"}
    assert state.widgets[0].title.startswith("Africa and China: countries among the world's")


async def test_a_country_named_by_its_other_name_is_allowed():
    rok = _rec("get_historical_emissions", {"gas": "co2", "unit": "Mt", "series": [{"name": "South Korea", "years": [1990, 2025], "values": [250.0, 580.0]}]}, countries=["South Korea"])
    for name in ("ROK", "R.O.K.", "the Republic of Korea"):
        assert len((await _answer(f"compare Africa with {name}", [rok], _ComposedResponse(response_text="South Korea's rose."))).widgets) == 1
    assert countries_in("Africa with D.P.R.K.") == {"North Korea"}
    assert countries_in("DPRK and USA") == {"North Korea", "United States"}


async def test_a_total_over_other_countries_is_not_shown_as_the_regions():
    mix = _rec("get_gas_composition_by_decade", {"decades": ["2010s"], "series": [{"gas": "co2", "gas_label": "CO2", "share": [75.0]}]}, scope="sovereign")
    state = await _answer("What is Africa's gas mix by decade?", [mix])
    assert state.widgets == [] and state.response_text == region_fallback("Africa")
    allowed = allowed_countries(["Africa"], "")
    for outsider in ("USA", "US", "U.K.", "Germany"):
        assert keep_region([mix.model_copy(update={"args": {"countries": ["Nigeria", outsider]}})], allowed) == []
    assert len(keep_region([mix.model_copy(update={"args": {"countries": ["Nigeria"]}})], allowed)) == 1
    assert len(keep_region([mix], allowed, "Compare Africa's mix with the world's")) == 1
    assert len(keep_region([_rec("get_co2_concentration", {"summary": {"last_value": 425.0}})], allowed, "Africa and CO2 levels")) == 1


async def test_an_answer_given_without_a_lookup_is_checked_too():
    state = AgentState(current_query="And Africa?", messages=[HumanMessage("And Africa?"), AIMessage("China and India rose most.")])
    got = await ui_selection_node(state, llm=None)
    assert got["response_text"] == region_fallback("Africa") == got["widgets"][0].props["text"]


async def test_other_questions_are_untouched():
    state = await _answer("Which country cut emissions most since 1990?", [WORLD], _ComposedResponse(response_text="Russia fell most."))
    assert state.response_text == "Russia fell most." and "159 up, 55 down of 214" in state.widgets[0].title


def test_a_result_worked_out_with_outsiders_is_left_out_whole():
    share = _rec("get_country_cumulative_share", {"summary": {"countries": [{"name": "Nigeria"}, {"name": "China"}]}}, countries=["Nigeria", "China"])
    assert keep_region([share], allowed_countries(["Africa"], "Africa?")) == []


def test_every_region_has_members_and_every_member_is_a_country_in_the_data():
    names = {n for q in _REGIONS.values() if q for n in [q]} | {f"{d} Europe" for d in ("Western", "Eastern", "Northern", "Southern", "Central")}
    assert names <= set(MEMBERS)
    assert all(m and m <= COUNTRIES for m in MEMBERS.values())
    assert named_regions("western european emissions") == ["Western Europe"]
    assert len(MEMBERS["Africa"]) == 57 and len(MEMBERS["the European Union"]) == 27 and len(MEMBERS["the G20"]) == 19 and len(MEMBERS["the OECD"]) == 38


@pytest.mark.parametrize("country, inside, outside", [
    ("Egypt", ["Africa", "North Africa", "the Middle East", "BRICS"], ["Asia", "Sub-Saharan Africa", "Europe", "the G20"]),
    ("Russia", ["Europe", "Eastern Europe", "BRICS", "the G20"], ["Asia", "the European Union", "Central Europe", "Central Asia", "the G7", "the OECD"]),
    ("Turkey", ["Asia", "the Middle East", "the G20", "the OECD"], ["Europe", "the European Union", "Africa", "BRICS"]),
    ("Cyprus", ["Asia", "the European Union"], ["Europe", "Africa"]), ("Georgia", ["Asia"], ["Europe", "the Middle East", "the European Union"]),
    ("Sudan", ["Africa", "North Africa"], ["Sub-Saharan Africa", "the Middle East"]), ("Iran", ["Asia", "South Asia", "the Middle East", "BRICS"], ["Europe"]),
    ("Saudi Arabia", ["Asia", "the Middle East", "the G20"], ["BRICS"]), ("Taiwan", ["Asia", "East Asia"], ["Southeast Asia", "the G20"]), ("United Kingdom", ["Europe", "the G7"], ["the European Union"]),
    ("Mexico", ["North America", "Latin America", "the OECD"], ["South America"]), ("Greenland", ["North America"], ["Europe", "Scandinavia"]),
])
def test_borderline_members(country, inside, outside):
    assert [r for r in inside if country not in MEMBERS[r]] == [] and [r for r in outside if country in MEMBERS[r]] == []


def test_every_country_is_in_at_most_one_continent_and_every_bloc_list_has_a_date():
    continents = [MEMBERS[c] for c in ("Africa", "Asia", "Europe", "North America", "South America", "Oceania")]
    assert sum(map(len, continents)) == len(frozenset().union(*continents)) == len(COUNTRIES) - 1  # all but Antarctica
    assert set(BLOCS) == {"the European Union", "the G7", "the G20", "BRICS", "the OECD", "ASEAN"} and len(MEMBERS["BRICS"]) == 10
    assert all(date.fromisoformat(checked) >= date(2026, 12, 22) and MEMBERS[name] == members for name, (checked, members) in BLOCS.items())


async def test_borderline_members_in_an_answer():
    ranking = _changes(["Turkey", "Egypt", "China"], ["Russia", "Germany"])
    for query, shown in (("Which European country changed most?", {"Russia", "Germany"}), ("Which African country changed most?", {"Egypt"}),
                         ("Which Middle Eastern country changed most?", {"Turkey", "Egypt"}), ("Which EU country changed most?", {"Germany"})):
        state = await _answer(query, [ranking], _ComposedResponse(response_text="See the table."))
        assert countries_in(json.dumps([w.model_dump() for w in state.widgets])) == shown, query


def test_the_text_a_replaced_answer_gets():
    assert region_fallback("Africa") == (
        "There is no single figure for Africa here, only figures for individual countries. Tell me which countries in Africa you are interested in, and I can show theirs."
    )


@pytest.mark.parametrize("text, found", [
    ("Tell us about Niger", {"Niger"}), ("Nigeria", {"Nigeria"}), ("the US and the UK", {"United States", "United Kingdom"}), ("Côte d’Ivoire", {"Cote d'Ivoire"}),
    ("Guinea-Bissau", {"Guinea-Bissau"}), ("the Democratic Republic of the Congo", {"Democratic Republic of Congo"}), ("South Africa's", {"South Africa"}), ("Southern Africa", set()),
])
def test_country_names_are_found_whole(text, found):
    assert countries_in(text) == found


async def test_a_turn_that_only_read_the_country_list_uses_the_agents_own_answer():
    listed = _rec("list_countries", {"sovereign": ["Serbia", "Albania"]})
    text = "The dataset covers Serbia and Albania."
    state = AgentState(current_query="Which countries do you cover?", messages=[HumanMessage("Which countries do you cover?"), AIMessage(text)], tool_calls=[listed])
    got = await ui_selection_node(state, llm=None)
    assert got["response_text"] == text and route_after_ui_selection(state) == "finalize"
    for change in ({"messages": [AIMessage("")]}, {"tool_calls": [listed, WORLD]}, {"tool_calls": [_rec("list_countries", {"error": "x"})]}):
        assert route_after_ui_selection(state.model_copy(update=change)) == "compose_response"


@pytest.mark.parametrize("regions, note", [
    (["Africa"], "Regions follow the UN's geographic classification (M49)."), ([], None),
    (["the Middle East"], "The UN classification has no region called Middle East: the countries counted in it are this service's own choice."),
    (["BRICS"], "BRICS: member countries as of 22 December 2026."),
    (["Europe", "the European Union"], "Regions follow the UN's geographic classification (M49). The European Union: member countries as of 22 December 2026."),
])
def test_the_note_on_whose_list_of_countries_is_used(regions, note):
    assert classification_note(regions) == note


async def test_the_note_is_on_every_kind_of_region_answer():
    note = classification_note(["Africa"])
    for records in ([WORLD], []):  # figures or fixed text, and the agent's own text
        assert note in (await _answer("How have Africa's emissions changed?", records, _ComposedResponse(response_text="x"))).scope_notes
