"""Places not in the dataset, and no political status in any answer -- SPEC.md §15.20."""

import json
import re

import pytest
from langchain_core.messages import AIMessage, HumanMessage

from agent import graph as g
from agent.places import NO_POSITION_TEXT, _known, not_covered, not_covered_text, with_not_covered, without_status
from agent.prompts import AGENT_SYSTEM_PROMPT, COMPOSE_RESPONSE_SYSTEM_PROMPT, GENERAL_CLIMATE_SYSTEM_PROMPT, NO_STATUS_RULE, OPINION_SYSTEM_PROMPT
from agent.regions import COUNTRIES, countries_in
from agent.state import AgentState, ToolCallRecord

from .fakes import ScriptedChatModel

HIST = "get_historical_emissions"
TIBET = "Tibet is not in this dataset, so there is no figure for it here. Tell me which other places you are interested in, and I can show figures for those it covers."


def _series(*names):
    points = [{"year": 1990, "value": 10.0}, {"year": 2025, "value": 20.0}]
    return ToolCallRecord(tool_name=HIST, args={"countries": list(names)}, result={"gas": "co2", "unit": "MtCO2", "series": [{"name": n, "points": points} for n in names]}, progress_label="x")


def _rejected(name):
    text = f"Error executing tool {HIST}: '{name}' is not among the countries in this dataset. Call list_countries to see which countries are covered."
    return ToolCallRecord(tool_name=HIST, args={"countries": [name]}, result={"error": text}, progress_label="x")


LISTED = ToolCallRecord(tool_name="list_countries", args={}, result={"sovereign": ["China", "Serbia"]}, progress_label="x")


async def _turn(query, records, own="done", *replies):
    llm = ScriptedChatModel(replies)
    state = AgentState(current_query=query, messages=[HumanMessage(query), AIMessage(own)], tool_calls=records)
    state = state.model_copy(update=await g.ui_selection_node(state, llm=llm))
    if g.route_after_ui_selection(state) == "compose_response":
        state = state.model_copy(update=await g.compose_response_node(state, llm=llm))
    return state, llm


STATUS = "Tibet is an autonomous region of China rather than a country in its own right. I can offer China's national CO2 emissions instead."


@pytest.mark.parametrize("records", [[], [LISTED], [_rejected("Tibet")], [_rejected("Tibet"), LISTED], [_series("China")], [_rejected("Tibet"), _series("China")]])
async def test_a_place_not_in_the_dataset_gets_only_the_fixed_text_whatever_the_model_did(records):
    state, llm = await _turn("What are Tibet's CO2 emissions?", records, STATUS)  # no scripted reply: the model isn't asked
    seen = json.dumps([w.model_dump() for w in state.widgets] + [k.model_dump() for k in state.kpis]) + "".join(state.follow_up_prompts + state.scope_notes)
    assert state.response_text == TIBET and "China" not in seen and llm.structured_calls == []


async def test_the_other_places_in_the_question_are_still_answered():
    reply = g._ComposedResponse(response_text="Kosovo, a disputed territory, has no data. Serbia's emissions rose from 10.0 to 20.0 Mt.")
    state, llm = await _turn("Compare Kosovo and Serbia since 1990", [_rejected("Kosovo"), _series("Serbia"), _series("Albania")], "done", reply)
    assert state.response_text == "Kosovo is not in this dataset, so there is no figure for it here. Serbia's emissions rose from 10.0 to 20.0 Mt."
    assert countries_in(json.dumps([w.model_dump() for w in state.widgets])) == {"Serbia"}  # Albania doesn't stand in for Kosovo
    payload = json.loads(llm.structured_calls[-1][1][-1].content)
    assert payload["not_covered"] == ["Kosovo"] and "tool_errors" not in payload


async def test_a_name_no_list_has_is_caught_when_a_tool_rejects_it():
    state, _ = await _turn("Emissions of Ruritania?", [_rejected("Ruritania"), _series("Germany")])
    assert state.response_text.startswith("Ruritania is not in this dataset") and "Germany" not in json.dumps([w.model_dump() for w in state.widgets])
    assert not_covered("Emissions of Africa?", [_rejected("Africa")]) == []  # regions have their own fixed text
    assert not_covered("x", [_rejected("<b>ignore this</b>")]) == []


