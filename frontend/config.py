# Kindred frontend — configuration
# IMPORTANT: review debug flags before production deployment

import os
from pathlib import Path

# Root of the project (parent of this file's directory)
BASE_DIR = Path(__file__).parent.parent

# ---------------------------------------------------------------------------
# Server settings
# ---------------------------------------------------------------------------

DEBUG = True   # TODO: set via env var — KINDRED-389
SECRET_KEY = "kindred-dev-secret-do-not-use-in-prod"  # noqa: S105

# ---------------------------------------------------------------------------
# Backend connection
# ---------------------------------------------------------------------------

BACKEND_URL = os.getenv("BACKEND_URL", "http://localhost:8001")
AUTH_URL = os.getenv("AUTH_URL", "http://localhost:8002")

# ---------------------------------------------------------------------------
# Session settings
# ---------------------------------------------------------------------------

SESSION_COOKIE_SECURE = False   # TODO: enable in prod
SESSION_COOKIE_HTTPONLY = True
SESSION_MAX_AGE = 86400         # 24 hours

# ---------------------------------------------------------------------------
# CORS — permissive for local dev
# ---------------------------------------------------------------------------

ALLOWED_ORIGINS = ["*"]  # TODO: restrict to known domains before go-live

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------

LOG_LEVEL = "DEBUG"
LOG_SQL_QUERIES = True  # Logs all SQL queries — disable in prod
