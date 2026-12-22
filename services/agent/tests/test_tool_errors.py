"""Error reasons and failure notes (SPEC.md §15.17). The error strings are the ones services/mcp-server returns."""

import json
from pathlib import Path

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


KOREA = f"{PREFIX}: 'Korea' could mean more than one country in this dataset. Ask for the one intended by its full name: North Korea, South Korea."
KOREA_REASON = "'Korea' could mean more than one country in this dataset: North Korea, South Korea."
CONGO = KOREA.replace("'Korea'", "'Congo'").replace("North Korea, South Korea", "Republic of the Congo, Democratic Republic of Congo")


def _asked(*names, tool=HIST, **args):
    return ToolCallRecord(tool_name=tool, args={"countries": list(names), **args}, result={"series": [{"name": n} for n in names]}, progress_label="Fetching emissions")


def _rec_for(asked, returned):
    return ToolCallRecord(tool_name=HIST, args={"countries": asked}, result={"series": [{"name": n} for n in returned]}, progress_label="Fetching emissions")


def _failed_for(text, *names, **args):
    return ToolCallRecord(tool_name=HIST, args={"countries": list(names), **args}, result={"error": text}, progress_label="Fetching emissions")


OK = _rec({"gas": "co2", "series": []})
LISTED = _rec({"featured": []}, "list_countries")


@pytest.mark.parametrize(
    "calls, reasons, n_unexplained",
    [
        ([_failed(KOSOVO), LISTED], [KOSOVO_REASON], 0),
        ([_failed(KOSOVO), _failed(KOSOVO)], [KOSOVO_REASON], 0),
        ([_failed(KOSOVO), OK], [KOSOVO_REASON], 0),  # "compare Kosovo and Serbia", retried with Serbia alone
        ([_failed(CHNIA), _asked("China")], [], 0),  # the typo was put right
        ([_failed(CHNIA), _asked("India")], ["'Chnia' is not among the countries in this dataset. Closest name in the dataset: China."], 0),  # "compare Chnia and India"
        ([_failed(CHNIA), OK], ["'Chnia' is not among the countries in this dataset. Closest name in the dataset: China."], 0),  # a ranking names no country
        ([_failed(KOREA), _asked("Serbia")], [KOREA_REASON], 0),
        ([_failed(KOREA), _asked("South Korea")], [], 0),
        ([_failed(KOREA), _asked("South Korea", tool="get_country_profile")], [], 1),  # the name is settled, the series is not back
        ([_failed_for(KOREA, "Korea", "Japan", gas="methane"), _asked("South Korea", "Japan")], [], 1),  # CO₂, not methane
        ([_failed_for(KOREA, "Korea", "Japan", gas="methane"), _asked("South Korea", "Japan", gas="methane")], [], 0),
        ([_failed_for(KOREA, "Korea", "Japan"), _rec_for(["South Korea", "Japan"], ["South Korea"])], [], 1),  # asked for again, but not returned
        ([_failed_for(KOREA, "Korea", "Japan"), _rec_for(["South Korea", "Japan"], [])], [], 1),
        ([_failed_for(KOREA, "Korea", gas="co2", scope="expanded"), _asked("South Korea", scope="sovereign")], [], 0),
        ([_failed(CONGO), _asked("Congo-Brazzaville")], [], 0),
        ([_failed_for(KOREA, "Korea", "Japan"), _asked("South Korea", tool="get_country_profile")], [], 1),  # Japan is still missing
        ([_failed_for(KOREA, "Korea", "Japan"), _asked("South Korea", "Japan")], [], 0),
        ([_failed_for(KOREA, "Korea", "D.P.R.K."), _asked("South Korea", "North Korea")], [], 0),
        ([_failed_for(KOREA, "Korea", "The Democratic People’s Republic of Korea", "U.S."), _asked("South Korea", "North Korea", "United States")], [], 0),
        ([_failed_for(KOREA, "Korea", "Japan"), _asked("South Korea"), _asked("Japan")], [], 0),
        ([_failed_for(KOREA, "Korea", "UK"), _asked("South Korea", "United Kingdom")], [], 0),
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


@pytest.mark.parametrize(
    "message",
    [
        "`limit` applies to a ranking only; omit it when passing `countries` (a series).",
        "Unknown scope 'bogus' -- use 'featured', 'expanded' or 'sovereign'.",
        "'Canada' exists but is outside 'featured' scope — retry with a broader scope.",
        "`countries` is an empty list. Omit the argument to use a scope's default pool, or name at least one country.",
        "The data service rejected this request (422): gas: Input should be 'co2'",
        "Climate data is currently unavailable: no detail given",
        "a message added to the server later",
    ],
)
async def test_a_message_written_for_the_model_is_not_passed_on(message):
    calls = [_failed(f"{PREFIX}: {message}")]
    reasons, unexplained = triage_failures(calls)
    assert reasons == [] and unexplained == calls
    out = await ui_selection_node(AgentState(current_query="q", tool_calls=calls), llm=None)
    assert any("partial data" in n for n in out["scope_notes"]) and not any(message in n for n in out["scope_notes"])


@pytest.mark.parametrize(
    "message, shown",
    [
        (
            "'Korea' could mean more than one country in this dataset. Ask for the one intended by its full name: North Korea, South Korea.",
            "'Korea' could mean more than one country in this dataset: North Korea, South Korea.",
        ),
        ("No data for year 1899. Available years: 1990-2025.", "No data for year 1899. Available years: 1990-2025."),
        ("No country shares are published for 1849, the year before since_year; see the coverage in the response notes.", "No country shares are published for 1849."),
    ],
)
def test_what_the_data_covers_is_passed_on_in_plain_words(message, shown):
    assert triage_failures([_failed(f"{PREFIX}: {message}")]) == ([shown], [])


def test_the_allowed_wordings_are_the_servers_own():
    src = "\n".join(p.read_text() for p in (Path(__file__).resolve().parents[2] / "mcp-server" / "src").rglob("*.py"))
    for fragment in (
        "is not among the countries in this dataset. Call list_countries to see which countries are covered.",
        " Closest name in the dataset: ",
        " could mean more than one country in this dataset. Ask for the one intended by its full name: ",
        "No data for year {year}. Available years: ",
        "No country shares are published for {since_year - 1}, the year before since_year; see the coverage in the response notes.",
    ):
        assert fragment in src, fragment
