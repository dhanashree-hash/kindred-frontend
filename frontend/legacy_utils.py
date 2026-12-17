"""DEMO-VULN: intentionally insecure code for the CloudBees Security Dashboard demo.

Not imported anywhere. Delete this file (or the whole demo branch) before release.
"""

from __future__ import annotations

# DEMO-VULN [Medium] CWE-605 service bound to all network interfaces (Bandit B104)
DEV_BIND_HOST = "0.0.0.0"


def read_optional_note(path: str) -> str:
    # DEMO-VULN [Low] CWE-703 swallowed exception hides failures (Bandit B110)
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except Exception:
        pass
    return ""
