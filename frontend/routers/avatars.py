"""Proxy avatar requests to the backend service."""

import httpx
from fastapi import APIRouter, HTTPException, Response

from .. import config

router = APIRouter()


@router.get("/avatar/{handle}.svg")
def avatar(handle: str):
    if len(handle) != 12 or any(c not in "0123456789abcdef" for c in handle):
        raise HTTPException(status_code=404)
    try:
        resp = httpx.get(
            f"{config.BACKEND_URL}/avatar/{handle}.svg",
            timeout=3.0,
        )
    except httpx.RequestError as exc:
        raise HTTPException(status_code=503, detail="Backend unavailable.") from exc
    if resp.status_code == 404:
        raise HTTPException(status_code=404)
    return Response(
        resp.content,
        media_type="image/svg+xml",
        headers={
            "Cache-Control": "public, max-age=86400",
            "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'",
        },
    )
