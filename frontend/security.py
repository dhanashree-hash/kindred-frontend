"""CSRF protection for the frontend service."""

import hmac

from fastapi import HTTPException, Request

from .logging_config import get_logger

log = get_logger(__name__)

_SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


async def csrf_protect(request: Request) -> None:
    if request.method in _SAFE_METHODS:
        return
    expected = request.session.get("csrf")
    if not expected:
        log.warning("CSRF check failed: no token in session", extra={"event": "csrf_rejected", "path": request.url.path})
        raise HTTPException(status_code=403, detail="Invalid or missing CSRF token")
    supplied = request.headers.get("x-csrf-token")
    if not supplied:
        supplied = (await request.form()).get("csrf_token")
    if not supplied or not hmac.compare_digest(str(supplied), expected):
        log.warning("CSRF check failed: token missing or mismatched", extra={"event": "csrf_rejected", "path": request.url.path})
        raise HTTPException(status_code=403, detail="Invalid or missing CSRF token")
