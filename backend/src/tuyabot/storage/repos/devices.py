"""Device repository."""

from __future__ import annotations

import json
import math
import re
import unicodedata
from typing import Any

from ...devices import dps as dps_module
from .. import db
from . import roles as roles_repo

WATCHDOG_ROLE_SETTING = "watchdog.trigger_role_ids"
WATCHDOG_DEFAULTS = {
    "idle_watt": 200.0,
    "check_minutes": 3,
    "max_minutes": 30,
    "sample_count": 3,
    "sample_delay_seconds": 2.0,
}

_DEVICE_SELECT = f"""
    SELECT d.*, setting.value AS watchdog_role_ids
    FROM devices d
    LEFT JOIN device_settings setting
      ON setting.device_id = d.id AND setting.key = '{WATCHDOG_ROLE_SETTING}'
"""


class DeviceError(ValueError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def _telegram_icon(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        icon = value.strip()
        if not icon:
            return None
        if re.fullmatch(r"[#*0-9]\ufe0f?\u20e3", icon):
            return icon
        if len(icon) <= 16:
            symbols = [unicodedata.category(char).startswith("S") for char in icon]
            if any(symbols) and all(
                symbol or char in "\u200d\ufe0e\ufe0f" or "\U000e0020" <= char <= "\U000e007f"
                for char, symbol in zip(icon, symbols, strict=True)
            ):
                return icon
    raise DeviceError("telegram_icon", "Gunakan emoji untuk ikon Telegram (maksimal 16 karakter).")


def _description(value: Any) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or len(value.strip()) > 300:
        raise DeviceError("description", "Deskripsi harus berupa teks maksimal 300 karakter.")
    return value.strip() or None


def _row_to_device(row) -> dict[str, Any]:
    device = dict(row)
    device["dps"] = json.loads(device.get("dps") or "{}")
    device["features"] = json.loads(device.get("features") or "{}")
    device["watchdog_role_ids"] = json.loads(device.get("watchdog_role_ids") or "null")
    # DEPRECATED: access_roles hanya dipertahankan agar migrasi 0005 dapat
    # mem-backfill role_device_access. Sumber otorisasi kini role_device_access;
    # jangan tambahkan pemakaian baru. Penghapusan kolom menyusul di migrasi
    # tersendiri setelah kode dipastikan tidak membacanya lagi.
    device["access_roles"] = json.loads(device.get("access_roles") or "[]")
    device["is_active"] = bool(device.get("is_active"))
    return device


def list_all(*, active_only: bool = False) -> list[dict[str, Any]]:
    query = _DEVICE_SELECT
    if active_only:
        query += " WHERE d.is_active = 1"
    query += " ORDER BY d.sort_order, d.label, d.id"
    with db.connection() as cur:
        cur.execute(query)
        return [_row_to_device(row) for row in cur.fetchall()]


def get(device_id: int) -> dict[str, Any] | None:
    with db.connection() as cur:
        cur.execute(_DEVICE_SELECT + " WHERE d.id = ?", (device_id,))
        row = cur.fetchone()
        return _row_to_device(row) if row else None


def get_by_name(name: str) -> dict[str, Any] | None:
    with db.connection() as cur:
        cur.execute(_DEVICE_SELECT + " WHERE d.name = ?", (name,))
        row = cur.fetchone()
        return _row_to_device(row) if row else None


def create(payload: dict[str, Any]) -> int:
    name = str(payload.get("name", "")).strip().lower()
    if not name or not name.replace("-", "").replace("_", "").isalnum():
        raise DeviceError("name", "nama perangkat wajib (huruf, angka, - atau _)")
    device_type = str(payload.get("type") or "plug")
    telegram_icon = _telegram_icon(payload.get("telegram_icon"))
    description = _description(payload.get("description"))
    if device_type not in dps_module.DEVICE_TYPES:
        raise DeviceError("type", f"tipe harus salah satu: {', '.join(dps_module.DEVICE_TYPES)}")

    mapping = payload.get("dps")
    if mapping is None:
        mapping = dps_module.template_for(device_type)
    try:
        mapping = dps_module.validate(mapping, device_type)
    except ValueError as exc:
        raise DeviceError("dps", str(exc)) from exc

    features = payload.get("features") or {}
    if not isinstance(features, dict):
        raise DeviceError("features", "features harus objek")

    access_roles = payload.get("access_roles") or []
    if not isinstance(access_roles, list) or not all(isinstance(x, int) for x in access_roles):
        raise DeviceError("access_roles", "access_roles harus array id role")

    try:
        with db.connection(immediate=True) as cur:
            cur.execute(
                """
                INSERT INTO devices
                    (name, label, tuya_id, local_key, ip, version, type, dps,
                     features, access_roles, is_active, sort_order, telegram_icon, description)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    name,
                    str(payload.get("label") or name),
                    str(payload.get("tuya_id", "")),
                    str(payload.get("local_key", "")),
                    payload.get("ip"),
                    float(payload.get("version") or 3.5),
                    device_type,
                    json.dumps(mapping),
                    json.dumps(features),
                    json.dumps(sorted(access_roles)),
                    1 if payload.get("is_active", True) else 0,
                    int(payload.get("sort_order") or 0),
                    telegram_icon,
                    description,
                ),
            )
            device_id = int(cur.lastrowid)
            _save_watchdog_roles(device_id, payload)
            _save_watchdog_settings(device_id, payload)
            return device_id
    except Exception as exc:
        message = str(exc)
        if "devices.name" in message:
            raise DeviceError("name", "nama perangkat sudah dipakai") from exc
        if "devices.tuya_id" in message:
            raise DeviceError("tuya_id", "tuya_id sudah dipakai") from exc
        raise


_FIELD_TO_COLUMN = {
    "name": "name",
    "label": "label",
    "telegram_icon": "telegram_icon",
    "description": "description",
    "ip": "ip",
    "local_key": "local_key",
    "version": "version",
    "type": "type",
    "is_active": "is_active",
    "sort_order": "sort_order",
}


def _throw(condition: bool, code: str, message: str) -> None:
    if condition:
        raise DeviceError(code, message)


def _save_watchdog_roles(device_id: int, payload: dict[str, Any]) -> None:
    if "watchdog_role_ids" not in payload:
        return
    ids = payload["watchdog_role_ids"]
    if ids is not None:
        if not isinstance(ids, list) or any(type(role_id) is not int for role_id in ids):
            raise DeviceError("watchdog_role_ids", "Pilih role pemicu watchdog yang valid")
        known = {role["id"] for role in roles_repo.list_all()}
        if not set(ids) <= known:
            raise DeviceError("watchdog_role_ids", "Ada role pemicu watchdog yang tidak ditemukan")
        ids = sorted(set(ids))
    set_setting(device_id, WATCHDOG_ROLE_SETTING, ids)


def _watchdog_number(key: str, value: Any) -> int | float:
    number = float(value)
    if not math.isfinite(number) or number < 0:
        raise ValueError("Must be a finite number of zero or more.")
    if key in ("check_minutes", "max_minutes") and number == 0:
        raise ValueError("Must be greater than zero.")
    if key == "sample_count":
        if number < 1 or not number.is_integer():
            raise ValueError("Must be a whole number of at least one.")
        return int(number)
    return number


def _save_watchdog_settings(device_id: int, payload: dict[str, Any]) -> None:
    if "watchdog_settings" not in payload:
        return
    values = payload["watchdog_settings"]
    if not isinstance(values, dict) or not values.keys() <= WATCHDOG_DEFAULTS.keys():
        raise DeviceError("watchdog_settings", "Unknown or invalid watchdog settings.")
    for key, value in values.items():
        try:
            if type(value) not in (int, float):
                raise ValueError("Must be a number.")
            number = _watchdog_number(key, value)
        except (ValueError, OverflowError) as exc:
            raise DeviceError(f"watchdog_settings.{key}", str(exc)) from exc
        set_setting(device_id, f"watchdog.{key}", number)


def get_watchdog_settings(device_id: int) -> dict[str, int | float]:
    settings = WATCHDOG_DEFAULTS.copy()
    with db.connection() as cur:
        cur.execute(
            "SELECT key, value FROM device_settings WHERE device_id = ? AND key LIKE 'watchdog.%'",
            (device_id,),
        )
        for row in cur.fetchall():
            key = row["key"].removeprefix("watchdog.")
            if key in settings:
                try:
                    settings[key] = _watchdog_number(key, json.loads(row["value"]))
                except (TypeError, ValueError, OverflowError):
                    continue
    return settings


def update(device_id: int, payload: dict[str, Any]) -> None:
    current = get(device_id)
    if current is None:
        raise DeviceError("id", "perangkat tidak ditemukan")

    fields: dict[str, Any] = {}
    for key, column in _FIELD_TO_COLUMN.items():
        if key not in payload:
            continue
        value = payload[key]
        if key == "telegram_icon":
            value = _telegram_icon(value)
        elif key == "description":
            value = _description(value)
        elif key == "is_active":
            value = 1 if value else 0
        elif key == "version":
            value = float(value)
        elif key == "sort_order":
            value = int(value)
        elif key in ("name", "type"):
            value = str(value).strip().lower()
        else:
            value = str(value)
        fields[column] = value

    if "type" in payload:
        _throw(fields["type"] not in dps_module.DEVICE_TYPES, "type", "tipe perangkat tidak dikenal")

    if "dps" in payload:
        try:
            fields["dps"] = json.dumps(dps_module.validate(payload["dps"], current["type"]))
        except ValueError as exc:
            raise DeviceError("dps", str(exc)) from exc

    if "features" in payload:
        features = payload["features"]
        _throw(not isinstance(features, dict), "features", "features harus objek")
        fields["features"] = json.dumps(features)

    if "access_roles" in payload:
        roles = payload["access_roles"]
        _throw(
            not isinstance(roles, list) or not all(isinstance(x, int) for x in roles),
            "access_roles",
            "access_roles harus array id role",
        )
        fields["access_roles"] = json.dumps(sorted(roles))

    if not fields and not {"watchdog_role_ids", "watchdog_settings"}.intersection(payload):
        return

    assignments = [f"{column} = ?" for column in fields]
    assignments.append("updated_at = datetime('now','localtime')")
    values = [*fields.values(), device_id]
    try:
        with db.connection(immediate=True) as cur:
            cur.execute(
                f"UPDATE devices SET {', '.join(assignments)} WHERE id = ?",
                values,
            )
            _save_watchdog_roles(device_id, payload)
            _save_watchdog_settings(device_id, payload)
    except Exception as exc:
        message = str(exc)
        if "devices.name" in message:
            raise DeviceError("name", "nama perangkat sudah dipakai") from exc
        if "devices.tuya_id" in message:
            raise DeviceError("tuya_id", "tuya_id sudah dipakai") from exc
        raise


def delete(device_id: int) -> None:
    with db.connection(immediate=True) as cur:
        cur.execute("DELETE FROM devices WHERE id = ?", (device_id,))


def mark_seen(device_id: int, error: str | None = None) -> None:
    with db.connection(immediate=True) as cur:
        if error:
            cur.execute(
                "UPDATE devices SET last_error = ? WHERE id = ?",
                (error[:500], device_id),
            )
        else:
            cur.execute(
                "UPDATE devices SET last_seen_at = datetime('now','localtime'), last_error = NULL WHERE id = ?",
                (device_id,),
            )


def get_setting(device_id: int, key: str, default: Any = None) -> Any:
    with db.connection() as cur:
        cur.execute("SELECT value FROM device_settings WHERE device_id = ? AND key = ?", (device_id, key))
        row = cur.fetchone()
    if row is None:
        return default
    try:
        return json.loads(row["value"])
    except ValueError:
        return default


def set_setting(device_id: int, key: str, value: Any) -> None:
    with db.connection(immediate=True) as cur:
        cur.execute(
            "INSERT INTO device_settings (device_id, key, value) VALUES (?, ?, ?) "
            "ON CONFLICT(device_id, key) DO UPDATE SET value = excluded.value",
            (device_id, key, json.dumps(value)),
        )
