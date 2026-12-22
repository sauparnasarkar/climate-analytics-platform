"""No prompt goes to a model above the ceiling (SPEC.md §15.4)."""

import json

import pytest
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_core.tools import tool

from agent import server
from agent.graph import build_graph, compose_response_node, general_climate_node, guardrail_router_node, opinion_node, ui_selection_node
from agent.prompt_limit import BIG_RESULT, DEFAULT_MAX_PROMPT_TOKENS, OLD_RESULT, PromptTooLargeError, estimate_tokens, fit_messages, fit_payload, max_prompt_tokens, message_tokens
from agent.state import AgentState, ToolCallRecord

from .fakes import ScriptedChatModel
from .test_graph import THREAD_CONFIG, _tool_call


def _turn(n, *sizes):
    calls = [_tool_call("t", {}, f"{n}-{i}") for i in range(len(sizes))]
    return [HumanMessage(f"question {n}"), AIMessage("", tool_calls=calls), *(ToolMessage("7" * s, tool_call_id=c["id"]) for s, c in zip(sizes, calls)), AIMessage(f"answer {n}")]


def _total(messages):
    return sum(message_tokens(m) for m in messages)


def _paired(messages):
    asked = [c["id"] for m in messages if isinstance(m, AIMessage) for c in m.tool_calls]
    return asked == [m.tool_call_id for m in messages if isinstance(m, ToolMessage)]


@pytest.fixture(autouse=True)
def _limit(monkeypatch):
    monkeypatch.setenv("AGENT_MAX_PROMPT_TOKENS", "1000")


def test_the_estimate_counts_digits_marks_and_line_breaks():
    assert estimate_tokens("12303.093") >= 9
    table = json.dumps({"values": [12303.093] * 100}, indent=2)
    assert estimate_tokens(table) > len(table) / 2.5 and estimate_tokens(json.dumps(json.loads(table))) < estimate_tokens(table)
    assert 20 <= estimate_tokens("The data shows that emissions rose in most of the countries that were looked up here.") <= 30


def test_under_the_limit_nothing_changes():
    messages = _turn(1, 100)
    assert fit_messages(messages) is messages


def test_old_results_go_first_and_the_input_is_kept():
    messages = [*_turn(1, 500), *_turn(2, 300), *_turn(3, 300)[:-1]]
    out = fit_messages(messages)
    results = [m.content for m in out if isinstance(m, ToolMessage)]
    assert results == [OLD_RESULT, "7" * 300, "7" * 300] and _total(out) <= 1000 and _paired(out)
    assert messages[2].content == "7" * 500


def test_then_old_turns_then_this_turns_largest_result():
    many = [m for n in range(40) for m in _turn(n, 10)]
    out = fit_messages([*many, *_turn(99, 700, 200)[:-1]])
    assert out[0].type == "human" and out[-1].content == "7" * 200 and _total(out) <= 1000 and _paired(out)
    assert next(m for m in out if m.type == "human" and m.content == "question 99")
    out = fit_messages(_turn(1, 5000, 200)[:-1])
    assert [m.content for m in out if isinstance(m, ToolMessage)] == [BIG_RESULT, "7" * 200]


def test_the_rest_of_the_prompt_counts():
    messages = _turn(1, 300)[:-1]
    assert fit_messages(messages) is messages
    assert fit_messages(messages, reserved=700)[-1].content == BIG_RESULT


def test_what_cannot_be_cut_is_not_sent():
    with pytest.raises(PromptTooLargeError):
        fit_messages([HumanMessage("7" * 2000)])
    with pytest.raises(PromptTooLargeError):
        fit_payload({"query": "7" * 2000, "widgets": []})


async def test_every_model_backed_node_applies_the_ceiling(monkeypatch):
    monkeypatch.setenv("AGENT_MAX_PROMPT_TOKENS", "100")
    llm = ScriptedChatModel([])
    state = AgentState(current_query="q", messages=[HumanMessage(content="q")])
    profile = AgentState(
        current_query="q",
        tool_calls=[
            ToolCallRecord(
                tool_name="get_country_profile",
                args={"country": "China"},
                result={},
                progress_label="Profile",
            )
        ],
    )

    calls = [
        guardrail_router_node(state, llm=llm),
        opinion_node(state, llm=llm, mcp_tools=[]),
        general_climate_node(state, llm=llm),
        ui_selection_node(profile, llm=llm),
        compose_response_node(state, llm=llm),
    ]
    for call in calls:
        with pytest.raises(PromptTooLargeError):
            await call


