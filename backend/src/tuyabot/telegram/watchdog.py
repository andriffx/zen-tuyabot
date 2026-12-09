"""Per-device auto-off watchdog.

Armed when a device with `features.watchdog` is switched on by a selected role.
Devices using the default policy arm it for actors without switch-off access.
While armed it samples power and switches the device off when idle or over
the maximum duration.

Scheduled maintenance keeps auto-off running. A database restore prevents new
watchdog jobs from being armed.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime
from typing import TYPE_CHECKING, Any

from ..devices import controller, service
from ..devices import dps as dps_module
from ..infra import state_cache
from ..storage.repos import audit, logs
from ..storage.repos import devices as devices_repo

if TYPE_CHECKING:
    from ..web.deps import Principal

logger = logging.getLogger(__name__)

class Watchdog:
    def __init__(self) -> None:
        self._tasks: dict[int, asyncio.Task] = {}
        self._state: dict[int, dict[str, Any]] = {}

    def should_arm(self, device: dict[str, Any], role_id: int | None) -> bool:
        """Use the selected roles when the device has a custom policy."""
        if not dps_module.has_feature(device, "watchdog"):
            return False
        if role_id is None:
            return False
        selected = device.get("watchdog_role_ids")
        if selected is not None:
            return role_id in selected
        # Reuse the same function the control paths use, so the two can never
        # disagree: it already accounts for manage_devices and for the
        # per-device row.
        from ..devices import registry

        return not registry.can_control(_RolePrincipal(role_id), device, "off")

    def arm(self, device: dict[str, Any], *, user_id: int | None = None,
            user_name: str | None = None, actor_kind: str | None = None) -> None:
        from ..maintenance import service as maintenance_service

        maintenance = maintenance_service.active()
        if maintenance is not None and maintenance_service.is_restoring(maintenance):
            logger.info("[WATCHDOG] restore database aktif; tidak mengarm %s", device["name"])
            return
        self.cancel(device["id"])
        task = asyncio.create_task(self._loop(device), name=f"watchdog:{device['name']}")
        self._tasks[device["id"]] = task
        # Remember the person to notify: the auto-off message is addressed to
        # whoever switched it on, and an admin copy mentions them.
        self._state[device["id"]] = {
            "running": True,
            "device": device["name"],
            "user_id": user_id,
            "user_name": user_name,
            # Only a Telegram id is a chat. Web and API key ids are row ids in
            # other tables and must never be used as a send target.
            "actor_kind": actor_kind,
        }

    def cancel(self, device_id: int) -> bool:
        task = self._tasks.pop(device_id, None)
        self._state.pop(device_id, None)
        if task is not None and not task.done():
            task.cancel()
            return True
        return False

    def cancel_all(self) -> None:
        for device_id in list(self._tasks):
            self.cancel(device_id)

    def status(self) -> dict[int, dict[str, Any]]:
        return dict(self._state)

    async def _loop(self, device: dict[str, Any]) -> None:
        try:
            settings = devices_repo.get_watchdog_settings(device["id"])
            elapsed = 0.0
            while True:
                check_minutes = settings["check_minutes"]
                await asyncio.sleep(check_minutes * 60)
                elapsed += check_minutes
                settings = devices_repo.get_watchdog_settings(device["id"])
                max_minutes = settings["max_minutes"]
                idle_watt = settings["idle_watt"]
                sample_count = int(settings["sample_count"])
                delay = settings["sample_delay_seconds"]

                status = await state_cache.get_status(device, force=True)
                if not status.get("success"):
                    continue
                if not status.get("switch_on"):
                    return  # already off; nothing to watch

                if elapsed >= max_minutes:
                    await self._switch_off(
                        device, "max_time", f"melewati batas {max_minutes:.0f} menit",
                        minutes=max_minutes, power=0.0,
                    )
                    return

                samples = []
                for index in range(sample_count):
                    reading = await state_cache.get_status(device, force=True)
                    if reading.get("success") and isinstance(reading.get("power_w"), (int, float)):
                        samples.append(float(reading["power_w"]))
                    if index + 1 < sample_count:
                        await asyncio.sleep(max(0.01, delay))

                if samples and max(samples) < idle_watt:
                    await self._switch_off(
                        device, "idle", f"idle di bawah {idle_watt:.0f}W",
                        minutes=max_minutes, power=max(samples),
                    )
                    return
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("[WATCHDOG] loop gagal untuk %s", device["name"])
        finally:
            if self._tasks.get(device["id"]) is asyncio.current_task():
                self._tasks.pop(device["id"])
                self._state.pop(device["id"], None)

    async def _switch_off(
        self,
        device: dict[str, Any],
        kind: str,
        reason: str,
        *,
        minutes: float = 0.0,
        power: float = 0.0,
    ) -> None:
        async with service.control_lock(device["id"]):
            result = await service.run_tuya(controller.controller.set_switch, device, False)
            state_cache.cache.invalidate(device["name"])
        if result.get("no_op"):
            return

        logs.log_activity(
            device_id=device["id"],
            user_id=None,
            actor="system",
            actor_label="Watchdog",
            action="watchdog_off",
            status="success" if result.get("success") else "failed",
            message=reason,
        )
        audit.write(
            "system",
            None,
            "watchdog",
            "device.watchdog_off",
            target_kind="device",
            target_id=device["id"],
            details={"reason": reason, "success": bool(result.get("success"))},
        )
        logger.warning("[WATCHDOG] %s dimatikan otomatis: %s", device["name"], reason)
        await self._notify(device, kind, reason, bool(result.get("success")), minutes, power)

    async def _notify(
        self,
        device: dict[str, Any],
        kind: str,
        reason: str,
        ok: bool,
        minutes: float,
        power: float,
    ) -> None:
        """Tell the user who switched it on, and the admins, what happened.

        Text comes from bot_messages so an operator can rewrite it. A failed
        switch-off is not announced as done: the message would be a lie.
        """
        from ..storage.repos import bot_messages, telegram_users
        from .manager import manager

        state = self._state.get(device["id"], {})
        # Only a Telegram actor has a chat to notify. A web or API-key id would
        # address an unrelated account.
        user_id = state.get("user_id") if state.get("actor_kind") == "telegram" else None
        reason_key = "notify.watchdog_off_idle" if kind == "idle" else "notify.watchdog_off_user"
        context = {
            "device": device["label"],
            "minutes": int(minutes),
            "power": power,
            "reason": reason if ok else f"{reason} (perintah gagal)",
        }
        if not ok:
            # The user template says "dinonaktifkan secara otomatis"; that would
            # be a lie when the switch-off failed, so say so instead.
            context["outcome"] = "gagal dimatikan otomatis"
            reason_key = "notify.watchdog_failed"

        if user_id:
            await manager.send(user_id, bot_messages.render(reason_key, **context))

        admin_text = bot_messages.render(
            "notify.watchdog_off_admin",
            device=device["label"],
            user_name=state.get("user_name") or "tidak diketahui",
            user_id=user_id or "-",
            reason=context["reason"],
            timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        )
        for chat_id in telegram_users.notification_recipients(include_selected=True, exclude=user_id):
            await manager.send(chat_id, admin_text)


def handle_unchanged_control(
    device: dict[str, Any], on: bool, principal: Principal, actor_label: str | None,
) -> bool:
    """Return whether a Superadmin took over a running auto-off timer."""
    device_id = device["id"]
    if not on:
        watchdog.cancel(device_id)
        return False
    if principal.role_slug != "superadmin" or watchdog.should_arm(device, principal.role_id):
        return False
    if not watchdog.cancel(device_id):
        return False

    logs.log_activity(
        device_id=device_id,
        user_id=principal.actor_id,
        actor={"web": "ui", "telegram": "bot"}.get(principal.actor_kind, principal.actor_kind),
        actor_label=actor_label,
        action="watchdog_cancelled",
        status="success",
    )
    return True


def sync_after_control(
    dog: Watchdog,
    device: dict[str, Any],
    on: bool,
    role_id: int | None,
    *,
    user_id: int | None = None,
    user_name: str | None = None,
    actor_kind: str | None = None,
) -> None:
    """Keep the watchdog in step with a switch command that just succeeded.

    An off command always cancels: the pump is off, so there is nothing left to
    auto-off, and a stale task would fire later for no reason. An on command
    follows the device's trigger policy and cancels the previous timer if the
    current actor does not trigger it.
    """
    if not on:
        dog.cancel(device["id"])
    elif dog.should_arm(device, role_id):
        dog.arm(device, user_id=user_id, user_name=user_name, actor_kind=actor_kind)
    else:
        dog.cancel(device["id"])


class _RolePrincipal:
    """Minimal principal for a permission check that needs only a role."""

    def __init__(self, role_id: int) -> None:
        self.role_id = role_id


watchdog = Watchdog()
