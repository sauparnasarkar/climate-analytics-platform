"""A name that could mean several countries is never answered for one of them silently (SPEC.md §15.18)."""

import ast
from pathlib import Path

import pytest
from langchain_core.messages import AIMessage, HumanMessage

from agent.assumptions import assumption_notes, region_note
from agent.graph import ui_selection_node
from agent.state import AgentState

from .test_tool_errors import CONGO, KOREA, OK, _asked, _failed

DRC_ONLY = "This answer covers the Democratic Republic of Congo only, not the Republic of the Congo."
SOUTH = "“Korea” could mean North Korea or South Korea. This answer assumes South Korea."
CONGO_ROC = "“Congo” could mean the Republic of the Congo or the Democratic Republic of Congo. This answer assumes the Republic of the Congo."


@pytest.mark.parametrize(
    "query, calls, expected",
    [
        ("How have Korea's emissions changed?", [_asked("South Korea")], [SOUTH]),
        ("korean emissions", [_asked("South Korea")], [SOUTH]),
        ("How have Korea's emissions changed?", [_failed(KOREA), _asked("South Korea")], [SOUTH]),
        ("How have South Korea's emissions changed?", [_asked("South Korea")], []),
        ("How have South Korea's emissions changed?", [_failed(KOREA), _asked("South Korea")], []),
        ("North Korea's emissions", [_asked("North Korea")], []),
        ("Compare North and South Korea", [_asked("North Korea", "South Korea")], []),
        ("Compare North and South Korea", [_asked("South Korea")], ["This answer covers South Korea only, not North Korea."]),
        ("Compare South Korea and North Korea", [_asked("South Korea")], ["This answer covers South Korea only, not North Korea."]),
        ("Compare South Korea's emissions with North Korea's", [_asked("South Korea")], ["This answer covers South Korea only, not North Korea."]),
        ("South Korea vs the North", [_asked("South Korea")], ["This answer covers South Korea only, not North Korea."]),
        ("Emissions of both Koreas", [_asked("South Korea")], ["This answer covers South Korea only, not North Korea."]),
        ("Emissions of both Koreas", [_asked("South Korea", "North Korea")], []),
        ("Emissions of both Koreas", [_failed(KOREA)], []),
        ("Compare South Korea and DPRK", [_asked("South Korea")], ["This answer covers South Korea only, not North Korea."]),
        ("Compare the Republic of Korea and North Korea", [_asked("Republic of Korea")], ["This answer covers South Korea only, not North Korea."]),
        ("Compare South Korea and the Democratic People's Republic of Korea", [_asked("South Korea")], ["This answer covers South Korea only, not North Korea."]),
        ("Compare South Korea and DPRK", [_asked("South Korea", "DPRK")], []),
        ("Compare Korea and the DPRK", [_asked("DPRK")], ["This answer covers North Korea only, not South Korea."]),
        ("The Democratic People's Republic of Korea's emissions", [_asked("North Korea")], []),
        ("The Republic of Korea's emissions", [_asked("South Korea")], []),
        ("Compare Korea with North Korea", [_asked("North Korea")], ["This answer covers North Korea only, not South Korea."]),
        ("South Korea's emissions, and is Korea's per-person figure high?", [_asked("South Korea")], []),
        ("Korea's emissions", [_asked("North Korea")], [SOUTH.replace("assumes South", "assumes North")]),
        ("Compare the two Congos", [_asked("Democratic Republic of Congo")], [DRC_ONLY]),
        ("Compare Congo and DR Congo", [_asked("DRC")], [DRC_ONLY]),
        ("Compare the Republic of the Congo and the Democratic Republic of the Congo", [_asked("DRC")], [DRC_ONLY]),
        ("Compare the Republic of the Congo and the Democratic Republic of the Congo", [_asked("Republic of the Congo", "DRC")], []),
        ("South Korean emissions", [_asked("South Korea")], []),
        ("North-Korean emissions", [_asked("North Korea")], []),
        ("What are Korean emissions per person?", [_asked("North Korea")], [SOUTH.replace("assumes South", "assumes North")]),
        ("Compare Korea and Japan", [_asked("Japan", "South Korea")], [SOUTH]),
        ("Compare Korea with North Korea", [_asked("South Korea", "North Korea")], []),
        ("What about the Republic of Korea?", [_asked("South Korea")], []),
        ("Korea's emissions", [_failed(KOREA)], []),  # nothing was assumed: the answer asks
        ("Korea among the top emitters", [OK], []),  # a ranking picks no country
        ("Congo emissions", [_asked("Republic of the Congo")], [CONGO_ROC]),
        ("Congo emissions", [_asked("DRC")], [CONGO_ROC.replace("assumes the Republic of the", "assumes the Democratic Republic of")]),
        ("DR Congo emissions", [_asked("Democratic Republic of Congo")], []),
        ("Emissions of the Democratic Republic of the Congo", [_asked("Democratic Republic of Congo")], []),
        ("Congo-Brazzaville emissions", [_asked("Congo")], []),
        ("Germany's emissions", [_asked("Germany")], []),
    ],
)
def test_the_assumption_is_stated(query, calls, expected):
    assert assumption_notes(calls, query, [query]) == expected


