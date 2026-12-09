from __future__ import annotations

import secrets

from fastapi import HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates
from markupsafe import Markup

from . import config
from .logging_config import get_logger
from .proxy import auth_refresh

log = get_logger(__name__)

ICONS = {
    "pin": '<path d="M12 21s-7-6.2-7-11.5A7 7 0 0 1 19 9.5C19 14.8 12 21 12 21z"/><circle cx="12" cy="9.5" r="2.5"/>',
    "search": '<circle cx="11" cy="11" r="7"/><path d="M20 20l-3.5-3.5"/>',
    "filter": '<path d="M4 7h9M17 7h3M4 12h3M11 12h9M4 17h11M19 17h1"/><circle cx="15" cy="7" r="2"/><circle cx="9" cy="12" r="2"/><circle cx="17" cy="17" r="2"/>',
    "clock": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    "people": '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20a6.5 6.5 0 0 1 13 0"/><path d="M16 4.5a3.5 3.5 0 0 1 0 7M18 14.5a6.5 6.5 0 0 1 3.5 5.5"/>',
    "person": '<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>',
    "shield": '<path d="M12 3l7 3v5c0 4.5-3 8.2-7 10-4-1.8-7-5.5-7-10V6l7-3z"/><path d="M9 12l2 2 4-4"/>',
    "shield-plain": '<path d="M12 3l7 3v5c0 4.5-3 8.2-7 10-4-1.8-7-5.5-7-10V6l7-3z"/>',
    "calendar": '<rect x="3.5" y="5" width="17" height="15" rx="2.5"/><path d="M3.5 10h17M8 3v4M16 3v4"/>',
    "calendar-dots": '<rect x="3.5" y="5" width="17" height="15" rx="2.5"/><path d="M3.5 10h17M8 3v4M16 3v4"/><path d="M8 14h2M12 14h2M8 17h2M12 17h2"/>',
    "check": '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
    "back": '<path d="M15 18l-6-6 6-6"/>',
    "home": '<path d="M4 11l8-7 8 7v9a1 1 0 0 1-1 1h-4v-6h-6v6H5a1 1 0 0 1-1-1z"/>',
    "sparkle": '<path d="M12 3l1.8 4.7 4.7 1.8-4.7 1.8L12 16l-1.8-4.7-4.7-1.8 4.7-1.8z"/><path d="M19 15l.8 2.2 2.2.8-2.2.8L19 21l-.8-2.2-2.2-.8 2.2-.8z"/>',
    "lock": '<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/>',
    "unlock": '<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V8a4 4 0 0 1 7.5-2"/>',
    "send": '<path d="M21 3L10 14"/><path d="M21 3l-7 18-4-7-7-4 18-7z"/>',
    "close": '<path d="M6 6l12 12M18 6L6 18"/>',
    "mail": '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M3 7l9 6 9-6"/>',
}

MEDIUM_STYLES = {
    "watercolor": ("#DCEFFB", "#0F5C8F", "#2A9BE0"),
    "ceramics": ("#FDEBD2", "#8A4A05", "#E39A2D"),
    "printmaking": ("#E1F3E6", "#1F6B3A", "#3DAA62"),
    "collage": ("#FBE3EE", "#9A2F5E", "#E2679A"),
    "default": ("#EFE9FB", "#5B3FB8", "#7C5BD6"),
}


def medium_style(medium: str) -> dict[str, str]:
    bg, fg, dot = MEDIUM_STYLES.get(medium.casefold(), MEDIUM_STYLES["default"])
    return {"bg": bg, "fg": fg, "dot": dot}


from datetime import date, datetime as _datetime


def _parse_dt(val) -> _datetime:
    """Accept either a datetime object or an ISO string."""
    if isinstance(val, str):
        return _datetime.fromisoformat(val)
    return val


def fmt_time(dt) -> str:
    dt = _parse_dt(dt)
    return f"{dt.hour % 12 or 12}:{dt.minute:02d} {'PM' if dt.hour >= 12 else 'AM'}"


def fmt_day(dt) -> str:
    dt = _parse_dt(dt)
    return f"{dt:%a}, {dt:%b} {dt.day}"


def fmt_weekday(dt) -> str:
    return f"{_parse_dt(dt):%a}"


def fmt_daynum(dt) -> int:
    return _parse_dt(dt).day


def fmt_when(dt) -> str:
    dt = _parse_dt(dt)
    return f"{fmt_day(dt)}, {fmt_time(dt)}"


def _first_name(name: str) -> str:
    return name.split()[0] if name.strip() else name


templates = Jinja2Templates(directory=str(config.BASE_DIR / "frontend" / "templates"))
_env = templates.env
_env.globals["ICONS"] = {k: Markup(v) for k, v in ICONS.items()}
_env.globals["medium_style"] = medium_style
_env.filters.update(time=fmt_time, day=fmt_day, when=fmt_when, weekday=fmt_weekday, daynum=fmt_daynum, first_name=_first_name)


class LoginRequired(Exception):
    pass


def login_required_handler(request: Request, _: LoginRequired) -> Response:
    log.info("login required, redirecting", extra={"event": "login_required", "path": request.url.path})
    if request.headers.get("hx-request"):
        return Response(status_code=204, headers={"HX-Redirect": "/login"})
    return RedirectResponse(f"/login?next={request.url.path}" if request.method == "GET" else "/login", status_code=303)


def get_current_user(request: Request) -> dict:
    """Return the stored user dict from the session, refreshing tokens if needed."""
    user = request.session.get("user")
    if not user:
        raise LoginRequired()
    return user


def csrf_token(request: Request) -> str:
    token = request.session.get("csrf")
    if not token:
        token = request.session["csrf"] = secrets.token_urlsafe(32)
    return token


def nav_counts(request: Request) -> dict:
    return request.session.get("nav", {"incoming": 0, "bookings": 0})


def base_context(request: Request, user: dict | None, nav: dict | None = None, **ctx) -> dict:
    return {
        "request": request,
        "user": user,
        "csrf_token": csrf_token(request),
        "csp_nonce": getattr(request.state, "csp_nonce", ""),
        "nav": nav or {"incoming": 0, "bookings": 0},
        "toast": request.session.pop("flash", None),
        **ctx,
    }


def render(
    request: Request, user: dict | None, name: str, status_code: int = 200, **ctx
) -> HTMLResponse:
    nav = nav_counts(request) if user else None
    return templates.TemplateResponse(request, name, base_context(request, user, nav, **ctx), status_code=status_code)


def render_oob(request: Request, user: dict, name: str, toast: str | None = None, **ctx) -> HTMLResponse:
    context = base_context(request, user, nav_counts(request), **ctx)
    context["toast"] = toast or context["toast"]
    context["oob"] = True
    return templates.TemplateResponse(request, name, context)


def is_htmx(request: Request) -> bool:
    return request.headers.get("hx-request") == "true"


def flash(request: Request, message: str) -> None:
    request.session["flash"] = message
