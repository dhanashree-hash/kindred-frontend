from fastapi import APIRouter, Form, HTTPException, Request
from fastapi.responses import RedirectResponse

from ..deps import flash, get_current_user, is_htmx, render, render_oob
from ..logging_config import get_logger, log_funnel
from ..proxy import backend_delete, backend_get, backend_post

router = APIRouter()
log = get_logger(__name__)


def _parse_id(value: str) -> int | None:
    return int(value) if value and value.isdigit() and len(value) <= 18 else None


@router.get("/workshops/{workshop_id}/schedule")
def schedule_page(request: Request, workshop_id: int, pair: str = "", date: str = ""):
    user = get_current_user(request)
    params = {}
    if pair:
        params["pair"] = pair
    if date:
        params["date"] = date
    status, ctx = backend_get(request, f"/api/v1/workshops/{workshop_id}/schedule", params=params)
    if status == 404:
        log.warning("workshop not found", extra={"event": "workshop_not_found", "workshop_id": workshop_id})
        raise HTTPException(status_code=404, detail="Workshop not found")
    log_funnel("2_schedule", user, workshop_id=workshop_id)
    return render(request, user, "workshop_schedule.html", active="schedule", **ctx)


@router.get("/workshops/{workshop_id}/picker")
def picker(request: Request, workshop_id: int, pair: str = "", date: str = ""):
    user = get_current_user(request)
    params = {}
    if pair:
        params["pair"] = pair
    if date:
        params["date"] = date
    status, ctx = backend_get(request, f"/api/v1/workshops/{workshop_id}/schedule", params=params)
    if status == 404:
        log.warning("workshop not found", extra={"event": "workshop_not_found", "workshop_id": workshop_id})
        raise HTTPException(status_code=404, detail="Workshop not found")
    return render(request, user, "_picker.html", active="schedule", **ctx)


@router.post("/bookings")
def create(request: Request, session_id: str = Form(""), pair: str = Form("")):
    user = get_current_user(request)
    sid = _parse_id(session_id)
    if not sid:
        log.warning("booking rejected: invalid session id", extra={"event": "booking_invalid"})
        flash(request, "Invalid session.")
        return RedirectResponse("/", status_code=303)
    pair_id = _parse_id(pair)
    status, body = backend_post(request, "/api/v1/bookings", json={
        "session_id": sid,
        "pair_request_id": pair_id,
    })
    if status != 201:
        log.warning("booking failed", extra={"event": "booking_failed", "session_id": sid, "upstream_status": status})
        flash(request, body.get("detail", "Booking failed."))
        back = f"/workshops/{body.get('workshop_id', 1)}/schedule"
        return RedirectResponse(back, status_code=303)
    log.info("booking created", extra={"event": "booking_created", "booking_id": body["id"], "session_id": sid, "user_id": user.get("user_id")})
    return RedirectResponse(f"/bookings/{body['id']}", status_code=303)


@router.get("/bookings/{booking_id}")
def confirmed(request: Request, booking_id: int):
    user = get_current_user(request)
    status, body = backend_get(request, f"/api/v1/bookings/{booking_id}")
    if status == 404:
        log.warning("booking not found", extra={"event": "booking_not_found", "booking_id": booking_id})
        raise HTTPException(status_code=404, detail="Booking not found")
    log_funnel("3_confirm", user, booking_id=booking_id)
    return render(request, user, "confirmed.html", active="schedule", **body)


@router.get("/schedule")
def my_schedule(request: Request):
    user = get_current_user(request)
    _, rows = backend_get(request, "/api/v1/schedule")
    return render(request, user, "schedule.html", rows=rows or [], active="schedule")


@router.post("/bookings/{booking_id}/cancel")
def cancel(request: Request, booking_id: int):
    user = get_current_user(request)
    status = backend_delete(request, f"/api/v1/bookings/{booking_id}")
    note = "Booking cancelled." if status == 204 else "Could not cancel booking."
    if status == 204:
        log.info("booking cancelled", extra={"event": "booking_cancelled", "booking_id": booking_id, "user_id": user.get("user_id")})
    else:
        log.warning("booking cancel failed", extra={"event": "booking_cancel_failed", "booking_id": booking_id, "upstream_status": status})
    if not is_htmx(request):
        flash(request, note)
        return RedirectResponse("/schedule", status_code=303)
    _, rows = backend_get(request, "/api/v1/schedule")
    return render_oob(request, user, "_schedule_list.html", toast=note, rows=rows or [], active="schedule")
