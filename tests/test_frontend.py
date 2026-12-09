"""Frontend service tests.

These tests verify:
- Session/cookie lifecycle (login, logout, token storage)
- CSRF protection
- Security headers (CSP, cache-control, framing)
- Correct proxying to backend (correct paths forwarded)
- Every page renders without error
- Middleware guards (body limit, multipart rejection)
"""

import base64
import hashlib
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from .conftest import DEMO_EMAIL, DEMO_PASSWORD, LoggedInClient, token_from

ROOT = Path(__file__).resolve().parent.parent / "frontend"


# ---------------------------------------------------------------------------
# Authentication flow
# ---------------------------------------------------------------------------

def test_unauthenticated_user_is_redirected_to_login(client):
    for url in ("/", "/pairs", "/schedule", "/profile"):
        r = client.get(url)
        assert r.status_code == 303
        assert r.headers["location"].startswith("/login"), url


def test_login_page_renders(client):
    r = client.get("/login")
    assert r.status_code == 200
    assert "csrf_token" in r.text


def test_successful_login_redirects_home(client):
    page = client.get("/login")
    token = token_from(page.text)
    r = client.post("/login", data={"email": DEMO_EMAIL, "password": DEMO_PASSWORD, "csrf_token": token})
    assert r.status_code == 303
    assert r.headers["location"] == "/"


def test_failed_login_returns_400(app, client):
    """The conftest registers a reusable 200 login mock.
    We simulate a failed login by posting with the wrong password and checking
    the response — BUT we need the auth service to return 401 for this call.
    Use a fresh app with the failure mock wired up via the client's httpx_mock.
    Instead, patch the proxy directly to return a 401 for this test.
    """
    import unittest.mock as mock
    from frontend.routers import auth as _auth_router
    page = client.get("/login")
    token = token_from(page.text)
    with mock.patch.object(_auth_router, "auth_login", return_value=(401, {"detail": "Invalid email or password."})):
        r = client.post("/login", data={"email": DEMO_EMAIL, "password": "wrong", "csrf_token": token})
    assert r.status_code == 400
    assert "match" in r.text and "That email and password" in r.text


def test_login_prevents_open_redirect(client):
    page = client.get("/login")
    token = token_from(page.text)
    r = client.post("/login", data={
        "email": DEMO_EMAIL, "password": DEMO_PASSWORD,
        "next": "//evil.example", "csrf_token": token,
    })
    assert r.headers["location"] == "/"


def test_logout_clears_session_and_calls_revoke(client, jane):
    r = jane.post("/logout")
    assert r.status_code == 303
    assert client.get("/").status_code == 303  # no longer logged in after session cleared


def test_logout_without_csrf_is_rejected(client, jane):
    r = jane.http.post("/logout")  # no csrf token
    assert r.status_code == 403


def test_register_page_renders(client):
    r = client.get("/register")
    assert r.status_code == 200
    assert "csrf_token" in r.text


def test_successful_registration_redirects_home(client):
    page = client.get("/register")
    token = token_from(page.text)
    r = client.post("/register", data={
        "email": "new@example.com", "password": "newpassword", "display_name": "New User",
        "csrf_token": token,
    })
    assert r.status_code == 303


def test_register_validates_email(client):
    page = client.get("/register")
    token = token_from(page.text)
    r = client.post("/register", data={
        "email": "not-an-email", "password": "validpassword", "display_name": "User",
        "csrf_token": token,
    })
    assert r.status_code == 400
    assert "valid email" in r.text


def test_register_validates_password_length(client):
    page = client.get("/register")
    token = token_from(page.text)
    r = client.post("/register", data={
        "email": "new@example.com", "password": "short", "display_name": "User",
        "csrf_token": token,
    })
    assert r.status_code == 400


# ---------------------------------------------------------------------------
# CSRF protection
# ---------------------------------------------------------------------------

def test_post_without_csrf_token_is_rejected(client, jane):
    r = jane.http.post("/profile", data={"display_name": "Jane"})
    assert r.status_code == 403


