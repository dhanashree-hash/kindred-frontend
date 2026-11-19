"""Request guards for the frontend service — same logic as the original monolith."""

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from .logging_config import get_logger

log = get_logger(__name__)

MAX_BODY_BYTES = 64 * 1024


class _TooLarge(Exception):
    pass


async def reject(send: Send, status: int, body: bytes, scope: Scope | None = None) -> None:
    log.warning("request rejected by guard", extra={
        "event": "guard_rejected", "status": status, "reason": body.decode(),
        "method": (scope or {}).get("method"), "path": (scope or {}).get("path"),
    })
    await send({
        "type": "http.response.start", "status": status,
        "headers": [
            (b"content-type", b"text/plain"),
            (b"content-length", str(len(body)).encode()),
            (b"connection", b"close"),
        ],
    })
    await send({"type": "http.response.body", "body": body})


class StateChangeGuardMiddleware:
    """Reject unsafe requests that lack a CSRF token or contain multipart bodies."""

    SAFE = {"GET", "HEAD", "OPTIONS"}

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["method"] not in self.SAFE:
            content_type = dict(scope["headers"]).get(b"content-type", b"").lower()
            if content_type.startswith(b"multipart/"):
                return await reject(send, 415, b"File uploads are not supported", scope)
            if not scope.get("session", {}).get("csrf"):
                return await reject(send, 403, b"Invalid or missing CSRF token", scope)
        await self.app(scope, receive, send)


class BodyLimitMiddleware:
    def __init__(self, app: ASGIApp, max_bytes: int = MAX_BODY_BYTES):
        self.app, self.max_bytes = app, max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        declared = dict(scope["headers"]).get(b"content-length", b"")
        if declared.isdigit() and int(declared) > self.max_bytes:
            return await reject(send, 413, b"Request body too large", scope)

        received, started = 0, False

        async def limited_receive() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > self.max_bytes:
                    raise _TooLarge
            return message

        async def tracking_send(message: Message) -> None:
            nonlocal started
            started = started or message["type"] == "http.response.start"
            await send(message)

        try:
            await self.app(scope, limited_receive, tracking_send)
        except _TooLarge:
            if not started:
                await reject(send, 413, b"Request body too large", scope)
