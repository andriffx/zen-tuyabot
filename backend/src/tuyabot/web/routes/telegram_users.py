"""Telegram user management API (separate entity from web accounts)."""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse

from ...access import permissions as perm_catalog
from ...access import roles as roles_module
from ...storage import db
from ...storage.repos import audit, roles, telegram_users
from ...telegram.manager import manager
from ..deps import Principal, request_id, require

router = APIRouter(prefix="/api/telegram-users", tags=["telegram-users"])
BACKUP_FORMAT = "zen-tuyabot.telegram-users"
MAX_BACKUP_BYTES = 5 * 1024 * 1024


def _backup_access(principal: Principal) -> None:
    if principal.actor_kind != "web" or principal.role_slug != "superadmin":
        raise HTTPException(status_code=403, detail="Only dashboard Superadmins can back up or restore Telegram users.")


def _role_checked(principal: Principal, role_id: Any) -> dict:
    if not isinstance(role_id, int):
        raise HTTPException(status_code=422, detail={"errors": [{"key": "role_id", "message": "role_id wajib"}]})
    role = roles.get(role_id)
    if role is None:
        raise HTTPException(status_code=422, detail={"errors": [{"key": "role_id", "message": "Role tidak ada"}]})
    if not perm_catalog.is_subset(roles_module.effective_permissions(role), principal.permissions):
        raise HTTPException(status_code=403, detail="Tidak boleh memberi role dengan izin melebihi izin Anda")
    return role


def _target_guard(principal: Principal, record: dict) -> None:
    role = roles.get(record["role_id"])
    if role and not perm_catalog.is_subset(roles_module.effective_permissions(role), principal.permissions):
        raise HTTPException(status_code=403, detail="Tidak boleh mengubah user dengan izin melebihi izin Anda")


def _active_role(record: dict | None) -> int | None:
    return record["role_id"] if record and record["is_active"] else None


@router.get("/backup")
async def backup_users(principal: Principal = Depends(require("manage_users"))) -> JSONResponse:
    _backup_access(principal)
    users = [
        {
            "telegram_id": str(row["telegram_id"]),
            "label": row["label"],
            "role_slug": row["role_slug"],
            "is_active": bool(row["is_active"]),
            "receive_notifications": bool(row["receive_notifications"]),
        }
        for row in telegram_users.list_all()
    ]
    return JSONResponse(
        {"format": BACKUP_FORMAT, "version": 1, "users": users},
        headers={"Content-Disposition": 'attachment; filename="telegram-users.json"'},
    )


def _read_backup(raw: bytes) -> list[tuple[int, str, str | None, bool, bool]]:
    try:
        document = json.loads(raw)
    except (ValueError, RecursionError) as exc:
        raise HTTPException(status_code=422, detail="Invalid Telegram users backup JSON.") from exc
    if (
        not isinstance(document, dict) or document.get("format") != BACKUP_FORMAT
        or type(document.get("version")) is not int or document["version"] != 1
        or not isinstance(document.get("users"), list)
    ):
        raise HTTPException(status_code=422, detail="Unsupported Telegram users backup format.")

    accounts = []
    seen: set[int] = set()
    for index, row in enumerate(document["users"], 1):
        if not isinstance(row, dict):
            raise HTTPException(status_code=422, detail=f"Invalid user at row {index}.")
        raw_id = row.get("telegram_id")
        slug = row.get("role_slug")
        label = row.get("label")
        active = row.get("is_active")
        notifications = row.get("receive_notifications")
        if (
            not isinstance(raw_id, str) or not 1 <= len(raw_id) <= 19
            or not raw_id.isascii() or not raw_id.isdecimal()
        ):
            raise HTTPException(status_code=422, detail=f"Invalid Telegram ID at row {index}.")
        telegram_id = int(raw_id)
        if not 0 < telegram_id <= 2**63 - 1 or telegram_id in seen:
            raise HTTPException(status_code=422, detail=f"Invalid or duplicate Telegram ID at row {index}.")
        if (
            not isinstance(slug, str) or not slug or not slug.isascii() or "label" not in row
            or (label is not None and not isinstance(label, str))
            or not isinstance(active, bool) or not isinstance(notifications, bool)
        ):
            raise HTTPException(status_code=422, detail=f"Invalid user data at row {index}.")
        if label is not None:
            try:
                label.encode("utf-8")
            except UnicodeEncodeError as exc:
                raise HTTPException(status_code=422, detail=f"Invalid label at row {index}.") from exc
        seen.add(telegram_id)
        accounts.append((telegram_id, slug, label, active, notifications))
    return accounts


@router.post("/restore")
async def restore_users(
    request: Request,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    principal: Principal = Depends(require("manage_users")),
) -> dict[str, int]:
    _backup_access(principal)
    raw = await file.read(MAX_BACKUP_BYTES + 1)
    if len(raw) > MAX_BACKUP_BYTES:
        raise HTTPException(status_code=413, detail="The Telegram users backup exceeds 5 MB.")
    accounts = _read_backup(raw)
    counts = {"created": 0, "updated": 0, "unchanged": 0}
    refresh = []
    changes = []
    with db.connection(immediate=True):
        available_roles = {role["slug"]: role["id"] for role in roles.list_all()}
        missing = sorted({slug for _, slug, _, _, _ in accounts if slug not in available_roles})
        if missing:
            names = ", ".join(slug[:64] for slug in missing[:8])
            suffix = ", …" if len(missing) > 8 else ""
            raise HTTPException(status_code=422, detail=f"Create these roles before restoring: {names}{suffix}")
        existing = {row["telegram_id"]: row for row in telegram_users.list_all()}
        for telegram_id, slug, label, active, notifications in accounts:
            role_id = available_roles[slug]
            previous = existing.get(telegram_id)
            values = (role_id, label, active, notifications)
            if previous is None:
                counts["created"] += 1
            elif values == (
                previous["role_id"], previous["label"], previous["is_active"], previous["receive_notifications"]
            ):
                counts["unchanged"] += 1
                continue
            else:
                counts["updated"] += 1
                if _active_role(previous) != (role_id if active else None):
                    refresh.append(telegram_id)
            changes.append((telegram_id, *values))
        telegram_users.restore_rows(changes)

    audit.write(
        principal.actor_kind, principal.actor_id, principal.label, "telegram_users.restore",
        target_kind="telegram_user", details=counts,
        ip=request.client.host if request.client else None, request_id=request_id(request),
    )
    for telegram_id in refresh:
        background_tasks.add_task(manager.refresh_user_menu, telegram_id)
    return counts


