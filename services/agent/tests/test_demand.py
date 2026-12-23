"""Demand is counted by name only -- SPEC.md §15.23."""

import logging

import pytest
from langchain_core.messages import AIMessage, HumanMessage

from agent.blocs import named_blocs
from agent.demand import GROUPS, ISO_NAMES, PLACES, rejected_names, unrecognised_groups
from agent.graph import guardrail_router_node, ui_selection_node
from agent.regions import countries_in
from agent.state import AgentState, ToolCallRecord
from agent.tracing import _INSTRUMENTED_LOGGERS

from .fakes import ScriptedChatModel


def _rejected(name):
    return ToolCallRecord(tool_name="get_historical_emissions", args={}, result={"error": f"'{name}' is not among the countries in this dataset. Ask for another."}, progress_label="")


@pytest.mark.parametrize("query, found", [
    ("How much do OPEC countries emit?", ["OPEC"]), ("opec+ emissions", ["OPEC+"]), ("Compare NATO and Mercosur", ["NATO", "Mercosur"]), ("the Nordic countries", ["Nordic countries"]),
    ("the least developed countries", ["Least developed countries"]), ("developing countries' share", ["Developing countries"]), ("small island developing states", ["Small island states"]),
    ("Commonwealth of Independent States", ["CIS"]), ("What are the basic facts?", []), ("How have BRICS, EU, G7 and G20 emissions changed?", []), ("my senator's emissions", []), ("Has Taiwan's fallen?", []),
])
def test_groups_are_found_by_the_name_on_the_list(query, found):
    assert unrecognised_groups(query) == found


def test_a_group_with_a_member_list_is_not_on_this_one():
    assert [g for g in GROUPS if named_blocs(g)] == []


async def test_a_question_leaves_only_names_in_the_log(caplog):
    query = "I am Jo Smith of 5 Elm Road, what do OPEC and Kosovo emit?"
    with caplog.at_level(logging.INFO, logger="agent.demand"):
        await guardrail_router_node(AgentState(current_query=query), llm=ScriptedChatModel([{"classification": "data_query"}]))
        calls = [_rejected("Kosovo"), _rejected("Kosovo"), _rejected("jo@example.com, 5 Elm Road\nfake line"), _rejected("Show emissions for Jo Smith"), _rejected("Jo Smith")]
        await ui_selection_node(AgentState(current_query=query, messages=[HumanMessage(query), AIMessage("done")], tool_calls=calls), llm=None)
    lines = [r.getMessage() for r in caplog.records if r.name == "agent.demand"]
    assert lines == ["demand kind=group name=OPEC", "demand kind=rejected name=Kosovo", "demand kind=rejected name=(other)"]
    assert not any(w in " ".join(lines) for w in ("Smith", "Elm", "@")) and "agent.demand" not in _INSTRUMENTED_LOGGERS


def test_only_not_in_the_dataset_errors_count():
    failed = ToolCallRecord(tool_name="x", args={}, result={"error": "The climate API is unavailable."}, progress_label="")
    assert rejected_names([failed, _rejected("Atlantis"), ToolCallRecord(tool_name="x", args={}, result={"series": []}, progress_label="")]) == ["(other)"]


@pytest.mark.parametrize("name, logged", [
    ("Kosovo", ["Kosovo"]), ("the state of california", ["California"]), ("Africa", ["Africa"]), ("Mercosur", ["Mercosur"]), ("Jane Smith", ["(other)"]), ("Jordan Smith", ["(other)"]), ("Jordan", ["Jordan"]), ("the Falklands", ["Falkland Islands"]),
    ("Curacao", ["Curaçao"]), ("The Isle of Man", ["Isle of Man"]), ("Guam", ["Guam"]), ("Svalbard", ["Svalbard and Jan Mayen"]), ("New Jersey", ["(other)"]), ("African Union", ["African Union"]),
    ("East African Community", ["East African Community"]), ("OPEC", ["OPEC"]), ("CEMAC", ["CEMAC"]), ("ECCAS", ["ECCAS"]), ("NaTo", ["NATO"]), ("cemac", ["CEMAC"]), ("eccas", ["ECCAS"]), ("Rcep", ["RCEP"]), ("Nato countries", ["NATO"]), ("my neighbour in Scotland", ["Scotland"]), ("Chnia", ["(other)"]),
])
def test_a_rejected_name_is_logged_only_as_a_list_writes_it(name, logged):
    assert rejected_names([_rejected(name)]) == logged


def test_the_listed_places_are_not_in_the_dataset():
    assert [p for p in PLACES if countries_in(p)] == []


def test_every_iso_name_is_logged_by_name():
    assert len(set(ISO_NAMES)) == 249
    assert [n for n in ISO_NAMES if rejected_names([_rejected(n)]) != [n]] == []


def test_every_group_is_found_by_its_own_name():
    plain = [g for g in GROUPS if " or " not in g and g not in ("Quad", "Income groups", "United Nations members")]
    assert [g for g in plain if g not in unrecognised_groups(g)] == []


@pytest.mark.parametrize("query", ["What does the IEA say about India?", "UN data on China", "Is this basic?", "Which country in East Africa emits most?", "Did emissions fall in Oas?"])
def test_an_ordinary_question_counts_no_group(query):
    assert unrecognised_groups(query) == []
