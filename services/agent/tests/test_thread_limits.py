"""Bounded conversations: saved state pruned to the latest checkpoint, and a cap on turns per thread."""

from __future__ import annotations

import logging
import uuid
from collections import OrderedDict

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage
from langchain_core.tools import StructuredTool

from agent import server
from agent.graph import build_graph
from agent.limits import QueryLimiter

from .fakes import ScriptedChatModel


@pytest.fixture(autouse=True)
def _isolated_state(monkeypatch):
    monkeypatch.setattr(server, "_live_thread_ids", OrderedDict())
    monkeypatch.setattr(server, "_thread_turns", {})
    monkeypatch.setattr(server, "_thread_running", {})
    monkeypatch.setattr(server, "_query_limiter", QueryLimiter())
    monkeypatch.delenv("AGENT_MAX_TURNS_PER_THREAD", raising=False)
    yield
    server.app.dependency_overrides.clear()


def _tool() -> StructuredTool:
    async def _run() -> dict:
        return {"notes": "ETS(A,Ad,N) explanation..."}

    return StructuredTool.from_function(coroutine=_run, name="get_methodology_notes", description="fake")


def _tool_turn(call_id: str) -> list:
    call = {"name": "get_methodology_notes", "args": {}, "id": call_id, "type": "tool_call"}
    return [{"classification": "data_query"}, AIMessage(content="", tool_calls=[call]), AIMessage(content="done"), {"response_text": "With a tool."}]


def _plain_turn() -> list:
    return [{"classification": "data_query"}, AIMessage(content="Without one.")]


async def _graph(script):
    graph = await build_graph(llm=ScriptedChatModel(script), mcp_tools=[_tool()])
    server.app.dependency_overrides[server.get_graph] = lambda: graph
    return graph


def _ask(client, thread_id, question="how does the forecast work?"):
    response = client.post("/query", json={"query": question, "thread_id": thread_id})
    assert response.status_code == 200 and "event: result" in response.text, response.text
    return response


def _sizes(saver, thread_id):
    return (
        {ns: len(c) for ns, c in saver.storage[thread_id].items()},
        sum(1 for k in saver.blobs if k[0] == thread_id),
        sum(1 for k in saver.writes if k[0] == thread_id),
    )


async def test_a_later_turn_still_sees_earlier_messages_and_tool_cache_after_pruning():
    # Turns 2 and 3 use no tool, so turn 1's tool_cache blob is not rewritten: the case a
    # keep-what-was-written-last prune would lose without any error.
    graph = await _graph(_tool_turn("call-1") + _plain_turn() + _plain_turn())
    client, thread_id = TestClient(server.app), str(uuid.uuid4())
    config = {"configurable": {"thread_id": thread_id}}

    _ask(client, thread_id, "first question")
    cache = (await graph.aget_state(config)).values["tool_cache"]
    assert cache
    _ask(client, thread_id, "second question")
    _ask(client, thread_id, "third question")

    values = (await graph.aget_state(config)).values
    assert values["tool_cache"].keys() == cache.keys()
    asked = [m.content for m in values["messages"] if m.type == "human"]
    assert asked == ["first question", "second question", "third question"]


async def test_each_thread_keeps_one_checkpoint_however_many_turns_it_has():
    graph = await _graph([item for _ in range(5) for item in _plain_turn()])
    client, thread_id = TestClient(server.app), str(uuid.uuid4())
    _ask(client, thread_id)
    after_one = _sizes(graph.checkpointer, thread_id)
    for _ in range(4):
        _ask(client, thread_id)
    assert _sizes(graph.checkpointer, thread_id) == after_one
    assert set(after_one[0].values()) == {1}
    assert server._thread_running == {}


async def test_pruning_leaves_other_threads_alone():
    graph = await _graph(_plain_turn() + _plain_turn())
    client, first, second = TestClient(server.app), str(uuid.uuid4()), str(uuid.uuid4())
    _ask(client, first)
    before = _sizes(graph.checkpointer, first)
    _ask(client, second)
    assert _sizes(graph.checkpointer, first) == before


async def test_pruning_waits_while_another_query_runs_on_the_thread():
    graph = await _graph(_plain_turn())
    client, thread_id = TestClient(server.app), str(uuid.uuid4())
    server._thread_running[thread_id] = 1  # stands in for a second stream on the same thread
    _ask(client, thread_id)
    assert max(_sizes(graph.checkpointer, thread_id)[0].values()) > 1
    assert server._thread_running == {thread_id: 1}


async def test_a_pruning_failure_is_logged_and_the_answer_still_arrives(monkeypatch, caplog):
    def broken(saver, thread_id):
        raise RuntimeError("boom")

    monkeypatch.setattr(server, "prune_to_latest", broken)
    await _graph(_plain_turn())
    with caplog.at_level(logging.ERROR):
        response = _ask(TestClient(server.app), str(uuid.uuid4()))
    assert "event: error" not in response.text
    assert "could not prune" in caplog.text


async def test_a_full_thread_is_refused_with_409_and_costs_no_allowance(monkeypatch):
    monkeypatch.setenv("AGENT_MAX_TURNS_PER_THREAD", "2")
    await _graph(_plain_turn() + _plain_turn() + _plain_turn())
    client, thread_id = TestClient(server.app), str(uuid.uuid4())
    _ask(client, thread_id)
    _ask(client, thread_id)
    limiter = server._query_limiter
    before = (limiter._day_count, dict(limiter._day_count_per_client), limiter._in_flight)

    refused = client.post("/query", json={"query": "one more", "thread_id": thread_id})
    assert refused.status_code == 409 and refused.json()["detail"] == server.THREAD_FULL_MESSAGE
    assert (limiter._day_count, dict(limiter._day_count_per_client), limiter._in_flight) == before
    _ask(client, str(uuid.uuid4()))  # a new conversation is admitted


async def test_zero_turns_the_cap_off(monkeypatch):
    monkeypatch.setenv("AGENT_MAX_TURNS_PER_THREAD", "0")
    await _graph([item for _ in range(3) for item in _plain_turn()])
    client, thread_id = TestClient(server.app), str(uuid.uuid4())
    for _ in range(3):
        _ask(client, thread_id)


def test_the_default_cap_is_twenty():
    assert server.max_turns_per_thread() == 20


def test_evicting_a_thread_removes_its_turn_count():
    server._thread_turns["abc"] = 3
    server.app.state.checkpointer = None
    server._evict_thread("abc")
    assert "abc" not in server._thread_turns
