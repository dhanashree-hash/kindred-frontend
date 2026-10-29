import secrets
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.sessions import SessionMiddleware

from . import config
from .deps import (
    LoginRequired, base_context, login_required_handler, render, templates,
)
from .limits import BodyLimitMiddleware, StateChangeGuardMiddleware
from .routers import auth, avatars, bookings, discover, pairs, profile
from .security import csrf_protect

CSP = (
    "default-src 'none'; "
    "script-src 'self' 'nonce-{nonce}'; "
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
    "font-src https://fonts.gstatic.com; "
    "img-src 'self' https:; "
    "connect-src 'self'; "
    "form-action 'self'; "
    "frame-ancestors 'none'; "
    "base-uri 'none'; "
    "object-src 'none'"
)


def create_app() -> FastAPI:
    @asynccontextmanager
    async def lifespan(_: FastAPI):
        yield

    app = FastAPI(
        title="Kindred", lifespan=lifespan, dependencies=[Depends(csrf_protect)],
        docs_url=None, redoc_url=None, openapi_url=None,
    )
    app.add_middleware(StateChangeGuardMiddleware)
    app.add_middleware(
        SessionMiddleware,
        secret_key=config.SECRET_KEY,
        same_site="lax",
        https_only=config.ENV == "production",
        max_age=config.SESSION_MAX_AGE,
    )

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        request.state.csp_nonce = secrets.token_urlsafe(16)
        response = await call_next(request)
        response.headers.setdefault("Content-Security-Policy", CSP.format(nonce=request.state.csp_nonce))
        if not request.url.path.startswith("/static/"):
            response.headers.setdefault("Cache-Control", "no-store")
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        return response

    app.mount(
        "/static",
        StaticFiles(directory=str(config.BASE_DIR / "frontend" / "static")),
        name="static",
    )
    app.add_middleware(BodyLimitMiddleware)
    app.add_exception_handler(LoginRequired, login_required_handler)

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException):
        titles = {403: "Not allowed", 404: "Not found"}
        user = request.session.get("user")
        ctx = base_context(
            request, user,
            title=titles.get(exc.status_code, "Something went wrong"),
            detail=exc.detail,
        )
        return templates.TemplateResponse(request, "error.html", ctx, status_code=exc.status_code)

    for module in (auth, discover, pairs, bookings, profile, avatars):
        app.include_router(module.router)

    @app.get("/health", include_in_schema=False)
    async def health():
        return {"status": "ok"}

    return app


app = create_app()

# AWS Lambda entry point (API Gateway proxy → ASGI via Mangum).
from mangum import Mangum  # noqa: E402

handler = Mangum(app)
