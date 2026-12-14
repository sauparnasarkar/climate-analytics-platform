"""The 64 KB request body limit (body_limit.py)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from agent import server
from agent.body_limit import MAX_REQUEST_BODY_BYTES, MaxBodySizeMiddleware
from agent.limits import QueryLimiter

ORIGIN = "https://degreesofcarbon.syena.io"
OVERSIZE = b'{"query": "' + b"x" * MAX_REQUEST_BODY_BYTES + b'"}'


@pytest.fixture
def reached(monkeypatch):
    """Records any request that gets as far as a handler's dependencies."""
    calls = []
    monkeypatch.setattr(server, "_query_limiter", QueryLimiter())
    server.app.dependency_overrides[server.get_graph] = lambda: calls.append("graph")
    server.app.dependency_overrides[server.require_admin_access] = lambda: calls.append("admin")
    yield calls
    server.app.dependency_overrides.clear()


def _chunks(data: bytes):
    for i in range(0, len(data), 8192):
        yield data[i : i + 8192]


@pytest.mark.parametrize("path", ["/query", "/admin/llm"])
@pytest.mark.parametrize("chunked", [False, True])
def test_an_oversize_body_is_a_413_that_never_reaches_the_handler(reached, path, chunked):
    content = _chunks(OVERSIZE) if chunked else OVERSIZE
    response = TestClient(server.app).post(path, content=content, headers={"content-type": "application/json", "origin": ORIGIN})
    assert ("content-length" in response.request.headers) is not chunked
    assert response.status_code == 413 and response.json() == {"detail": "Request body too large."}
    assert response.headers["access-control-allow-origin"] == ORIGIN
    assert reached == []


@pytest.mark.parametrize("chunked", [False, True])
def test_a_body_within_the_limit_reaches_the_app_whole(reached, chunked):
    # An unknown choice id: a 422 naming it shows the app parsed the body the middleware read.
    data = b'{"id": "' + b"n" * 20000 + b'"}'
    content = _chunks(data) if chunked else data
    response = TestClient(server.app).post("/admin/llm", content=content, headers={"content-type": "application/json"})
    assert response.status_code == 422 and "n" * 20000 in response.json()["detail"]
    assert reached == ["admin"]


async def _run(messages, max_bytes=10):
    """Drives the middleware with raw ASGI messages; returns what the app received and what was sent."""
    received, sent, queue = [], [], list(messages)

    async def app(scope, receive, send):
        while True:
            message = await receive()
            received.append(message)
            if message["type"] == "http.disconnect":
                return

    async def receive():
        return queue.pop(0)

    async def send(message):
        sent.append(message)

    await MaxBodySizeMiddleware(app, max_bytes)({"type": "http", "headers": []}, receive, send)
    return received, sent


def _part(body, more):
    return {"type": "http.request", "body": body, "more_body": more}


async def test_parts_are_added_up_and_the_app_is_not_called_once_over():
    received, sent = await _run([_part(b"123456", True), _part(b"789012", True)])
    assert received == [] and sent[0]["status"] == 413


async def test_parts_within_the_limit_are_replayed_then_later_messages_pass_through():
    received, sent = await _run([_part(b"12345", True), _part(b"67890", False), {"type": "http.disconnect"}])
    assert received == [_part(b"1234567890", False), {"type": "http.disconnect"}]
    assert sent == []


async def test_a_disconnect_partway_is_passed_on_with_the_body_marked_incomplete():
    received, _ = await _run([_part(b"123", True), {"type": "http.disconnect"}])
    assert received == [_part(b"123", True), {"type": "http.disconnect"}]
