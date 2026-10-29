from fastapi import APIRouter, Form, HTTPException, Request
from fastapi.responses import RedirectResponse

from ..deps import flash, get_current_user, is_htmx, render, render_oob
from ..proxy import backend_delete, backend_get, backend_post

router = APIRouter()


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
        raise HTTPException(status_code=404, detail="Workshop not found")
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
        raise HTTPException(status_code=404, detail="Workshop not found")
    return render(request, user, "_picker.html", active="schedule", **ctx)


@router.post("/bookings")
def create(request: Request, session_id: str = Form(""), pair: str = Form("")):
    user = get_current_user(request)
    sid = _parse_id(session_id)
    if not sid:
        flash(request, "Invalid session.")
        return RedirectResponse("/", status_code=303)
    pair_id = _parse_id(pair)
    status, body = backend_post(request, "/api/v1/bookings", json={
        "session_id": sid,
        "pair_request_id": pair_id,
    })
    if status != 201:
        flash(request, body.get("detail", "Booking failed."))
        back = f"/workshops/{body.get('workshop_id', 1)}/schedule"
        return RedirectResponse(back, status_code=303)
    return RedirectResponse(f"/bookings/{body['id']}", status_code=303)


@router.get("/bookings/{booking_id}")
def confirmed(request: Request, booking_id: int):
    user = get_current_user(request)
    status, body = backend_get(request, f"/api/v1/bookings/{booking_id}")
    if status == 404:
        raise HTTPException(status_code=404, detail="Booking not found")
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
    if not is_htmx(request):
        flash(request, note)
        return RedirectResponse("/schedule", status_code=303)
    _, rows = backend_get(request, "/api/v1/schedule")
    return render_oob(request, user, "_schedule_list.html", toast=note, rows=rows or [], active="schedule")
