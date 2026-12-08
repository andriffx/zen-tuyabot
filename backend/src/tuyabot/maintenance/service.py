"""Maintenance mode: application state persisted in app_state, not a setting."""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from typing import Any

from ..storage import db
from . import state

INACTIVE = {"on": False, "reason": None, "auto_off_at": None}


def _write(value: dict[str, Any]) -> None:
    with db.connection(immediate=True) as cur:
        cur.execute(
            "INSERT INTO app_state (key, value) VALUES ('maintenance', ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (json.dumps(value),),
        )


def _expired(maintenance: dict[str, Any]) -> bool:
    deadline = maintenance.get("auto_off_at")
    return bool(
        maintenance.get("on") and deadline and datetime.strptime(deadline, "%Y-%m-%d %H:%M:%S") <= datetime.now()
    )


def active() -> dict[str, Any] | None:
    maintenance = current()
    return maintenance if maintenance.get("on") else None


def is_on() -> bool:
    return active() is not None


def is_restoring(maintenance: dict[str, Any]) -> bool:
    return maintenance.get("restoring", maintenance.get("reason") == "restore database")


def current() -> dict[str, Any]:
    maintenance = state.get_state()
    # Leave the expired state available for the scheduler to finish and notify.
    return INACTIVE.copy() if _expired(maintenance) else maintenance


def enable(
    reason: str | None = None, auto_off_minutes: int | None = None, *, restoring: bool = False
) -> dict[str, Any]:
    value: dict[str, Any] = {"on": True, "reason": reason, "auto_off_at": None, "restoring": restoring}
    if auto_off_minutes:
        value["auto_off_at"] = (datetime.now() + timedelta(minutes=auto_off_minutes)).strftime(
            "%Y-%m-%d %H:%M:%S"
        )
    _write(value)
    return value


def disable() -> dict[str, Any]:
    value = INACTIVE.copy()
    _write(value)
    return value


def finish(*, only_expired: bool = False) -> bool:
    """Close maintenance atomically and report whether to announce completion."""
    if only_expired and not _expired(state.get_state()):
        return False
    with db.connection(immediate=True):
        previous = state.get_state()
        if not previous.get("on") or (only_expired and not _expired(previous)):
            return False
        disable()
        return not is_restoring(previous)


def block_response() -> tuple[int, dict[str, Any]]:
    return 503, {
        "detail": "maintenance",
        "message": "Sistem sedang dalam pemeliharaan",
        "retry_after": 60,
    }
