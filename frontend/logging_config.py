"""Structured (JSON) logging for the frontend.

One JSON object per line on stdout, which Lambda ships to CloudWatch Logs.
Every record carries the current request id (set by the request-logging
middleware), so one request can be followed across the middleware, routers and
upstream calls.

Never log passwords, tokens, cookies, request bodies or e-mail addresses.
"""
from __future__ import annotations

import contextvars
import json
import logging
import os
import sys
from datetime import datetime, timezone

LOGGER_NAME = "kindred"

request_id_var: contextvars.ContextVar[str] = contextvars.ContextVar("request_id", default="-")

# Attributes every LogRecord has; anything else was passed through `extra=`.
_STANDARD = set(logging.LogRecord("", 0, "", 0, "", (), None).__dict__) | {"message", "asctime"}


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry = {
            "timestamp": datetime.fromtimestamp(record.created, timezone.utc).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "request_id": request_id_var.get(),
        }
        entry.update({k: v for k, v in record.__dict__.items() if k not in _STANDARD})
        if record.exc_info:
            entry["exception"] = self.formatException(record.exc_info)
        return json.dumps(entry, default=str)


def configure_logging() -> None:
    """Idempotent; safe to call on every Lambda cold start and in tests."""
    logger = logging.getLogger(LOGGER_NAME)
    if getattr(logger, "_kindred_configured", False):
        return
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    logger.handlers = [handler]
    logger.setLevel(os.getenv("KINDRED_LOG_LEVEL", "INFO").upper())
    # Lambda's runtime installs its own root handler; don't double-print.
    logger.propagate = False
    logger._kindred_configured = True  # type: ignore[attr-defined]


def get_logger(name: str) -> logging.Logger:
    """`get_logger(__name__)` yields a child of the configured `kindred` logger."""
    short = name.split(".", 1)[1] if name.startswith("frontend.") else name
    return logging.getLogger(f"{LOGGER_NAME}.{short}")


FUNNEL_STEPS = ("1_discover", "2_schedule", "3_confirm")


def log_funnel(step: str, user: dict, **fields) -> None:
    """Emit one funnel record: event="funnel", funnel_step, user_id.

    Plain structured logging, so any log backend (Dynatrace, CloudWatch, Datadog...)
    can build the Discover -> Schedule -> Confirm funnel from it. Count distinct
    user_id per step; a page refresh repeats the record but not the user.
    """
    assert step in FUNNEL_STEPS, step
    get_logger("funnel").info(
        "funnel step", extra={"event": "funnel", "funnel_step": step, "user_id": user.get("user_id"), **fields}
    )
