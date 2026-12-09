import secrets
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.sessions import SessionMiddleware

from . import config
from .faults import inject_fault
from .deps import (
    LoginRequired, base_context, login_required_handler, render, templates,
)
from .limits import BodyLimitMiddleware, StateChangeGuardMiddleware
from .logging_config import configure_logging, get_logger, request_id_var
from .request_log import RequestLogMiddleware
from .routers import auth, avatars, bookings, discover, pairs, profile
from .security import csrf_protect

configure_logging()
log = get_logger(__name__)

CSP = (
    "default-src 'none'; "
    "script-src 'self' 'nonce-{nonce}'; "
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
    "font-src https://fonts.gstatic.com; "
    "img-src 'self' https:; "
    "connect-src 'self' https://*.bf.dynatrace.com; "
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
        title="Kindred", lifespan=lifespan, dependencies=[Depends(inject_fault), Depends(csrf_protect)],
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
    # Added last so it is outermost: it logs guard rejections and unhandled errors too.
    app.add_middleware(RequestLogMiddleware)
    app.add_exception_handler(LoginRequired, login_required_handler)

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException):
        level = log.error if exc.status_code >= 500 else log.warning
        level("http error response", extra={
            "event": "http_error", "status": exc.status_code, "detail": str(exc.detail),
            "method": request.method, "path": request.url.path,
        })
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
# Module import == Lambda cold start. (Mangum runs ASGI lifespan on every invocation, so not logged there.)
log.info("application initialised", extra={"event": "app_init", "env": config.ENV, "auth_service_url": config.AUTH_SERVICE_URL, "backend_url": config.BACKEND_URL})

# AWS Lambda entry point (API Gateway proxy → ASGI via Mangum).
from mangum import Mangum  # noqa: E402

_mangum = Mangum(app)


# Plain function (not the Mangum instance) so the Dynatrace OneAgent can patch
# the handler; it fails on objects without a __qualname__.
def handler(event, context):
    rid = getattr(context, "aws_request_id", "-")
    token = request_id_var.set(rid)
    http = (event.get("requestContext") or {}).get("http") or {}
    log.info("lambda invocation started", extra={
        "event": "lambda_start", "method": http.get("method"), "path": http.get("path"),
        "remaining_ms": context.get_remaining_time_in_millis() if hasattr(context, "get_remaining_time_in_millis") else None,
    })
    try:
        result = _mangum(event, context)
    except Exception:
        log.exception("lambda invocation failed", extra={"event": "lambda_error"})
        raise
    else:
        log.info("lambda invocation finished", extra={
            "event": "lambda_end",
            "status": result.get("statusCode") if isinstance(result, dict) else None,
        })
        return result
    finally:
        request_id_var.reset(token)
