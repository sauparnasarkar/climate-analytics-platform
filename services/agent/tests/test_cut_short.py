"""The output limit and "last year" -- SPEC.md §15.19."""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.tools import StructuredTool

from agent import graph as g
from agent.data_years import LatestYear, last_year_note, year_prompt
from agent.llm import OLLAMA_MAX_OUTPUT_TOKENS, get_llm
from agent.state import AgentState, ToolCallRecord


class Ollama:
    """A stand-in for Ollama's /v1 endpoint. Each reply is (text, finish_reason); the thinking goes in `reasoning`, as Ollama sends it."""

    def __init__(self, *replies):
        self.replies, self.requests = list(replies), []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                outer.requests.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
                text, finish = outer.replies.pop(0)
                message = {"role": "assistant", "content": text, "reasoning": "Let me think. " * 50}
                body = json.dumps({"id": "1", "object": "chat.completion", "created": 1, "model": "m", "choices": [{"index": 0, "message": message, "finish_reason": finish}]}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()


@pytest.fixture
def ollama(monkeypatch):
    started = []

    def start(*replies):
        fake = Ollama(*replies)
        started.append(fake)
        monkeypatch.setenv("LOCAL_LLM_URL", f"http://127.0.0.1:{fake.server.server_port}/v1")
        return fake, get_llm(provider="ollama")

    yield start
    for fake in started:
        fake.server.shutdown()
        fake.server.server_close()


CHANGES = {"scope": "sovereign", "baseline_year": 2024, "latest_year": 2025, "countries_with_data": 220, "increased_count": 142, "decreased_count": 69, "top_increases": [],
           "top_decreases": [{"country": "Russia", "absolute_change": -21.8, "pct_change": -1.2}]}
RECORD = ToolCallRecord(tool_name="get_emissions_change_summary", args={"start_year": 2024}, result=CHANGES, progress_label="Counting")
STOP, CUT = "stop", "length"


def _state(*records, query="Which country fell most last year?"):
    return AgentState(current_query=query, messages=[HumanMessage(query)], tool_calls=list(records))


async def test_the_limit_is_sent(ollama):
    fake, llm = ollama(("Done.", STOP))
    await g.agent_node(_state(), llm=llm, mcp_tools=[])
    assert fake.requests[0]["max_completion_tokens"] == OLLAMA_MAX_OUTPUT_TOKENS == 4096


async def test_a_reply_cut_off_while_thinking_is_tried_once_more(ollama):
    fake, llm = ollama(("", CUT), ("Done.", STOP))
    got = await g.agent_node(_state(), llm=llm, mcp_tools=[])
    assert got["messages"][0].content == "Done." and len(fake.requests) == 2 and "scope_notes" not in got


async def test_cut_off_twice_with_nothing_looked_up_ends_with_a_plain_sentence(ollama):
    fake, llm = ollama(("", CUT), ("Russia fell the mo", CUT))
    state = _state()
    state = state.model_copy(update={"messages": [*state.messages, *(await g.agent_node(state, llm=llm, mcp_tools=[]))["messages"]]})
    assert g.route_after_agent(state) == "ui_selection" and len(fake.requests) == 2
    assert (await g.ui_selection_node(state, llm=llm))["response_text"] == g.CUT_SHORT_TEXT


async def test_cut_off_twice_after_a_lookup_still_answers_from_it_and_says_so(ollama):
    _, llm = ollama(("", CUT), ("", CUT), (json.dumps({"response_text": "Russia fell most."}), STOP))
    state = _state(RECORD)
    got = await g.agent_node(state, llm=llm, mcp_tools=[])
    state = state.model_copy(update=got)
    state = state.model_copy(update=await g.ui_selection_node(state, llm=llm))
    assert g.CUT_SHORT_NOTE in state.scope_notes and len(state.widgets) == 1
    assert (await g.compose_response_node(state, llm=llm))["response_text"] == "Russia fell most."


@pytest.mark.parametrize("text", ["", '{"response_text": "Russia fell'])
async def test_a_summary_cut_off_leaves_the_figures_and_a_plain_sentence(ollama, text):
    _, llm = ollama((text, CUT))
    state = _state(RECORD)
    state = state.model_copy(update=await g.ui_selection_node(state, llm=llm))
    assert (await g.compose_response_node(state, llm=llm))["response_text"] == g.SUMMARY_CUT_SHORT_TEXT


@pytest.mark.parametrize("text, shown", [("", g.CUT_SHORT_TEXT), ("CO2 traps heat. It has ris", "CO2 traps heat."), ("It has ris", g.CUT_SHORT_TEXT)])
async def test_a_general_answer_cut_off_keeps_only_whole_sentences(ollama, text, shown):
    _, llm = ollama((text, CUT))
    assert (await g.general_climate_node(_state(query="Why is it warming?"), llm=llm))["response_text"] == shown


async def test_an_opinion_reply_cut_off_uses_the_fixed_one(ollama):
    _, llm = ollama(("", CUT))
    assert (await g.opinion_node(_state(query="Is a carbon tax fair?"), llm=llm, mcp_tools=[]))["response_text"] == g.OPINION_FALLBACK_TEXT


def _tool(reply):
    calls = []

    async def run(scope: str = "sovereign", top_n: int = 10, start_year: int = 1990):
        calls.append(scope)
        if isinstance(reply, Exception):
            raise reply
        return json.dumps(reply)

    return StructuredTool.from_function(coroutine=run, name="get_emissions_change_summary", description="x"), calls


async def test_the_prompt_states_the_latest_year_from_the_data_read_once(ollama):
    fake, llm = ollama(("Done.", STOP), ("Done.", STOP))
    tool, calls = _tool(CHANGES)
    years = LatestYear([tool])
    for _ in range(2):
        await g.agent_node(_state(), llm=llm, mcp_tools=[tool], latest_year=years)
    assert calls == ["featured"]
    system = fake.requests[1]["messages"][0]["content"]
    assert system.endswith(year_prompt(2025)) and "data is 2025, and the year before it is 2024" in system and "start_year=2024" in system


async def test_a_year_that_cannot_be_read_is_left_out():
    tool, _ = _tool(RuntimeError("down"))
    assert await LatestYear([tool]).get() is None and await LatestYear([]).get() is None


@pytest.mark.parametrize("query, records, note", [
    ("Which country fell most last year?", [RECORD], "“Last year” is taken as 2025, the latest year in the data, compared with 2024."),
    ("Top emitters last year?", [ToolCallRecord(tool_name="get_top_emitters", args={}, result={"year": 2025}, progress_label="x")], "“Last year” is taken as 2025, the latest year in the data."),
    ("Which fell most since 1990?", [RECORD], None),
    ("Which country fell most last year?", [ToolCallRecord(tool_name="list_countries", args={}, result={"sovereign": ["China"]}, progress_label="x")], None),
    ("Top emitters last year?", [ToolCallRecord(tool_name="get_top_emitters", args={}, result={"year": 2024}, progress_label="x")], None),
    ("Which country fell most last year?", [RECORD.model_copy(update={"result": CHANGES | {"baseline_year": 1990}})], None),
    ("What was the last year of growth?", [RECORD], None),
    ("Which country fell most last year?", [ToolCallRecord(tool_name="get_top_emitters", args={}, result={"error": "x"}, progress_label="x")], None),
])
def test_the_reader_is_told_which_year_last_year_is(query, records, note):
    assert last_year_note(query, 2025, records) == note
    assert last_year_note(query, None, records) is None


async def test_an_unfinished_message_is_not_kept(ollama):
    _, llm = ollama(("half a th", CUT), ("half a th", CUT))
    got = await g.agent_node(_state(), llm=llm, mcp_tools=[])
    assert got["messages"] == [AIMessage(content=g.CUT_SHORT_TEXT, id=got["messages"][0].id)]


async def test_taiwan_goes_to_the_model_in_capitals_and_comes_back_spelled_properly(ollama):
    fake, llm = ollama((json.dumps({"response_text": "TAIWAN fell, Taiwain too, then Taiw an. Taiwan's share."}), STOP))
    record = RECORD.model_copy(update={"result": CHANGES | {"top_decreases": [{"country": "Taiwan", "absolute_change": -12.3, "pct_change": -4.7}]}})
    state = _state(record, query="Did Taiwan fall most?")
    state = state.model_copy(update=await g.ui_selection_node(state, llm=llm))
    got = (await g.compose_response_node(state, llm=llm))["response_text"]
    assert got == "Taiwan fell, Taiwan too, then Taiwan. Taiwan's share."
    sent = fake.requests[0]["messages"][-1]["content"]
    assert "TAIWAN" in sent and "Taiwan" not in sent and state.widgets[0].props["top_decreases"][0]["country"] == "Taiwan"


async def test_every_step_sends_taiwan_in_capitals_and_its_tool_call_is_put_back():
    from langchain_core.messages import SystemMessage, ToolMessage

    from .fakes import ScriptedChatModel

    asked = "How have Taiwan's emissions changed?"
    call = {"name": "get_historical_emissions", "args": {"countries": ["TAIWAN", "Taiw an"], "gas": "co2", "n": 1}, "id": "1"}
    llm = ScriptedChatModel([AIMessage(content="", tool_calls=[call])])
    signed = {"type": "thinking", "thinking": "Taiwan", "signature": "s"}
    history = [HumanMessage(content=asked), AIMessage(content=[signed, {"type": "text", "text": "Taiwan"}]), ToolMessage(content=[{"type": "text", "text": "Taiwan"}], tool_call_id="0")]
    state = AgentState(current_query=asked, messages=history)
    got = (await g.agent_node(state, llm=llm, mcp_tools=[]))["messages"][0]
    assert got.tool_calls[0]["args"] == {"countries": ["Taiwan", "Taiwan"], "gas": "co2", "n": 1}
    sent = [m for m in llm.last_messages if not isinstance(m, SystemMessage)]
    assert sent[0].content == "How have TAIWAN's emissions changed?" and sent[1].content == [signed, {"type": "text", "text": "TAIWAN"}]
    assert sent[2].content == [{"type": "text", "text": "TAIWAN"}] and state.messages[0].content == asked  # the thread itself is unchanged

    for node, reply, kw in (
        (g.general_climate_node, AIMessage(content="TAIWAN has a carbon fee."), {}),
        (g.opinion_node, g._OpinionOutput(response_text="TAIWAN has a carbon fee.", suggested_prompts=["TAIWAN since 1990"]), {"mcp_tools": []}),
    ):
        llm = ScriptedChatModel([reply])
        out = await node(state, llm=llm, **kw)
        assert out["response_text"] == "Taiwan has a carbon fee." and "TAIWAN" not in str(out.get("suggested_prompts"))
    llm = ScriptedChatModel([g._Classification(classification="data_query")])
    out = await g.guardrail_router_node(state, llm=llm)
    assert out["messages"][0].content == asked and "TAIWAN" in llm.structured_calls[0][1][-1].content