def test_the_largest_summary_leaves_the_answer_payload():
    payload = {"query": "q", "widgets": [{"title": "A", "summary": {"v": "7" * 200}}, {"title": "B", "summary": {"v": "7" * 2000}}]}
    out = json.loads(fit_payload(payload))
    assert out["widgets"][0]["summary"] == {"v": "7" * 200} and "Too large" in out["widgets"][1]["summary"] and payload["widgets"][1]["summary"] == {"v": "7" * 2000}


@pytest.mark.parametrize("raw", ["", "0", "-5", "lots"])
def test_a_bad_setting_does_not_remove_the_ceiling(monkeypatch, raw):
    monkeypatch.setenv("AGENT_MAX_PROMPT_TOKENS", raw)
    assert max_prompt_tokens() == DEFAULT_MAX_PROMPT_TOKENS


async def test_no_model_call_in_a_turn_exceeds_it(monkeypatch):
    monkeypatch.setenv("AGENT_MAX_PROMPT_TOKENS", "8000")

    @tool("get_forecast_comparison")
    def forecasts(countries: list[str]) -> str:
        """Forecasts."""
        return json.dumps({"forecasts": [], "pad": [1234.567] * 5000}, indent=2)

    seen = []
    real = ScriptedChatModel.ainvoke

    async def recording(self, messages):
        seen.append(_total(messages))
        return await real(self, messages)

    monkeypatch.setattr(ScriptedChatModel, "ainvoke", recording)

    script = lambda n: [{"classification": "data_query"}, AIMessage("", tool_calls=[_tool_call("get_forecast_comparison", {"countries": ["China"]}, f"c{n}")]), AIMessage("done"), {"response_text": "ok"}]
    graph = await build_graph(llm=ScriptedChatModel([*script(1), *script(2)]), mcp_tools=[forecasts])
    for _ in range(2):
        result = await graph.ainvoke({"current_query": "Compare the forecasts"}, config=THREAD_CONFIG)
        assert result["response_text"] == "ok" and len(result["tool_calls"][0].result["pad"]) == 5000  # the widget's copy stays whole
    assert len(seen) == 8 and max(seen) <= 8000


async def test_the_visitor_is_told_what_to_do():
    class Graph:
        async def astream(self, *a, **k):
            raise PromptTooLargeError("about 99999 tokens")
            yield

        def __getattr__(self, name):
            raise AttributeError(name)

    events = [e async for e in server.stream_query(Graph(), "q", "t", "trace")]
    assert events[-1]["event"] == "error" and "fewer countries" in events[-1]["data"] and "99999" not in events[-1]["data"]


async def test_the_model_never_sees_layout_and_the_widget_sees_the_same_data(monkeypatch):
    monkeypatch.delenv("AGENT_MAX_PROMPT_TOKENS")
    data = {"gas": "co2", "gas_label": "CO₂", "series": [{"name": "China", "years": [2024, 2025], "values": [12401.106, 12417.493]}]}

    @tool("get_historical_emissions")
    def historical(countries: list[str]) -> str:
        """Emissions."""
        return json.dumps(data, indent=2)

    llm = ScriptedChatModel([{"classification": "data_query"}, AIMessage("", tool_calls=[_tool_call("get_historical_emissions", {"countries": ["China"]}, "c1")]), AIMessage("done"), {"response_text": "ok"}])
    graph = await build_graph(llm=llm, mcp_tools=[historical])
    result = await graph.ainvoke({"current_query": "China?"}, config=THREAD_CONFIG)
    seen = next(m.content for m in result["messages"] if isinstance(m, ToolMessage))
    assert seen == json.dumps(data, ensure_ascii=False, separators=(",", ":")) and result["tool_calls"][0].result == data