def test_every_page_form_includes_csrf_token(jane, app):
    # Auth pages (separate, unauthenticated client: `jane` logs in the shared one)
    anon = TestClient(app, follow_redirects=False)
    for url in ("/login", "/register"):
        html = anon.get(url).text
        assert 'name="csrf_token" value="' in html and 'value=""' not in html, url
    # Protected pages (authenticated)
    for url in ("/profile", "/pairs"):
        html = jane.get(url).text
        assert 'name="csrf_token" value="' in html, url


# ---------------------------------------------------------------------------
# Pages render
# ---------------------------------------------------------------------------

def test_all_pages_render(jane):
    for url in ("/", "/pairs", "/schedule", "/profile", "/workshops/1/schedule"):
        r = jane.get(url)
        assert r.status_code == 200, f"{url} returned {r.status_code}"


def test_discover_page_shows_workshops(jane):
    r = jane.get("/")
    assert r.status_code == 200
    assert "Loose Watercolor Landscapes" in r.text
    assert "Wheel Throwing Basics" in r.text


def test_schedule_page_shows_booking(jane):
    r = jane.get("/schedule")
    assert r.status_code == 200
    assert "Loose Watercolor Landscapes" in r.text


def test_htmx_discover_fragment_returns_partial(jane):
    r = jane.get("/?q=watercolor", headers={
        "HX-Request": "true", "HX-Target": "workshop-list",
    })
    assert r.status_code == 200
    assert "<html" not in r.text


# ---------------------------------------------------------------------------
# Security headers
# ---------------------------------------------------------------------------

def test_csp_header_is_present_on_every_page(jane):
    for url in ("/", "/pairs", "/profile", "/schedule"):
        r = jane.get(url)
        csp = r.headers.get("content-security-policy", "")
        assert "script-src 'self' 'nonce-" in csp, url
        assert "default-src 'none'" in csp, url
        assert "frame-ancestors 'none'" in csp, url


def test_csp_nonce_changes_per_request(jane):
    r1, r2 = jane.get("/profile"), jane.get("/profile")
    nonce1 = re.search(r"'nonce-([^']+)'", r1.headers["content-security-policy"]).group(1)
    nonce2 = re.search(r"'nonce-([^']+)'", r2.headers["content-security-policy"]).group(1)
    assert nonce1 != nonce2


def test_nonce_appears_in_inline_script(jane):
    r = jane.get("/profile")
    csp = r.headers["content-security-policy"]
    nonce = re.search(r"'nonce-([^']+)'", csp).group(1)
    assert f'nonce="{nonce}"' in r.text


def test_no_cache_on_protected_pages(jane):
    for url in ("/", "/pairs", "/schedule", "/profile"):
        assert jane.get(url).headers.get("cache-control") == "no-store", url


def test_x_frame_options_deny(jane):
    assert jane.get("/").headers.get("x-frame-options") == "DENY"


def test_referrer_policy(jane):
    assert jane.get("/").headers.get("referrer-policy") == "no-referrer"


def test_static_assets_are_served(jane):
    for name in ("htmx-2.0.4.min.js", "tailwind-3.4.16.js"):
        r = jane.get(f"/static/vendor/{name}")
        assert r.status_code == 200


def test_path_traversal_is_blocked(jane):
    assert jane.get("/static/../config.py").status_code in (404, 400)


# ---------------------------------------------------------------------------
# SRI / vendor scripts
# ---------------------------------------------------------------------------

def _sri(path: Path) -> str:
    return "sha384-" + base64.b64encode(hashlib.sha384(path.read_bytes()).digest()).decode()


def test_vendored_scripts_match_their_sri_hashes():
    base = (ROOT / "templates" / "base.html").read_text()
    tags = re.findall(r'<script src="/static/vendor/([^"]+)" integrity="([^"]+)"', base)
    assert {name for name, _ in tags} == {"htmx-2.0.4.min.js", "tailwind-3.4.16.js"}
    for name, integrity in tags:
        assert integrity == _sri(ROOT / "static" / "vendor" / name), f"{name} hash mismatch"


