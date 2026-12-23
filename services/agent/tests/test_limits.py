"""The `/query` abuse limits -- concurrency, per-client hour, per-day budget (limits.py)."""

from __future__ import annotations

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from agent import limits, server
from agent.limits import QueryLimiter, client_key


@pytest.fixture(autouse=True)
def _limits_env(monkeypatch):
    for name in (
        "AGENT_MAX_CONCURRENT_QUERIES",
        "AGENT_QUERIES_PER_IP_PER_HOUR",
        "AGENT_DAILY_QUERY_BUDGET",
        "AGENT_MAX_CONCURRENT_PER_CLIENT",
        "AGENT_QUERIES_PER_CLIENT_PER_DAY",
    ):
        monkeypatch.delenv(name, raising=False)


def test_concurrency_cap_refuses_then_frees_when_a_slot_is_released(monkeypatch):
    monkeypatch.setenv("AGENT_MAX_CONCURRENT_QUERIES", "2")
    limiter = QueryLimiter()
    first = limiter.acquire("a")
    limiter.acquire("b")
    with pytest.raises(HTTPException) as exc:
        limiter.acquire("c")
    assert exc.value.status_code == 503 and exc.value.headers["Retry-After"] == "10"
    first.release()
    first.release()  # idempotent: a second release must not free a slot it no longer holds
    limiter.acquire("c")
    with pytest.raises(HTTPException):
        limiter.acquire("d")


def test_per_client_allowance_is_per_client_and_slides(monkeypatch):
    monkeypatch.setenv("AGENT_QUERIES_PER_IP_PER_HOUR", "2")
    limiter = QueryLimiter()
    for _ in range(2):
        limiter.acquire("a", now=0).release()
    with pytest.raises(HTTPException) as exc:
        limiter.acquire("a", now=10)
    assert exc.value.status_code == 429 and int(exc.value.headers["Retry-After"]) == 3590
    limiter.acquire("b", now=10).release()  # another client is unaffected
    limiter.acquire("a", now=3600).release()  # the window has slid past the first query


def test_a_refused_query_does_not_count_against_the_client_or_the_day(monkeypatch):
    monkeypatch.setenv("AGENT_MAX_CONCURRENT_QUERIES", "1")
    monkeypatch.setenv("AGENT_QUERIES_PER_IP_PER_HOUR", "2")
    limiter = QueryLimiter()
    slot = limiter.acquire("a", now=0)
    for _ in range(5):
        with pytest.raises(HTTPException):
            limiter.acquire("a", now=1)  # refused for concurrency
    slot.release()
    limiter.acquire("a", now=2).release()  # only two admitted so far, so this is the second and last
    with pytest.raises(HTTPException) as exc:
        limiter.acquire("a", now=3)
    assert exc.value.status_code == 429


def test_daily_budget_resets_on_a_new_utc_day(monkeypatch):
    monkeypatch.setenv("AGENT_DAILY_QUERY_BUDGET", "2")
    limiter = QueryLimiter()
    limiter.acquire("a", today="2026-10-13").release()
    limiter.acquire("b", today="2026-10-13").release()
    with pytest.raises(HTTPException) as exc:
        limiter.acquire("c", today="2026-10-13")
    assert exc.value.status_code == 503 and "tomorrow" in exc.value.detail
    limiter.acquire("c", today="2026-10-14").release()


def test_zero_disables_a_limit_and_a_bad_value_falls_back_to_the_default(monkeypatch):
    monkeypatch.setenv("AGENT_QUERIES_PER_IP_PER_HOUR", "0")
    monkeypatch.setenv("AGENT_DAILY_QUERY_BUDGET", "not-a-number")
    limiter = QueryLimiter()
    assert limiter.daily_budget() == limits.DEFAULT_DAILY_BUDGET
    for _ in range(200):
        limiter.acquire("a", now=0).release()


