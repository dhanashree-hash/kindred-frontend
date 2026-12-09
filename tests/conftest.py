"""Frontend test configuration.

All upstream HTTP calls (to auth-service and backend) are intercepted with
pytest-httpx so tests run entirely in-process.
"""

import os
import re
import re as _re

os.environ.setdefault("KINDRED_SECRET_KEY", "test-secret-key-for-frontend-suite-0123456789")

import pytest
from fastapi.testclient import TestClient

from frontend.main import create_app

DEMO_EMAIL = "jane@example.com"
DEMO_PASSWORD = "kindred-demo"
DEMO_USER = {
    "user_id": 1,
    "email": DEMO_EMAIL,
    "display_name": "Jane Doe",
    "photo_url": "",
    "location": "Mission District, SF",
    "bio": "New to the neighborhood.",
    "interests": ["Watercolor", "Ceramics"],
    "profile": {
        "handle": "ab12cd34ef56",
        "alias": "Amber Fox",
        "revealed": True,
        "name": "Jane Doe",
        "photo_url": "",
        "avatar_url": "/avatar/ab12cd34ef56.svg",
        "color": "#6E56CF",
        "label": "Jane Doe",
        "initials": "JD",
    },
}

DEMO_TOKENS = {
    "access_token": "dummy-access-token",
    "refresh_token": "dummy-refresh-token",
    "token_type": "bearer",
}

WORKSHOP_CARDS = [
    {
        "workshop": {"id": 1, "studio": "Riverside Studio", "title": "Loose Watercolor Landscapes",
                     "medium": "Watercolor", "price": 28, "capacity": 12, "area": "Mission District"},
        "next_session": {"id": 1, "starts_at": "2026-10-29T18:30:00", "label": "Evening session"},
        "spots_left": 10, "bookable": True, "interested_count": 2, "interested": [], "my_booking_id": None,
    },
    {
        "workshop": {"id": 2, "studio": "Kiln & Co.", "title": "Wheel Throwing Basics",
                     "medium": "Ceramics", "price": 45, "capacity": 8, "area": "Valencia Corridor"},
        "next_session": {"id": 4, "starts_at": "2026-10-29T10:00:00", "label": "Morning session"},
        "spots_left": 5, "bookable": True, "interested_count": 1, "interested": [], "my_booking_id": None,
    },
]

PAIRS_PAGE = {
    "incoming": [],
    "paired": [],
    "neighbors": [
        {
            "profile": {"handle": "bb22dd44ff66", "alias": "Bronze Crane", "revealed": False,
                        "name": "", "photo_url": "", "avatar_url": "/avatar/bb22dd44ff66.svg",
                        "color": "#6E56CF", "label": "Bronze Crane", "initials": "BC"},
            "workshop": {"id": 1, "studio": "Riverside Studio", "title": "Loose Watercolor Landscapes",
                         "medium": "Watercolor", "price": 28, "capacity": 12, "area": "Mission District"},
            "other_titles": [],
            "state": "none",
            "request_id": None,
        }
    ],
    "focus_workshop_id": None,
}

SCHEDULE_ROW = {
    "booking_id": 42,
    "session": {"id": 1, "starts_at": "2026-10-29T18:30:00", "label": "Evening session"},
    "workshop": {"id": 1, "studio": "Riverside Studio", "title": "Loose Watercolor Landscapes",
                 "medium": "Watercolor", "price": 28, "capacity": 12, "area": "Mission District"},
    "partner": None,
}

PICKER = {
    "workshop": {"id": 1, "studio": "Riverside Studio", "title": "Loose Watercolor Landscapes",
                 "medium": "Watercolor", "price": 28, "capacity": 12, "area": "Mission District"},
    "pair_id": None, "partner": None, "need": 1,
    "dates": [{"value": "2026-10-29", "dow": "Thu", "num": 29, "selected": True,
               "aria": "Thursday October 29", "full": False}],
    "times": [{"session": {"id": 1, "starts_at": "2026-10-29T18:30:00", "label": "Evening session"},
               "left": 10, "ok": True}],
    "selected_id": 1, "day_label": "Thu, Oct 29",
}