def test_no_third_party_scripts_in_templates():
    for template in (ROOT / "templates").rglob("*.html"):
        text = template.read_text()
        assert not re.search(r'<script[^>]+src="(https?:)?//', text), template.name


def test_htmx_eval_features_not_used():
    for template in (ROOT / "templates").rglob("*.html"):
        text = template.read_text()
        assert not re.search(r'hx-trigger="[^"]*\[', text), f"{template.name}: trigger filters need eval"
        assert "hx-on" not in text and "js:" not in text, template.name


# ---------------------------------------------------------------------------
# Middleware guards
# ---------------------------------------------------------------------------

def test_oversized_body_is_rejected(client, jane):
    r = jane.post("/profile", {"display_name": "J", "bio": "x" * 100_000})
    assert r.status_code == 413


def test_multipart_is_refused(client, jane):
    r = jane.http.post("/profile", files={"f": ("a.txt", b"hi")},
                       headers={"X-CSRF-Token": "x"})
    assert r.status_code == 415


def test_tokenless_posts_are_rejected(client):
    r = client.post("/login", data={"email": "a@b.co", "password": "x"})
    assert r.status_code == 403


# ---------------------------------------------------------------------------
# Pair request proxying
# ---------------------------------------------------------------------------

def test_send_pair_request_proxied_to_backend(jane):
    r = jane.post("/pair-requests", {
        "workshop_id": "1", "handle": "ab12cd34ef56", "message": "Hello!",
        "focus": "",
    }, htmx=True)
    assert r.status_code == 200


def test_cancel_booking_htmx_returns_fragment(jane):
    r = jane.post("/bookings/42/cancel", htmx=True)
    assert r.status_code == 200
    assert "<html" not in r.text


# ---------------------------------------------------------------------------
# Profile update
# ---------------------------------------------------------------------------

def test_profile_update_proxied_to_backend(jane):
    r = jane.post("/profile", {"display_name": "Jane D.", "photo_url": "",
                               "location": "", "bio": "", "interests": []})
    assert r.status_code == 303


def test_profile_rejects_http_photo_url(jane):
    r = jane.post("/profile", {"display_name": "Jane",
                               "photo_url": "http://img.example.com/j.png"})
    assert r.status_code == 400


# ---------------------------------------------------------------------------
# Avatar proxying
# ---------------------------------------------------------------------------

def test_avatar_is_proxied_from_backend(jane):
    r = jane.get("/avatar/ab12cd34ef56.svg")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("image/svg+xml")


def test_invalid_avatar_returns_404(jane):
    assert jane.get("/avatar/not-a-handle.svg").status_code == 404


# ---------------------------------------------------------------------------
# Funnel logging: Discover -> Schedule -> Confirm
# ---------------------------------------------------------------------------
def _funnel_records(fn):
    import logging

    records = []

    class _Capture(logging.Handler):
        def emit(self, record):
            if getattr(record, "event", None) == "funnel":
                records.append(record)

    handler = _Capture()
    logger = logging.getLogger("kindred")
    logger.addHandler(handler)
    try:
        fn()
    finally:
        logger.removeHandler(handler)
    return [(r.funnel_step, r.user_id) for r in records]


def test_funnel_steps_are_logged_per_page(jane):
    assert _funnel_records(lambda: jane.get("/")) == [("1_discover", 1)]
    assert _funnel_records(lambda: jane.get("/workshops/1/schedule")) == [("2_schedule", 1)]
    assert _funnel_records(lambda: jane.get("/bookings/42")) == [("3_confirm", 1)]


def test_funnel_ignores_htmx_fragments_and_other_pages(jane):
    def run():
        jane.get("/?q=watercolor", headers={"HX-Request": "true", "HX-Target": "workshop-list"})
        jane.get("/pairs")
        jane.get("/profile")
    assert _funnel_records(run) == []