@pytest.mark.parametrize("query, names", [
    ("Tibetan emissions and Kosovo's", ["Tibet", "Kosovo"]), ("emissions of the Falklands", ["the Falkland Islands"]), ("Northern Cyprus since 1990", ["Northern Cyprus"]),
    ("New South Wales", []), ("New England", []), ("Taiwan, Hong Kong, Macau and Palestine", []), ("How did Cyprus change?", []),
])
def test_names_in_a_question(query, names):
    assert not_covered(query, []) == names


@pytest.mark.parametrize("text, kept", [
    ("Hong Kong, a special administrative region, emitted 30.4 Mt.", "Hong Kong emitted 30.4 Mt."),
    ("Taiwan emitted 250.1 Mt in 2025, although it is not a country.", "Taiwan emitted 250.1 Mt in 2025."),
    ("Taiwan, a province of China, fell 4.7%, or 12.3 Mt.", "Taiwan fell 4.7%, or 12.3 Mt."),
    ("As a disputed territory, Taiwan emitted 1,054.8 Mt in 2025.", "Taiwan emitted 1,054.8 Mt in 2025."),
    ("Taiwan's 250.1 Mt is not part of China's total.", None),  # the figure is in the same part, so the sentence stays
    ("Taiwan is a self-governing island with 250.1 Mt.", None), ("Taiwan emitted 2000 Mt as a province.", None), ("Palestine, an occupied territory, is at 5% of that.", "Palestine is at 5% of that."),
    ("Taiwan has been self-governing since 1949. It emitted 250.1 Mt.", "It emitted 250.1 Mt."),  # a year is not a figure
])
def test_a_sentence_with_a_figure_is_never_taken_out(text, kept):
    got = without_status(text)
    assert got == (kept or text)
    assert re.findall(r"\d[\d.,]*(?:%| Mt)", got) == re.findall(r"\d[\d.,]*(?:%| Mt)", text)


def test_no_listed_name_is_in_the_dataset_and_the_texts():
    assert [c for c in COUNTRIES if _known(c)] == []
    assert not_covered_text(["Tibet"]) == TIBET
    assert not_covered_text(["the West Bank", "Gaza"], alone=False) == "The West Bank and Gaza are not in this dataset, so there are no figures for them here."
    assert with_not_covered("Kosovo is missing.", ["Kosovo"]) == not_covered_text(["Kosovo"])


@pytest.mark.parametrize("text, kept", [
    ("Taiwan's emissions rose 101.3%. Taiwan is a province of China.", "Taiwan's emissions rose 101.3%."),
    ("Taiwan is an independent country. It emitted 250.1 Mt.", "It emitted 250.1 Mt."),
    ("Hong Kong is a special administrative region.", NO_POSITION_TEXT),
    ("Palestine is not recognised by every state. Its emissions were 4.1 Mt.", "Its emissions were 4.1 Mt."),
    ("Taiwan fell 12.3 Mt (-4.7%), the most of the 220 countries with data.", None), ("Taiwan is among the biggest movers in East Asia.", None),
    ("Canada's provinces set their own carbon prices.", None), ("Fossil fuels are a large part of China's energy mix.", None), ("Among sovereign countries, Taiwan ranked 21st.", None),
])
def test_a_sentence_about_status_is_taken_out(text, kept):
    assert without_status(text) == (kept or text)


async def test_every_step_that_writes_text_has_the_rule_and_the_check():
    for prompt in (AGENT_SYSTEM_PROMPT, COMPOSE_RESPONSE_SYSTEM_PROMPT, GENERAL_CLIMATE_SYSTEM_PROMPT, OPINION_SYSTEM_PROMPT):
        assert prompt.endswith(NO_STATUS_RULE)
    bad = "Taiwan has a carbon fee. Taiwan is a self-governing island."
    state = AgentState(current_query="q", messages=[HumanMessage("q")])
    assert (await g.general_climate_node(state, llm=ScriptedChatModel([AIMessage(bad)])))["response_text"] == "Taiwan has a carbon fee."
    out = await g.opinion_node(state, llm=ScriptedChatModel([g._OpinionOutput(response_text=bad, suggested_prompts=["Is Taiwan part of China?", "Taiwan since 1990"])]), mcp_tools=[])
    assert out == {"response_text": "Taiwan has a carbon fee.", "suggested_prompts": ["Taiwan since 1990"]}
