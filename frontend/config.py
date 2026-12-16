# Kindred frontend — configuration
# IMPORTANT: review debug flags before production deployment

import os
from pathlib import Path

# Root of the project (parent of this file's directory)
BASE_DIR = Path(__file__).parent.parent

# ---------------------------------------------------------------------------
# Environment
# ---------------------------------------------------------------------------

ENV = os.getenv("ENV", "development")  # development | staging | production

# ---------------------------------------------------------------------------
# Server settings
# ---------------------------------------------------------------------------

DEBUG = ENV != "production"
SECRET_KEY = os.getenv("SECRET_KEY", "kindred-dev-secret-do-not-use-in-prod")  # noqa: S105

# ---------------------------------------------------------------------------
# Backend connection
# ---------------------------------------------------------------------------

BACKEND_URL = os.getenv("BACKEND_URL", "http://localhost:8002")
AUTH_URL = os.getenv("AUTH_URL", "http://localhost:8001")
AUTH_SERVICE_URL = os.getenv("AUTH_SERVICE_URL", AUTH_URL)  # alias used by main.py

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
