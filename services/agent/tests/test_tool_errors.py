"""Error reasons and failure notes (SPEC.md §15.17). The error strings are the ones services/mcp-server returns."""

import json

import pytest
from langchain_core.messages import AIMessage
from langchain_core.tools import ToolException, tool

from agent.graph import build_graph, ui_selection_node
from agent.state import AgentState, ToolCallRecord
from agent.tool_errors import triage_failures

from .fakes import ScriptedChatModel
from .test_graph import THREAD_CONFIG, _tool_call

HIST = "get_historical_emissions"
PREFIX = f"Error executing tool {HIST}"
KOSOVO = f"{PREFIX}: 'Kosovo' is not among the countries in this dataset. Call list_countries to see which countries are covered."
KOSOVO_REASON = "'Kosovo' is not among the countries in this dataset."
CHNIA = KOSOVO.replace("Kosovo", "Chnia") + " Closest name in the dataset: China."
VALIDATION = f"{PREFIX}: 1 validation error for {HIST}Arguments\ncountries\n  Input should be a valid list"


def _rec(result, name=HIST):
    return ToolCallRecord(tool_name=name, args={}, result=result, progress_label="Fetching emissions")


def _failed(text, name=HIST):
    return _rec({"error": text}, name)


OK = _rec({"gas": "co2", "series": []})
LISTED = _rec({"featured": []}, "list_countries")


@pytest.mark.parametrize(
    "calls, reasons, n_unexplained",
    [
        ([_failed(KOSOVO), LISTED], [KOSOVO_REASON], 0),
        ([_failed(KOSOVO), _failed(KOSOVO)], [KOSOVO_REASON], 0),
        ([_failed(KOSOVO), OK], [KOSOVO_REASON], 0),  # "compare Kosovo and Serbia", retried with Serbia alone
        ([_failed(CHNIA), OK], [], 0),  # the typo was put right
        ([_failed(CHNIA)], ["'Chnia' is not among the countries in this dataset. Closest name in the dataset: China."], 0),
        ([_failed(PREFIX)], [], 1),
        ([_failed(PREFIX), OK], [], 1),  # a crash: the later call may have asked for something else
        ([_failed(VALIDATION)], [], 1),
        ([_failed(VALIDATION), OK], [], 0),
        ([_failed("Unknown tool: nope", "nope")], [], 1),
        ([OK], [], 0),
    ],
)
def test_triage(calls, reasons, n_unexplained):
    got, unexplained = triage_failures(calls)
    assert got == reasons and len(unexplained) == n_unexplained
    assert not any(name in reason for reason in got for name in (HIST, "list_countries"))


@pytest.mark.parametrize(
    "calls, expected",
    [([_failed(KOSOVO), LISTED], None), ([_failed(KOSOVO)], None), ([_failed(PREFIX)], "transient failure"), ([_failed(PREFIX), LISTED], "partial data"), ([_failed(PREFIX), _failed(KOSOVO)], "partial data"), ([_failed(VALIDATION)], "partial data")],
)
async def test_which_failure_note_applies(calls, expected):
    out = await ui_selection_node(AgentState(current_query="q", tool_calls=calls), llm=None)
    notes = [n for n in out["scope_notes"] if "transient failure" in n or "partial data" in n]
    assert len(notes) == (expected is not None)
    assert expected is None or expected in notes[0]


async def test_the_reason_reaches_the_answer_step_without_a_tool_name():
    @tool(HIST)
    def historical(countries: list[str]) -> str:
        """Emissions."""
        raise ToolException(KOSOVO)

    historical.handle_tool_error = True

    llm = ScriptedChatModel(
        [
            {"classification": "data_query"},
            AIMessage(content="", tool_calls=[_tool_call(HIST, {"countries": ["Kosovo"]}, "call-1")]),
            AIMessage(content="done"),
            {"response_text": "Kosovo is not in this dataset."},
        ]
    )
    graph = await build_graph(llm=llm, mcp_tools=[historical])
    result = await graph.ainvoke({"current_query": "What were Kosovo's emissions?"}, config=THREAD_CONFIG)
    payload = json.loads(llm.structured_calls[-1][1][-1].content)
    assert payload["tool_errors"] == [KOSOVO_REASON]
    assert not any("transient" in n or "partial data" in n for n in result["scope_notes"])
