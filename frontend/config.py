import os
import secrets
from collections.abc import Mapping
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

ENV = os.getenv("KINDRED_ENV", "development")

# URLs of the upstream services
AUTH_SERVICE_URL = os.getenv("AUTH_SERVICE_URL", "http://localhost:8001")
BACKEND_URL = os.getenv("BACKEND_URL", "http://localhost:8002")

SESSION_MAX_AGE = 60 * 60 * 24 * 14  # 14 days; refresh token lifetime matches

MIN_SECRET_LENGTH = 32


def load_secret(environ: Mapping[str, str] = os.environ, path: Path = BASE_DIR / ".frontend_secret") -> str:
    """Key used to sign the browser session cookie (stores access + refresh tokens)."""
    key = environ.get("KINDRED_SECRET_KEY")
    if key:
        if len(key) < MIN_SECRET_LENGTH:
            raise RuntimeError(f"KINDRED_SECRET_KEY must be at least {MIN_SECRET_LENGTH} characters.")
        return key
    if environ.get("KINDRED_ENV", "development") == "production":
        raise RuntimeError("Set KINDRED_SECRET_KEY before running in production.")
    while True:
        try:
            existing = path.read_text().strip()
            if existing:
                return existing
            continue
        except FileNotFoundError:
            pass
        try:
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            continue
        with os.fdopen(fd, "w") as f:
            f.write(secrets.token_urlsafe(48))


SECRET_KEY = load_secret()
