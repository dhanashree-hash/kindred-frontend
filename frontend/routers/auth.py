import re

from fastapi import APIRouter, Form, Request
from fastapi.responses import RedirectResponse

from ..deps import LoginRequired, base_context, flash, render, templates
from ..logging_config import get_logger
from ..proxy import (
    auth_demo_login,
    auth_demo_personas,
    auth_login,
    auth_register,
    auth_revoke,
    backend_get,
)

router = APIRouter()
log = get_logger(__name__)

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def safe_next(path: str) -> str:
    return path if path.startswith("/") and not path.startswith("//") and "\\" not in path else "/"


@router.get("/login")
def login_page(request: Request, next: str = "/"):
    if request.session.get("access_token"):
        return RedirectResponse("/", status_code=303)
    return render(
        request, None, "auth/login.html",
        next=safe_next(next), email="", personas=auth_demo_personas(),
    )


def _establish_session(request: Request, body: dict, next_path: str) -> RedirectResponse:
    """Store tokens + user info in the session and redirect."""
    request.session["access_token"] = body["access_token"]
    request.session["refresh_token"] = body["refresh_token"]
    _status, me = backend_get(request, "/api/v1/me")
    if _status == 200:
        request.session["user"] = me
        log.info("session established", extra={"event": "login_success", "user_id": me.get("user_id")})
    else:
        log.error("session established but profile fetch failed", extra={"event": "login_profile_failed", "upstream_status": _status})
    return RedirectResponse(next_path, status_code=303)


@router.post("/demo-login")
def demo_login(request: Request, email: str = Form(""), next: str = Form("/")):
    """Passwordless sign-in for a pre-seeded demo account."""
    status, body = auth_demo_login(email.strip().lower())
    if status != 200:
        log.warning("demo login failed", extra={"event": "demo_login_failed", "upstream_status": status})
        return render(
            request, None, "auth/login.html", status_code=400,
            next=safe_next(next), email="", personas=auth_demo_personas(),
            error="That demo account isn't available.",
        )
    return _establish_session(request, body, safe_next(next))


@router.post("/login")
def login(
    request: Request,
    email: str = Form(""),
    password: str = Form(""),
    next: str = Form("/"),
):
    status, body = auth_login(email.strip().lower(), password)
    if status != 200:
        log.warning("password login failed", extra={"event": "login_failed", "upstream_status": status})
        return render(
            request, None, "auth/login.html", status_code=400,
            next=safe_next(next), email=email,
            error="That email and password don't match.",
        )
    request.session["access_token"] = body["access_token"]
    request.session["refresh_token"] = body["refresh_token"]

    # Fetch user info for the session
    _status, me = backend_get(request, "/api/v1/me")
    if _status == 200:
        request.session["user"] = me
        log.info("session established", extra={"event": "login_success", "user_id": me.get("user_id")})
    else:
        log.error("session established but profile fetch failed", extra={"event": "login_profile_failed", "upstream_status": _status})
    return RedirectResponse(safe_next(next), status_code=303)


@router.get("/register")
def register_page(request: Request):
    # Fetch available mediums from backend (no auth needed)
    import httpx
    from .. import config
    try:
        resp = httpx.get(f"{config.BACKEND_URL}/api/v1/mediums",
                         headers={"Authorization": "Bearer dummy"}, timeout=3.0)
        mediums = resp.json() if resp.status_code == 200 else []
    except Exception:
        log.error("could not load mediums for registration page", exc_info=True, extra={"event": "register_mediums_failed"})
        mediums = []
    return render(request, None, "auth/register.html", form={}, errors={}, mediums=mediums)


@router.post("/register")
def register(
    request: Request,
    email: str = Form(""),
    password: str = Form(""),
    display_name: str = Form(""),
    location: str = Form(""),
    interests: list[str] = Form(default_factory=list),
):
    email = email.strip().lower()
    display_name = " ".join(display_name.split())
    location = location.strip()

    errors: dict[str, str] = {}
    if not _EMAIL.match(email) or len(email) > 254:
        errors["email"] = "Enter a valid email address."
    if not 8 <= len(password) <= 128:
        errors["password"] = "Use 8 to 128 characters."
    if not 1 <= len(display_name) <= 80:
        errors["display_name"] = "Tell us what to call you (up to 80 characters)."
    if len(location) > 120:
        errors["location"] = "Keep it under 120 characters."

    if errors:
        log.warning("registration validation failed", extra={"event": "register_invalid", "fields": sorted(errors)})
        form = dict(email=email, display_name=display_name, location=location, interests=interests)
        return render(request, None, "auth/register.html", status_code=400, form=form, errors=errors, mediums=[])

    status, body = auth_register({
        "email": email, "password": password,
        "display_name": display_name, "location": location, "interests": interests,
    })
    if status == 409:
        log.warning("registration rejected: account exists", extra={"event": "register_conflict"})
        errors["email"] = "That email can't be used. Try signing in instead."
        form = dict(email=email, display_name=display_name, location=location, interests=interests)
        return render(request, None, "auth/register.html", status_code=400, form=form, errors=errors, mediums=[])
    if status != 201:
        log.error("registration failed upstream", extra={"event": "register_failed", "upstream_status": status})
        return render(request, None, "auth/register.html", status_code=400,
                      form={}, errors={"__all__": "Registration failed."}, mediums=[])

    request.session["access_token"] = body["access_token"]
    request.session["refresh_token"] = body["refresh_token"]
    _status, me = backend_get(request, "/api/v1/me")
    if _status == 200:
        request.session["user"] = me
        log.info("registration succeeded", extra={"event": "register_success", "user_id": me.get("user_id")})
    else:
        log.error("registered but profile fetch failed", extra={"event": "register_profile_failed", "upstream_status": _status})
    request.session["flash"] = "Welcome to Kindred. Neighbors only ever see your alias until you both say yes."
    return RedirectResponse("/", status_code=303)


@router.post("/logout")
def logout(request: Request):
    user = request.session.get("user")
    log.info("logout", extra={"event": "logout", "user_id": (user or {}).get("user_id")})
    if user:
        auth_revoke(user["user_id"])
    request.session.clear()
    return RedirectResponse("/login", status_code=303)
