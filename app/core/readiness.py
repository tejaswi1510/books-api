"""Readiness checks: can this instance actually do its job right now?

Liveness  (/health) = "the process is running"  -> if it fails, restart me.
Readiness (/ready)  = "my dependencies work"    -> if it fails, stop sending me traffic.
"""

import logging
from collections.abc import Callable
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker

logger = logging.getLogger(__name__)

Check = Callable[[], bool]


def check_database(session_factory: sessionmaker[Session]) -> bool:
    """True if Postgres answers a trivial query (SELECT 1)."""
    with session_factory() as session:
        session.execute(text("SELECT 1"))
    return True


def check_data_file(path: Path) -> bool:
    """CSV mode: True if the data file exists and can be opened."""
    with open(path, "rb"):
        return True


def run_checks(checks: dict[str, Check]) -> dict[str, str]:
    """Run every check. Any exception counts as failed, and never crashes the endpoint."""
    results: dict[str, str] = {}
    for name, check in checks.items():
        try:
            results[name] = "ok" if check() else "failed"
        except Exception as exc:  # noqa: BLE001 - a probe must never raise
            # Log only the error TYPE: messages can contain hostnames or connection details.
            logger.warning("Readiness check '%s' failed: %s", name, type(exc).__name__)
            results[name] = "failed"
    return results