def test_stale_clients_are_pruned_past_the_table_bound(monkeypatch):
    monkeypatch.setattr(limits, "MAX_TRACKED_CLIENTS", 3)
    limiter = QueryLimiter()
    for i in range(3):
        limiter.acquire(f"old{i}", now=0).release()
    limiter.acquire("new", now=5000).release()
    assert set(limiter._per_client) == {"new"}


def test_client_key_prefers_the_cloudflare_header_then_the_socket_peer():
    class Req:
        def __init__(self, headers, host):
            self.headers, self.client = headers, type("C", (), {"host": host})() if host else None

    assert client_key(Req({"cf-connecting-ip": " 203.0.113.9 "}, "127.0.0.1")) == "203.0.113.9"
    assert client_key(Req({}, "127.0.0.1")) == "127.0.0.1"
    assert client_key(Req({}, None)) == "unknown"


def test_the_query_endpoint_refuses_over_budget_before_any_llm_work(monkeypatch):
    monkeypatch.setenv("AGENT_QUERIES_PER_IP_PER_HOUR", "1")
    monkeypatch.setattr(server, "_query_limiter", QueryLimiter())
    started = []

    async def fake_stream(graph, query, thread_id, trace_id, slot=None, follow_up=False):
        started.append(query)
        try:
            yield {"event": "result", "data": "{}"}
        finally:
            if slot is not None:
                slot.release()

    monkeypatch.setattr(server, "stream_query", fake_stream)
    server.app.dependency_overrides[server.get_graph] = lambda: None
    try:
        client = TestClient(server.app)
        headers = {"cf-connecting-ip": "198.51.100.7"}
        assert client.post("/query", json={"query": "hi"}, headers=headers).status_code == 200
        second = client.post("/query", json={"query": "again"}, headers=headers)
        assert second.status_code == 429
        assert "try again later" in second.json()["detail"]
        assert started == ["hi"]
        assert server._query_limiter._in_flight == 0  # the first query's slot was given back
    finally:
        server.app.dependency_overrides.clear()


def test_a_malformed_thread_id_is_refused_without_using_up_any_allowance(monkeypatch):
    # Regression: admission used to run before thread_id validation, so repeated 400s drained the client's
    # hourly allowance and the global daily budget and then denied valid queries.
    monkeypatch.setenv("AGENT_QUERIES_PER_IP_PER_HOUR", "2")
    monkeypatch.setenv("AGENT_DAILY_QUERY_BUDGET", "2")
    limiter = QueryLimiter()
    monkeypatch.setattr(server, "_query_limiter", limiter)
    server.app.dependency_overrides[server.get_graph] = lambda: None
    try:
        client = TestClient(server.app)
        for _ in range(10):
            assert client.post("/query", json={"query": "hi", "thread_id": "not-a-uuid"}).status_code == 400
        assert limiter._day_count == 0 and not limiter._per_client and limiter._in_flight == 0
    finally:
        server.app.dependency_overrides.clear()


def _counters(limiter):
    return (
        limiter._in_flight,
        dict(limiter._in_flight_per_client),
        limiter._day_count,
        dict(limiter._day_count_per_client),
        {client: list(window) for client, window in limiter._per_client.items() if window},
    )


def test_one_client_holds_at_most_two_running_queries():
    limiter = QueryLimiter()
    first = limiter.acquire("a")
    limiter.acquire("a")
    with pytest.raises(HTTPException) as exc:
        limiter.acquire("a")
    assert exc.value.status_code == 429 and exc.value.headers["Retry-After"] == "10"
    assert "already have questions" in exc.value.detail
    limiter.acquire("b")  # another client is unaffected
    first.release()
    limiter.acquire("a")


def test_releasing_twice_frees_one_slot_in_both_counts():
    limiter = QueryLimiter()
    first = limiter.acquire("a")
    second = limiter.acquire("a")
    first.release()
    first.release()
    assert limiter._in_flight == 1 and limiter._in_flight_per_client == {"a": 1}
    second.release()
    assert limiter._in_flight == 0 and limiter._in_flight_per_client == {}


