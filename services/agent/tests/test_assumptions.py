"""A name that could mean several countries is never answered for one of them silently (SPEC.md §15.18)."""

import pytest
from langchain_core.messages import AIMessage, HumanMessage

from agent.assumptions import assumption_notes
from agent.graph import ui_selection_node
from agent.state import AgentState

from .test_tool_errors import CONGO, KOREA, OK, _asked, _failed

SOUTH = "“Korea” could mean North Korea or South Korea. This answer assumes South Korea."
CONGO_ROC = "“Congo” could mean the Republic of the Congo or the Democratic Republic of Congo. This answer assumes the Republic of the Congo."


@pytest.mark.parametrize(
    "query, calls, expected",
    [
        ("How have Korea's emissions changed?", [_asked("South Korea")], [SOUTH]),
        ("korean emissions", [_asked("South Korea")], [SOUTH]),
        ("How have Korea's emissions changed?", [_failed(KOREA), _asked("South Korea")], [SOUTH]),
        ("How have South Korea's emissions changed?", [_asked("South Korea")], []),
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
    for text, notes in (("South Korea emitted 580.6 Mt.", [SOUTH]), ("Do you mean North Korea or South Korea?", [])):
        reused = AgentState(current_query="Korea's emissions?", messages=[HumanMessage("Korea's emissions?"), AIMessage(text)])
        assert (await ui_selection_node(reused, llm=None))["scope_notes"] == notes
