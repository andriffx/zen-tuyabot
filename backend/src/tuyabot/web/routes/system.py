"""Maintenance mode API and audit log API."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request

from ...maintenance import service as maintenance_service
from ...storage import db
from ...storage.repos import audit
from ...telegram.manager import manager
from ..deps import Principal, request_id, require

router = APIRouter(prefix="/api", tags=["system"])


@router.get("/maintenance/status")
async def maintenance_status() -> dict[str, Any]:
    """Public within an authenticated session: the SPA needs it to render the banner."""
    return {"maintenance": maintenance_service.is_on()}


@router.get("/maintenance")
async def read_maintenance(principal: Principal = Depends(require("monitoring"))) -> dict[str, Any]:
    state = maintenance_service.current()
    return {"maintenance": bool(state.get("on")), "state": state}


@router.post("/maintenance")
async def toggle_maintenance(
    payload: dict[str, Any],
    request: Request,
    background_tasks: BackgroundTasks,
    principal: Principal = Depends(require("manage_devices")),
) -> dict[str, Any]:
    if principal.actor_kind != "web" or principal.role_slug != "superadmin":
        raise HTTPException(status_code=403, detail="Hanya Superadmin web yang dapat mengubah mode pemeliharaan")

    enabled = bool(payload.get("enabled", True))
    reason = payload.get("reason")
    if enabled:
        minutes = payload.get("auto_off_minutes")
        try:
            from ...settings import service as settings_service

            minutes = int(minutes) if minutes else settings_service.get_int("maintenance.auto_off_minutes")
        except (TypeError, ValueError):
            minutes = None
        with db.connection(immediate=True):
            finished = maintenance_service.finish(only_expired=True)
            was_active = maintenance_service.is_on()
            state = maintenance_service.enable(reason=reason, auto_off_minutes=minutes)
            is_active = maintenance_service.is_on()
            if not is_active:
                state = maintenance_service.disable()
        if finished:
            background_tasks.add_task(manager.notify_maintenance, enabled=False)
        if is_active and not was_active:
            background_tasks.add_task(manager.notify_maintenance, enabled=True)
    else:
        if maintenance_service.finish():
            background_tasks.add_task(manager.notify_maintenance, enabled=False)
        state = maintenance_service.current()
        is_active = False

    audit.write(
        principal.actor_kind, principal.actor_id, principal.label,
        "maintenance.enable" if enabled else "maintenance.disable",
        target_kind="system", target_id="maintenance",
        details={"reason": reason, "state": state},
        ip=request.client.host if request.client else None,
        request_id=request_id(request),
    )
    return {"maintenance": is_active, "state": state}


@router.get("/audit")
async def read_audit(
    limit: int = Query(default=20),
    offset: int = Query(default=0),
    actor_kind: str | None = Query(default=None),
    action: str | None = Query(default=None),
    result: str | None = Query(default=None),
    target_kind: str | None = Query(default=None),
    request_id_filter: str | None = Query(default=None, alias="request_id"),
    since: str | None = Query(default=None),
    until: str | None = Query(default=None),
    principal: Principal = Depends(require("monitoring")),
) -> dict[str, Any]:
    rows, total = audit.page(
        limit=limit,
        offset=offset,
        actor_kind=actor_kind,
        action=action,
        result=result,
        target_kind=target_kind,
        request_id=request_id_filter,
        since=since,
        until=until,
    )
    return {"items": rows, "total": total, "limit": limit, "offset": offset}
