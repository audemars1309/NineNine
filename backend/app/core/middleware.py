"""Custom ASGI middleware.

`ExceptionEnvelopeMiddleware` is a pure-ASGI safety net that converts any
unhandled exception into the project's standard 500 error envelope.

CORS on errors: when an exception propagates up, the CORSMiddleware send-wrapper
never observes a response and so never attaches CORS headers — the browser then
sees a genuine server error as an opaque network/CORS failure. To stay robust
regardless of middleware ordering, this middleware attaches the appropriate
Access-Control-Allow-Origin headers to its own 500 response by reflecting the
request's Origin when it is in the configured allow-list.
"""

from __future__ import annotations

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.logging import get_logger
from app.schemas.common import ErrorResponse

logger = get_logger("ninenine.app")


class ExceptionEnvelopeMiddleware:
    def __init__(self, app: ASGIApp, allow_origins: list[str] | None = None) -> None:
        self.app = app
        self._allow_origins = set(allow_origins or [])

    def _cors_headers(self, scope: Scope) -> list[tuple[bytes, bytes]]:
        """Return CORS headers to attach if the request Origin is allowed."""
        origin: str | None = None
        for name, value in scope.get("headers", []):
            if name == b"origin":
                origin = value.decode("latin-1")
                break
        if origin is None or (
            "*" not in self._allow_origins and origin not in self._allow_origins
        ):
            return []
        allow_value = "*" if "*" in self._allow_origins else origin
        return [
            (b"access-control-allow-origin", allow_value.encode("latin-1")),
            (b"access-control-allow-credentials", b"true"),
            (b"vary", b"Origin"),
        ]

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        response_started = False

        async def send_wrapper(message: Message) -> None:
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        except Exception as exc:  # noqa: BLE001 - top-level safety net
            logger.exception("Unhandled exception: %s", exc)
            if response_started:
                # Headers already sent; cannot emit a clean envelope. Re-raise so
                # the server logs it and closes the connection.
                raise
            body = ErrorResponse(
                message="An internal error occurred.",
                error="internal_error",
                details=None,
            )
            payload = body.model_dump_json().encode("utf-8")
            headers = [
                (b"content-type", b"application/json"),
                (b"content-length", str(len(payload)).encode("ascii")),
                *self._cors_headers(scope),
            ]
            await send(
                {"type": "http.response.start", "status": 500, "headers": headers}
            )
            await send({"type": "http.response.body", "body": payload})