@router.get("")
async def list_users(principal: Principal = Depends(require("manage_users"))) -> dict[str, Any]:
    rows = telegram_users.list_all()
    for row in rows:
        row.pop("role_permissions", None)
    return {"telegram_users": rows}


@router.post("")
async def create_user(
    payload: dict[str, Any],
    request: Request,
    background_tasks: BackgroundTasks,
    principal: Principal = Depends(require("manage_users")),
) -> dict[str, Any]:
    telegram_id = payload.get("telegram_id")
    if isinstance(telegram_id, bool) or not isinstance(telegram_id, int):
        raise HTTPException(
            status_code=422, detail={"errors": [{"key": "telegram_id", "message": "harus angka"}]}
        )
    role = _role_checked(principal, payload.get("role_id"))
    previous = telegram_users.get(telegram_id)

    try:
        telegram_users.upsert(
            telegram_id,
            role["id"],
            label=payload.get("label"),
            created_by_web_user_id=principal.actor_id if principal.actor_kind == "web" else None,
        )
    except telegram_users.TelegramUserError as exc:
        raise HTTPException(status_code=422, detail={"errors": [{"key": exc.code, "message": exc.message}]}) from exc

    audit.write(
        principal.actor_kind, principal.actor_id, principal.label, "telegram_users.create",
        target_kind="telegram_user", target_id=telegram_id,
        details={"role_id": role["id"], "role_slug": role["slug"]},
        ip=request.client.host if request.client else None,
        request_id=request_id(request),
    )
    updated = telegram_users.get(telegram_id)
    if _active_role(previous) != _active_role(updated):
        background_tasks.add_task(manager.refresh_user_menu, telegram_id)
    return updated or {}


@router.patch("/{telegram_id}")
async def update_user(
    telegram_id: int,
    payload: dict[str, Any],
    request: Request,
    background_tasks: BackgroundTasks,
    principal: Principal = Depends(require("manage_users")),
) -> dict[str, Any]:
    record = telegram_users.get(telegram_id)
    if record is None:
        raise HTTPException(status_code=404, detail="User Telegram tidak ditemukan")
    _target_guard(principal, record)

    label = payload.get("label")
    if label is not None and not isinstance(label, str):
        raise HTTPException(status_code=422, detail={
            "errors": [{"key": "label", "message": "Label must be text"}],
        })

    if "receive_notifications" in payload:
        if principal.actor_kind != "web" or principal.role_slug != "superadmin":
            raise HTTPException(status_code=403, detail="Hanya Superadmin yang dapat memilih penerima notifikasi")
        if not isinstance(payload["receive_notifications"], bool):
            raise HTTPException(status_code=422, detail={
                "errors": [{"key": "receive_notifications", "message": "Harus berupa boolean"}],
            })

    if "role_id" in payload:
        role = _role_checked(principal, payload["role_id"])
        telegram_users.upsert(
            telegram_id,
            role["id"],
            created_by_web_user_id=record.get("created_by_web_user_id"),
        )
    if "label" in payload:
        telegram_users.set_label(telegram_id, (label or "").strip() or None)

    if isinstance(payload.get("is_active"), bool):
        telegram_users.set_active(telegram_id, payload["is_active"])
    if "receive_notifications" in payload:
        telegram_users.set_receive_notifications(telegram_id, payload["receive_notifications"])

    audit.write(
        principal.actor_kind, principal.actor_id, principal.label, "telegram_users.update",
        target_kind="telegram_user", target_id=telegram_id,
        details={
            "role_id": payload.get("role_id"),
            "label_changed": "label" in payload,
            "is_active": payload.get("is_active"),
            "receive_notifications": payload.get("receive_notifications"),
        },
        ip=request.client.host if request.client else None,
        request_id=request_id(request),
    )
    updated = telegram_users.get(telegram_id)
    if _active_role(record) != _active_role(updated):
        background_tasks.add_task(manager.refresh_user_menu, telegram_id)
    return updated or {}


@router.delete("/{telegram_id}")
async def delete_user(
    telegram_id: int,
    request: Request,
    background_tasks: BackgroundTasks,
    principal: Principal = Depends(require("manage_users")),
) -> dict[str, Any]:
    record = telegram_users.get(telegram_id)
    if record is None:
        raise HTTPException(status_code=404, detail="User Telegram tidak ditemukan")
    _target_guard(principal, record)

    telegram_users.delete(telegram_id)
    audit.write(
        principal.actor_kind, principal.actor_id, principal.label, "telegram_users.delete",
        target_kind="telegram_user", target_id=telegram_id,
        ip=request.client.host if request.client else None,
        request_id=request_id(request),
    )
    if record["is_active"]:
        background_tasks.add_task(manager.refresh_user_menu, telegram_id)
    return {"deleted": True}
