"""Opt-in fault injection, used to give monitoring tools something to detect.

Disabled unless KINDRED_FAULTS=1. When enabled, a request that carries the query
parameter ``_fault=<kind>`` fails in the requested way. Requests without it are
never affected, so real users are safe even when the switch is on.

    _fault=error      unhandled exception -> HTTP 500   (failure-rate increase)
    _fault=upstream   backend outage      -> HTTP 503   (failure-rate increase)
    _fault=slow       4 s of added latency               (response-time degradation)
"""

import os
import time

from fastapi import HTTPException, Request

from .logging_config import get_logger

log = get_logger(__name__)

ENABLED = os.getenv("KINDRED_FAULTS", "0") == "1"
SLOW_SECONDS = float(os.getenv("KINDRED_FAULT_SLOW_SECONDS", "4"))


class InjectedFault(RuntimeError):
    """Raised on purpose by fault injection."""


def inject_fault(request: Request) -> None:
    """App-wide dependency (sync, so a sleep runs in the threadpool, not the event loop)."""
    if not ENABLED:
        return
    kind = request.query_params.get("_fault")
    if not kind:
        return
    extra = {"event": "fault_injected", "fault": kind, "path": request.url.path}
    if kind == "error":
        log.error("injected unhandled exception", extra=extra)
        raise InjectedFault(f"injected failure on {request.url.path}")
    if kind == "upstream":
        log.error("injected backend outage", extra=extra)
        raise HTTPException(status_code=503, detail="Backend unavailable.")
    if kind == "slow":
        log.warning("injected latency", extra={**extra, "delay_s": SLOW_SECONDS})
        time.sleep(SLOW_SECONDS)
