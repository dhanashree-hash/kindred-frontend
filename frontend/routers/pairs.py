from fastapi import APIRouter, Form, Request
from fastapi.responses import RedirectResponse

from ..deps import flash, get_current_user, is_htmx, render, render_oob
from ..proxy import backend_delete, backend_get, backend_post

router = APIRouter()


def _after_action(request: Request, user: dict, focus: str, message: str):
    workshop_id = _parse_id(focus)
    if not is_htmx(request):
        flash(request, message)
        target = f"/pairs?workshop_id={workshop_id}" if workshop_id else "/pairs"
        return RedirectResponse(target, status_code=303)
    params = {"workshop_id": workshop_id} if workshop_id else {}
    _, page = backend_get(request, "/api/v1/pairs", params=params)
    return render_oob(request, user, "_pairs_content.html", toast=message, page=page, active="pairs")


def _parse_id(value: str) -> int | None:
    return int(value) if value and value.isdigit() and len(value) <= 18 else None


@router.get("/pairs")
def pairs_page(request: Request, workshop_id: str = ""):
    user = get_current_user(request)
    params = {"workshop_id": workshop_id} if workshop_id else {}
    _, page = backend_get(request, "/api/v1/pairs", params=params)
    return render(request, user, "pairs.html", page=page, active="pairs")


@router.post("/pair-requests")
def create_request(
    request: Request,
    workshop_id: str = Form(""),
    handle: str = Form(...),
    message: str = Form(""),
    focus: str = Form(""),
):
    user = get_current_user(request)
    wid = _parse_id(workshop_id)
    if not wid:
        return _after_action(request, user, focus, "Invalid workshop.")
    status, body = backend_post(request, "/api/v1/pair-requests", json={
        "workshop_id": wid, "handle": handle, "message": message,
    })
    if status == 422:
        return _after_action(request, user, focus, body.get("detail", "Request failed."))
    return _after_action(request, user, focus, body["message"])


@router.post("/pair-requests/{request_id}/accept")
def accept(request: Request, request_id: int, focus: str = Form("")):
    user = get_current_user(request)
    status, body = backend_post(request, f"/api/v1/pair-requests/{request_id}/accept")
    msg = body["message"] if status == 200 else body.get("detail", "Error.")
    return _after_action(request, user, focus, msg)


@router.post("/pair-requests/{request_id}/decline")
def decline(request: Request, request_id: int, focus: str = Form("")):
    user = get_current_user(request)
    status, body = backend_post(request, f"/api/v1/pair-requests/{request_id}/decline")
    msg = body["message"] if status == 200 else body.get("detail", "Error.")
    return _after_action(request, user, focus, msg)


@router.post("/pair-requests/{request_id}/withdraw")
def withdraw(request: Request, request_id: int, focus: str = Form("")):
    user = get_current_user(request)
    status = backend_delete(request, f"/api/v1/pair-requests/{request_id}")
    msg = "Request withdrawn." if status == 204 else "Error withdrawing request."
    return _after_action(request, user, focus, msg)
