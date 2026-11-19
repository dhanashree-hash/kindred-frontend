"""ASGI middleware that logs every HTTP request: entry, exit and failure.

It is the outermost middleware, so it also sees requests rejected by the CSRF
guard (403), body-size limit (413) and multipart guard (415).
"""
from __future__ import annotations

import time
import uuid

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from .logging_config import get_logger, request_id_var

log = get_logger(__name__)

# Polled constantly or static assets: logged at DEBUG so they don't drown the rest.
_QUIET_PREFIXES = ("/health", "/static/", "/avatar/")


def _request_id(scope: Scope) -> str:
    ctx = scope.get("aws.context")  # set by Mangum on Lambda
    return getattr(ctx, "aws_request_id", None) or uuid.uuid4().hex


class RequestLogMiddleware:
    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        rid = _request_id(scope)
        token = request_id_var.set(rid)
        method, path = scope["method"], scope["path"]
        quiet = path.startswith(_QUIET_PREFIXES)
        entry_level = log.debug if quiet else log.info
        client = (scope.get("client") or ("-", 0))[0]
        entry_level("request started", extra={
            "event": "request_start", "method": method, "path": path,
            "query_params": sorted(
                p.split("=", 1)[0] for p in scope.get("query_string", b"").decode("latin-1").split("&") if p
            ),
            "client_ip": client, "htmx": b"hx-request" in dict(scope["headers"]),
        })

        start = time.perf_counter()
        status = 0

        async def send_wrapper(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                message.setdefault("headers", []).append((b"x-request-id", rid.encode()))
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        except Exception:
            log.exception("request failed with unhandled exception", extra={
                "event": "request_error", "method": method, "path": path,
                "duration_ms": round((time.perf_counter() - start) * 1000, 1),
            })
            raise
        finally:
            duration_ms = round((time.perf_counter() - start) * 1000, 1)
            if status >= 500 or status == 0:
                exit_level = log.error
            elif status >= 400:
                exit_level = log.warning
            else:
                exit_level = log.debug if quiet else log.info
            exit_level("request finished", extra={
                "event": "request_end", "method": method, "path": path,
                "status": status, "duration_ms": duration_ms,
            })
            request_id_var.reset(token)
