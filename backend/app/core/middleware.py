"""Pure ASGI middleware for request correlation and access logging."""

from __future__ import annotations

import logging
import time
from uuid import uuid4

from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.logging import request_id_ctx

access_logger = logging.getLogger("app.access")


class RequestContextMiddleware:
    """Attach a request id to logs and the response, then log one access line.

    Implemented as raw ASGI (not ``BaseHTTPMiddleware``) to avoid the known
    streaming and context-propagation issues of the latter.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        incoming = Headers(scope=scope).get("x-request-id")
        request_id = incoming.strip() if incoming and incoming.strip() else uuid4().hex
        # ServerErrorMiddleware renders unhandled errors outside this
        # middleware, after the contextvar is reset. Keep the id on the scope
        # so error handlers can still correlate the response.
        scope.setdefault("state", {})["request_id"] = request_id
        token = request_id_ctx.set(request_id)
        started = time.perf_counter()
        status_code = 500

        async def send_with_request_id(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
                MutableHeaders(scope=message)["X-Request-ID"] = request_id
            await send(message)

        try:
            await self.app(scope, receive, send_with_request_id)
        finally:
            duration_ms = round((time.perf_counter() - started) * 1000, 2)
            access_logger.info(
                "%s %s -> %s in %sms",
                scope.get("method", "-"),
                scope.get("path", "-"),
                status_code,
                duration_ms,
                extra={"duration_ms": duration_ms, "status_code": status_code},
            )
            request_id_ctx.reset(token)
