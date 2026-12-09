from fastapi import APIRouter, Query, Request

from ..deps import LoginRequired, get_current_user, is_htmx, render
from ..logging_config import get_logger, log_funnel
from ..proxy import backend_get

router = APIRouter()
log = get_logger(__name__)


@router.get("/")
def discover(
    request: Request,
    q: str = "",
    medium: str = "",
    cheap: str = "",
    evening: str = "",
    open_only: str = Query("", alias="open"),
):
    user = get_current_user(request)
    params = {k: v for k, v in {
        "q": q[:100], "medium": medium, "cheap": cheap,
        "evening": evening, "open": open_only,
    }.items() if v}

    status, cards = backend_get(request, "/api/v1/workshops", params=params)
    _, mediums = backend_get(request, "/api/v1/mediums")

    if status != 200:
        log.error("workshop list unavailable", extra={"event": "discover_failed", "upstream_status": status})
    filters = {"q": q, "medium": medium, "cheap": cheap, "evening": evening, "open_only": open_only}
    fragment = (
        is_htmx(request)
        and request.headers.get("hx-target") == "workshop-list"
        and request.headers.get("hx-history-restore-request") != "true"
    )
    if status == 200 and not fragment:
        log_funnel("1_discover", user)
    response = render(
        request, user, "_workshop_list.html" if fragment else "discover.html",
        cards=cards or [], filters=filters, mediums=mediums or [], active="discover",
    )
    response.headers["Vary"] = "HX-Request, HX-Target, HX-History-Restore-Request"
    return response