def _setup_mocks(httpx_mock, *, logged_in: bool = True):
    """Register standard mock responses for all upstream service calls."""

    # --- Auth service ---
    httpx_mock.add_response(
        method="POST", url="http://localhost:8001/auth/login",
        json=DEMO_TOKENS, status_code=200, is_reusable=True, is_optional=True,
    )
    httpx_mock.add_response(
        method="POST", url="http://localhost:8001/auth/register",
        json=DEMO_TOKENS, status_code=201, is_reusable=True, is_optional=True,
    )
    httpx_mock.add_response(
        method="GET", url="http://localhost:8001/auth/demo-personas",
        json=[], status_code=200, is_reusable=True, is_optional=True,
    )
    httpx_mock.add_response(
        method="POST", url="http://localhost:8001/auth/revoke",
        status_code=204, is_reusable=True, is_optional=True,
    )

    # --- Backend ---
    httpx_mock.add_response(
        method="GET", url="http://localhost:8002/api/v1/me",
        json=DEMO_USER, status_code=200, is_reusable=True, is_optional=True,
    )
    httpx_mock.add_response(
        method="GET", url=_re.compile(r"http://localhost:8002/api/v1/workshops(\?.*)?$"),
        json=WORKSHOP_CARDS, status_code=200, is_reusable=True, is_optional=True,
    )
    httpx_mock.add_response(
        method="GET", url="http://localhost:8002/api/v1/mediums",
        json=["Ceramics", "Collage", "Printmaking", "Watercolor"], status_code=200, is_reusable=True, is_optional=True,
    )
    httpx_mock.add_response(
        method="GET", url="http://localhost:8002/api/v1/pairs",
        json=PAIRS_PAGE, status_code=200, is_reusable=True, is_optional=True,
    )
    httpx_mock.add_response(
        method="GET", url=_re.compile(r"http://localhost:8002/api/v1/pairs\?.*"),
        json=PAIRS_PAGE, status_code=200, is_reusable=True, is_optional=True,
    )
    httpx_mock.add_response(
        method="GET", url="http://localhost:8002/api/v1/pairs/incoming/count",
        json=0, status_code=200, is_reusable=True, is_optional=True,
    )
    httpx_mock.add_response(
        method="GET", url="http://localhost:8002/api/v1/schedule",
        json=[SCHEDULE_ROW], status_code=200, is_reusable=True, is_optional=True,
    )
    httpx_mock.add_response(
        method="GET", url=_re.compile(r"http://localhost:8002/api/v1/workshops/\d+/schedule.*"),
        json=PICKER, status_code=200, is_reusable=True, is_optional=True,
    )
    httpx_mock.add_response(
        method="GET", url=_re.compile(r"http://localhost:8002/api/v1/bookings/\d+"),
        json={"id": 42, "session": SCHEDULE_ROW["session"], "workshop": SCHEDULE_ROW["workshop"],
              "mode": "solo", "partner": None, "me": DEMO_USER["profile"]},
        status_code=200, is_reusable=True, is_optional=True,
    )
    httpx_mock.add_response(
        method="POST", url="http://localhost:8002/api/v1/bookings",
        json={"id": 42, "session": SCHEDULE_ROW["session"], "workshop": SCHEDULE_ROW["workshop"],
              "mode": "solo", "partner": None, "me": DEMO_USER["profile"]},
        status_code=201, is_reusable=True, is_optional=True,
    )
    httpx_mock.add_response(
        method="DELETE", url=_re.compile(r"http://localhost:8002/api/v1/bookings/\d+"),
        status_code=204, is_reusable=True, is_optional=True,
    )
    httpx_mock.add_response(
        method="POST", url=_re.compile(r"http://localhost:8002/api/v1/pair-requests.*"),
        json={"request_id": 10, "mutual": False, "message": "Request sent."},
        status_code=201, is_reusable=True, is_optional=True,
    )
    httpx_mock.add_response(
        method="DELETE", url=_re.compile(r"http://localhost:8002/api/v1/pair-requests/\d+"),
        status_code=204, is_reusable=True, is_optional=True,
    )
    httpx_mock.add_response(
        method="PUT", url="http://localhost:8002/api/v1/me",
        json=DEMO_USER, status_code=200, is_reusable=True, is_optional=True,
    )
    httpx_mock.add_response(
        method="GET", url=_re.compile(r"http://localhost:8002/avatar/.+\.svg"),
        content=b'<svg></svg>', headers={"content-type": "image/svg+xml"},
        status_code=200, is_reusable=True, is_optional=True,
    )


FORM_TOKEN_RE = re.compile(r'name="csrf_token" value="([^"]*)"')
HEADER_TOKEN_RE = re.compile(r'"X-CSRF-Token": "([^"]+)"')


def token_from(html: str) -> str:
    m = FORM_TOKEN_RE.search(html)
    if m:
        return m.group(1)
    m = HEADER_TOKEN_RE.search(html)
    return m.group(1) if m else ""


@pytest.fixture
def app(httpx_mock):
    _setup_mocks(httpx_mock)
    _app = create_app()
    with TestClient(_app):
        yield _app


@pytest.fixture
def client(app):
    return TestClient(app, follow_redirects=False)


class LoggedInClient:
    """Browser-like session for a logged-in user."""

    def __init__(self, http: TestClient):
        self.http = http
        self._login()

    def _login(self):
        page = self.http.get("/login")
        token = token_from(page.text)
        r = self.http.post("/login", data={
            "email": DEMO_EMAIL, "password": DEMO_PASSWORD, "csrf_token": token,
        })
        assert r.status_code == 303, f"Login failed: {r.text}"

    def get(self, url, **kw):
        return self.http.get(url, **kw)

    def post(self, url, data=None, htmx=False, **kw):
        page = self.http.get("/profile")
        token = token_from(page.text)
        headers = {"X-CSRF-Token": token}
        if htmx:
            headers["HX-Request"] = "true"
        return self.http.post(url, data=data or {}, headers=headers, **kw)

    def pages(self, *urls):
        return "\n".join(self.get(u).text for u in urls)


@pytest.fixture
def jane(client):
    return LoggedInClient(client)
