"""HTTP proxy helpers for calling auth-service and backend.

Every frontend route that needs data calls these functions.
The access token from the session cookie is forwarded as a Bearer token.
"""

from __future__ import annotations

import httpx
from fastapi import HTTPException, Request

from . import config


def _auth_url(path: str) -> str:
    return f"{config.AUTH_SERVICE_URL.rstrip('/')}{path}"


def _backend_url(path: str) -> str:
    return f"{config.BACKEND_URL.rstrip('/')}{path}"


def _bearer(request: Request) -> dict[str, str]:
    token = request.session.get("access_token")
    return {"Authorization": f"Bearer {token}"} if token else {}


# ---------------------------------------------------------------------------
# Auth service calls
# ---------------------------------------------------------------------------

def auth_register(data: dict) -> dict:
    resp = httpx.post(_auth_url("/auth/register"), json=data, timeout=5.0)
    return resp.status_code, resp.json()


def auth_login(email: str, password: str) -> tuple[int, dict]:
    resp = httpx.post(_auth_url("/auth/login"), json={"email": email, "password": password}, timeout=5.0)
    return resp.status_code, resp.json()


def auth_demo_login(email: str) -> tuple[int, dict]:
    """Passwordless login for a pre-seeded demo account (demo builds only)."""
    resp = httpx.post(_auth_url("/auth/demo-login"), json={"email": email}, timeout=5.0)
    return resp.status_code, resp.json()


def auth_demo_personas() -> list[dict]:
    """List of passwordless demo accounts to render on the login page."""
    try:
        resp = httpx.get(_auth_url("/auth/demo-personas"), timeout=3.0)
        return resp.json() if resp.status_code == 200 else []
    except httpx.RequestError:
        return []


def auth_refresh(refresh_token: str) -> tuple[int, dict]:
    resp = httpx.post(_auth_url("/auth/refresh"), json={"refresh_token": refresh_token}, timeout=5.0)
    return resp.status_code, resp.json()


def auth_revoke(user_id: int) -> None:
    httpx.post(_auth_url("/auth/revoke"), json={"user_id": user_id}, timeout=5.0)


# ---------------------------------------------------------------------------
# Backend API calls (all require an access token)
# ---------------------------------------------------------------------------

def backend_get(request: Request, path: str, params: dict | None = None) -> tuple[int, any]:
    try:
        resp = httpx.get(_backend_url(path), headers=_bearer(request), params=params, timeout=5.0)
    except httpx.RequestError as exc:
        raise HTTPException(status_code=503, detail="Backend unavailable.") from exc
    return resp.status_code, resp.json() if resp.content else None


def backend_post(request: Request, path: str, json: dict | None = None) -> tuple[int, any]:
    try:
        resp = httpx.post(_backend_url(path), headers=_bearer(request), json=json, timeout=5.0)
    except httpx.RequestError as exc:
        raise HTTPException(status_code=503, detail="Backend unavailable.") from exc
    return resp.status_code, resp.json() if resp.content else None


def backend_put(request: Request, path: str, json: dict | None = None) -> tuple[int, any]:
    try:
        resp = httpx.put(_backend_url(path), headers=_bearer(request), json=json, timeout=5.0)
    except httpx.RequestError as exc:
        raise HTTPException(status_code=503, detail="Backend unavailable.") from exc
    return resp.status_code, resp.json() if resp.content else None


def backend_delete(request: Request, path: str) -> int:
    try:
        resp = httpx.delete(_backend_url(path), headers=_bearer(request), timeout=5.0)
    except httpx.RequestError as exc:
        raise HTTPException(status_code=503, detail="Backend unavailable.") from exc
    return resp.status_code
