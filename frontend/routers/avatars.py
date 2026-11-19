"""Proxy avatar requests to the backend service."""

import httpx
from fastapi import APIRouter, HTTPException, Response

from .. import config
from ..logging_config import get_logger

log = get_logger(__name__)

router = APIRouter()


@router.get("/avatar/{handle}.svg")
def avatar(handle: str):
    if len(handle) != 12 or any(c not in "0123456789abcdef" for c in handle):
        log.warning("avatar request rejected: malformed handle", extra={"event": "avatar_invalid"})
        raise HTTPException(status_code=404)
    try:
        resp = httpx.get(
            f"{config.BACKEND_URL}/avatar/{handle}.svg",
            timeout=3.0,
        )
    except httpx.RequestError as exc:
        log.error("avatar upstream call failed", exc_info=True, extra={"event": "upstream_error", "upstream": "backend", "error_type": type(exc).__name__})
        raise HTTPException(status_code=503, detail="Backend unavailable.") from exc
    if resp.status_code == 404:
        log.info("avatar not found", extra={"event": "avatar_not_found"})
        raise HTTPException(status_code=404)
    return Response(
        resp.content,
        media_type="image/svg+xml",
        headers={
            "Cache-Control": "public, max-age=86400",
            "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'",
        },
    )
