from fastapi import APIRouter, Form, Request
from fastapi.responses import RedirectResponse

from ..deps import get_current_user, render
from ..logging_config import get_logger
from ..proxy import backend_get, backend_put

router = APIRouter()
log = get_logger(__name__)


def _valid_photo(url: str) -> bool:
    if not url:
        return True
    from urllib.parse import urlparse
    parsed = urlparse(url)
    return parsed.scheme == "https" and bool(parsed.netloc) and len(url) <= 500


@router.get("/profile")
def profile_page(request: Request):
    user = get_current_user(request)
    _, me = backend_get(request, "/api/v1/me")
    _, mediums = backend_get(request, "/api/v1/mediums")
    return render(
        request, user, "profile.html",
        me=me.get("profile") if me else {},
        mediums=mediums or [],
        form={
            "display_name": me.get("display_name", "") if me else "",
            "photo_url": me.get("photo_url", "") if me else "",
            "location": me.get("location", "") if me else "",
            "bio": me.get("bio", "") if me else "",
            "interests": me.get("interests", []) if me else [],
        },
        errors={},
        active="profile",
    )


@router.post("/profile")
def save_profile(
    request: Request,
    display_name: str = Form(""),
    photo_url: str = Form(""),
    location: str = Form(""),
    bio: str = Form(""),
    interests: list[str] = Form(default_factory=list),
):
    user = get_current_user(request)
    display_name = " ".join(display_name.split())
    photo_url = photo_url.strip()

    errors: dict[str, str] = {}
    if not 1 <= len(display_name) <= 80:
        errors["display_name"] = "Enter a name (up to 80 characters)."
    if photo_url and not _valid_photo(photo_url):
        errors["photo_url"] = "Use a full https:// link to an image."
    if len(location) > 120:
        errors["location"] = "Keep it under 120 characters."
    if len(bio) > 500:
        errors["bio"] = "Keep it under 500 characters."

    if errors:
        log.warning("profile validation failed", extra={"event": "profile_invalid", "fields": sorted(errors)})
        _, mediums = backend_get(request, "/api/v1/mediums")
        _, me = backend_get(request, "/api/v1/me")
        return render(
            request, user, "profile.html", status_code=400,
            me=me.get("profile") if me else {},
            mediums=mediums or [],
            form=dict(display_name=display_name, photo_url=photo_url,
                      location=location, bio=bio, interests=interests),
            errors=errors, active="profile",
        )

    status, _ = backend_put(request, f"/api/v1/me", json={
        "display_name": display_name, "photo_url": photo_url,
        "location": location, "bio": bio, "interests": interests,
    })
    if status < 400:
        log.info("profile saved", extra={"event": "profile_saved", "user_id": user.get("user_id")})
    else:
        log.error("profile save failed upstream", extra={"event": "profile_save_failed", "upstream_status": status})
    request.session["flash"] = "Profile saved."
    return RedirectResponse("/profile", status_code=303)
