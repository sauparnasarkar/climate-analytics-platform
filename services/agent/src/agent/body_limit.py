"""Refuse a request body over a fixed size before the app reads it.

`QueryRequest.query` has a `max_length`, but FastAPI reads and parses the whole body before that
applies, and on the admin route before the Access check. The middleware reads the body itself, up to
the limit, and hands the app what it read: FastAPI reports any exception raised while it is reading
a body as a generic 400, so cutting the stream off underneath it would not produce a 413.
"""

from __future__ import annotations

from starlette.responses import JSONResponse

# The largest request body the service reads; a longer one is refused with 413. The same value as services/mcp-server's.
# A question is at most 4,096 characters and the admin choice is one short id, so this leaves a wide margin.
MAX_REQUEST_BODY_BYTES = 64 * 1024


class MaxBodySizeMiddleware:
    def __init__(self, app, max_bytes: int = MAX_REQUEST_BODY_BYTES):
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        declared = dict(scope["headers"]).get(b"content-length", b"")
        if declared.isdigit() and int(declared) > self.max_bytes:
            await self._refuse(scope, receive, send)
            return

        # Count what actually arrives too: a chunked request declares no length.
        body = bytearray()
        interrupted = None  # a disconnect seen before the body was complete
        more = True
        while more:
            message = await receive()
            if message["type"] != "http.request":
                interrupted = message
                break
            chunk = message.get("body", b"")
            if len(body) + len(chunk) > self.max_bytes:  # checked first: ASGI puts no bound on one chunk's size
                await self._refuse(scope, receive, send)
                return
            body += chunk
            more = message.get("more_body", False)

        replay = [{"type": "http.request", "body": bytes(body), "more_body": interrupted is not None}]
        if interrupted is not None:
            replay.append(interrupted)

        async def replayed_receive():
            return replay.pop(0) if replay else await receive()

        await self.app(scope, replayed_receive, send)

    @staticmethod
    async def _refuse(scope, receive, send):
        await JSONResponse({"detail": "Request body too large."}, status_code=413)(scope, receive, send)