def test_any_name_the_server_calls_ambiguous():
    error = _failed(CONGO.replace("'Congo'", "'Guinee'").replace("Republic of the Congo, Democratic Republic of Congo", "Guinea, Guinea-Bissau"))
    assert assumption_notes([error, _asked("Guinea")], "Guinee", ["Guinee"]) == ["“Guinee” could mean Guinea or Guinea-Bissau. This answer assumes Guinea."]
    assert assumption_notes([error, _asked("Guinea", "Guinea-Bissau")], "Guinee", ["Guinee"]) == []


def test_a_full_name_earlier_in_the_conversation_settles_it():
    assert assumption_notes([_asked("South Korea")], "And Korea per person?", ["South Korea's emissions?", "And Korea per person?"]) == []


async def test_it_reaches_the_reader_with_and_without_a_tool_call():
    called = AgentState(current_query="Korea's emissions?", messages=[HumanMessage("Korea's emissions?")], tool_calls=[_asked("South Korea")])
    assert (await ui_selection_node(called, llm=None))["scope_notes"][0] == SOUTH
    both = AgentState(current_query="Compare both Koreas", messages=[HumanMessage("Compare both Koreas"), AIMessage("South Korea emitted 580.6 Mt.")])
    assert (await ui_selection_node(both, llm=None))["scope_notes"] == ["This answer covers South Korea only, not North Korea."]
    for text, notes in (("South Korea emitted 580.6 Mt.", [SOUTH]), ("Do you mean North Korea or South Korea?", [])):
        reused = AgentState(current_query="Korea's emissions?", messages=[HumanMessage("Korea's emissions?"), AIMessage(text)])
        assert (await ui_selection_node(reused, llm=None))["scope_notes"] == notes


@pytest.mark.parametrize(
    "query, named",
    [
        ("How have Africa's emissions changed since 1990?", "Africa"),
        ("Which African countries emit most?", "Africa"),
        ("Compare South Africa and North  Africa", "North Africa"),
        ("Compare Europe and Asia", "Europe or Asia"),
        ("What are the EU's emissions?", "the European Union"),
        ("Eastern European emissions", "Eastern Europe"),
        ("emissions in the middle east", "the Middle East"),
        ("G20 emissions", "the G20"),
        ("How have South Africa's emissions changed?", None),
        ("South African emissions", None),
        ("Central African Republic", None),
        ("What are the world's emissions?", None),
        ("How have American emissions changed?", None),
        ("Germany's emissions", None),
    ],
)
def test_a_region_gets_the_fixed_sentence(query, named):
    assert region_note(query) == (named and f"The dataset has no regional total for {named}: it has figures for individual countries only.")


def test_every_region_the_server_refuses_is_recognised():
    src = (Path(__file__).resolve().parents[2] / "mcp-server/src/mcp_server/resolution.py").read_text()
    regions = next(ast.literal_eval(n.value) for n in ast.parse(src).body if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", None) == "REGIONS")
    assert len(regions) > 15
    assert [r for r in sorted(regions) if region_note(r) is None] == ["the world", "world"]


async def test_the_region_sentence_reaches_the_reader_whatever_was_called():
    for calls in ([_asked("Nigeria", "Egypt")], [_failed(KOREA)], []):
        state = AgentState(current_query="Africa's emissions?", messages=[HumanMessage("Africa's emissions?"), AIMessage("text")], tool_calls=calls)
        assert region_note("Africa") in (await ui_selection_node(state, llm=None))["scope_notes"]
