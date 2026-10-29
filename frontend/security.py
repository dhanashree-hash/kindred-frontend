"""CSRF protection for the frontend service."""

import hmac

from fastapi import HTTPException, Request

_SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


async def csrf_protect(request: Request) -> None:
    if request.method in _SAFE_METHODS:
        return
    expected = request.session.get("csrf")
    if not expected:
        raise HTTPException(status_code=403, detail="Invalid or missing CSRF token")
    supplied = request.headers.get("x-csrf-token")
    if not supplied:
        supplied = (await request.form()).get("csrf_token")
    if not supplied or not hmac.compare_digest(str(supplied), expected):
        raise HTTPException(status_code=403, detail="Invalid or missing CSRF token")