def test_per_client_day_allowance_is_per_client_and_resets_at_the_utc_day(monkeypatch):
    monkeypatch.setenv("AGENT_QUERIES_PER_IP_PER_HOUR", "0")
    limiter = QueryLimiter()
    for _ in range(limits.DEFAULT_PER_CLIENT_PER_DAY):
        limiter.acquire("a", today="2026-12-14").release()
    with pytest.raises(HTTPException) as exc:
        limiter.acquire("a", today="2026-12-14")
    assert exc.value.status_code == 429 and "tomorrow" in exc.value.detail
    limiter.acquire("b", today="2026-12-14").release()
    limiter.acquire("a", today="2026-12-15").release()


@pytest.mark.parametrize("name", ["AGENT_MAX_CONCURRENT_PER_CLIENT", "AGENT_QUERIES_PER_CLIENT_PER_DAY"])
def test_zero_turns_a_per_client_limit_off(monkeypatch, name):
    monkeypatch.setenv("AGENT_MAX_CONCURRENT_QUERIES", "0")
    monkeypatch.setenv("AGENT_QUERIES_PER_IP_PER_HOUR", "0")
    monkeypatch.setenv("AGENT_MAX_CONCURRENT_PER_CLIENT", "1")
    monkeypatch.setenv("AGENT_QUERIES_PER_CLIENT_PER_DAY", "1")
    monkeypatch.setenv(name, "0")
    limiter = QueryLimiter()
    slot = limiter.acquire("a")
    if name == "AGENT_MAX_CONCURRENT_PER_CLIENT":
        slot.release()  # leaves only the day limit in force
        with pytest.raises(HTTPException) as exc:
            limiter.acquire("a")
        assert "today" in exc.value.detail
    else:
        with pytest.raises(HTTPException) as exc:
            limiter.acquire("a")
        assert "already have questions" in exc.value.detail
        assert limiter._day_count_per_client == {}


@pytest.mark.parametrize(
    "name",
    [
        "AGENT_DAILY_QUERY_BUDGET",
        "AGENT_MAX_CONCURRENT_QUERIES",
        "AGENT_MAX_CONCURRENT_PER_CLIENT",
        "AGENT_QUERIES_PER_IP_PER_HOUR",
        "AGENT_QUERIES_PER_CLIENT_PER_DAY",
    ],
)
def test_a_refusal_at_any_stage_leaves_every_counter_unchanged(monkeypatch, name):
    monkeypatch.setenv(name, "1")
    limiter = QueryLimiter()
    limiter.acquire("a", now=0, today="2026-12-14")  # still running
    before = _counters(limiter)
    with pytest.raises(HTTPException):
        limiter.acquire("a", now=1, today="2026-12-14")
    assert _counters(limiter) == before


@pytest.mark.parametrize(
    ("first", "second", "same"),
    [
        ("2001:db8:1:2::1", "2001:db8:1:2:ffff:ffff:ffff:ffff", True),
        ("2001:db8:1:2::1", "2001:0DB8:0001:0002:0000:0000:0000:0009", True),
        ("2001:db8:1:2::1", "2001:db8:1:3::1", False),
        ("203.0.113.9", "203.0.113.10", False),
        ("::ffff:203.0.113.9", "203.0.113.9", True),
        ("::ffff:203.0.113.9", "::ffff:203.0.113.10", False),
    ],
)
def test_ipv6_clients_are_grouped_by_their_64(first, second, same):
    def key(address):
        return client_key(type("R", (), {"headers": {"cf-connecting-ip": address}, "client": None})())

    assert (key(first) == key(second)) is same


def test_ipv4_and_unparsable_addresses_are_kept_as_they_are():
    def key(address):
        return client_key(type("R", (), {"headers": {"cf-connecting-ip": address}, "client": None})())

    assert key("203.0.113.9") == "203.0.113.9"
    assert key("not an address") == "not an address"
