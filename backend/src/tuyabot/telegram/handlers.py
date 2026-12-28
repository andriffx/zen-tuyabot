"""Telegram command, menu and callback handlers.

Handlers are generic: they resolve devices from the registry, never from a
hardcoded name, so adding a device in the dashboard makes it controllable in
the bot immediately.
"""

from __future__ import annotations

import logging
from datetime import datetime
from html import escape
from typing import Any

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Message, ReplyKeyboardMarkup, Update
from telegram.error import BadRequest
from telegram.ext import ContextTypes

from ..access import bot_auth, rate_limit
from ..devices import controller, registry
from ..infra import state_cache
from ..settings import service as settings_service
from ..storage.repos import audit, bot_messages, logs, telegram_users
from ..storage.repos import roles as roles_repo

logger = logging.getLogger(__name__)

EMOJI = {"plug": "🔌", "bulb": "💡", "switch": "🔘", "sensor": "📡"}


def _device_icon(device: dict) -> str:
    return device.get("telegram_icon") or EMOJI.get(device["type"], "🔌")


def _msg(key: str, **context) -> str:
    """Text for a chat message, editable from the dashboard."""
    return bot_messages.render(key, **context)


def _principal(context: ContextTypes.DEFAULT_TYPE):
    return context.user_data.get("principal")


def _user_id(update: Update) -> int:
    return update.effective_user.id if update.effective_user else 0


def _allowed(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    principal = _principal(context)
    if principal is None:
        return False
    limit = settings_service.get_int("security.login_max_attempts") * 10
    window = settings_service.get_int("security.rate_limit_window_seconds")
    role_limit = None
    if principal.role_id:
        role = roles_repo.get(principal.role_id)
        role_limit = (role or {}).get("rate_limit_per_minute")
    return rate_limit.allow(f"tg:{_user_id(update)}", role_limit or limit, window)


def _main_menu(principal) -> tuple[list[list[str]], dict[str, str | list[dict]]]:
    """Build the visible rows and the actions for the text Telegram sends back."""
    role_id = principal.role_id if principal is not None else None
    device_groups: dict[str, list[dict]] = {}
    for entry in bot_auth.allowed_devices(role_id):
        if not entry["is_active"] or not (entry["access"]["can_on"] or entry["access"]["can_off"]):
            continue
        icon = _device_icon(entry)
        label = entry["label"].strip()
        device_groups.setdefault(f"{icon} {label}".strip(), []).append(entry)

    actions: dict[str, str | list[dict]] = {}

    def button(label: str, action: str | list[dict]) -> str:
        label = label.strip()
        if label.startswith("/"):
            label = f"• {label}"
        text = label
        # Reply buttons have no callback data, so duplicate labels need unique text.
        number = 1
        while text in actions:
            number += 1
            text = f"{label} ({number})"
        actions[text] = action
        return text

    account = button(_msg("menu.account"), "whoami")
    help_button = button(_msg("menu.help"), "help")
    sections = []
    if bot_auth.can(role_id, "monitoring"):
        sections.append([button(_msg("menu.monitoring"), "monitoring")])
    if bot_auth.can(role_id, "manage_users"):
        sections.append([button(_msg("menu.manage"), "users")])

    devices = [button(label, entries) for label, entries in device_groups.items()]
    rows = [devices[index:index + 2] for index in range(0, len(devices), 2)]
    return [*rows, *sections, [account, help_button]], actions


def menu_keyboard(principal) -> ReplyKeyboardMarkup:
    rows, _ = _main_menu(principal)
    return ReplyKeyboardMarkup(rows, resize_keyboard=True, is_persistent=True)


def _deny(principal, action: str, required: str) -> None:
    audit.write(
        "telegram",
        principal.actor_id if principal else None,
        principal.label if principal else None,
        "access.denied",
        target_kind="permission",
        target_id=required,
        result="denied",
        details={"channel": "telegram", "action": action},
    )


def _has(context: ContextTypes.DEFAULT_TYPE, *permissions: str) -> bool:
    principal = _principal(context)
    return principal is not None and all(key in principal.permissions for key in permissions)


_MONITORING_KEYBOARD = InlineKeyboardMarkup([
    [InlineKeyboardButton("📊 Status Perangkat", callback_data="status")],
    [InlineKeyboardButton("📱 Daftar Perangkat", callback_data="devices")],
])
_MANAGE_BACK_BUTTON = InlineKeyboardButton("↩️ Kembali ke manajemen", callback_data="manage:menu")


async def _reply(update: Update, text: str, reply_markup=None, *, menu_message: Message | None = None):
    query = getattr(update, "callback_query", None)
    action = (query.data or "") if query is not None else ""
    edit = None
    if menu_message is not None:
        edit = menu_message.edit_text
    elif action in ("status", "devices"):
        edit = query.edit_message_text
        reply_markup = _MONITORING_KEYBOARD
    elif action.startswith("manage:"):
        edit = query.edit_message_text
        if reply_markup is None:
            reply_markup = InlineKeyboardMarkup([[_MANAGE_BACK_BUTTON]])

    if edit is not None:
        try:
            return await edit(text, reply_markup=reply_markup)
        except BadRequest as exc:
            error = str(exc).lower()
            if error.startswith("message is not modified"):
                return None
            if menu_message is None or error not in ("message to edit not found", "message can't be edited"):
                raise

    if update.effective_message is None:
        return
    return await update.effective_message.reply_text(text, reply_markup=reply_markup)


def _role_name(principal) -> str | None:
    role = roles_repo.get(principal.role_id)
    return role["name"] if role else principal.role_slug


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    context.user_data.pop("manage_add_user", None)
    principal = _principal(context)
    if principal is None:
        user = update.effective_user
        text = _msg("start.public", name=getattr(user, "first_name", None) or "Tamu")
    else:
        text = _msg("start.greeting", name=principal.label, role=_role_name(principal))
    await _reply(update, text, reply_markup=menu_keyboard(principal))


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    lines = [
        _msg("help.header"),
        "",
        "/start — Buka menu utama",
        "/whoami — Lihat akun dan ID Telegram",
        "/help — Tampilkan bantuan",
    ]
    principal = _principal(context)
    if principal is None:
        await _reply(update, "\n".join(lines), reply_markup=menu_keyboard(principal))
        return

    role_id = principal.role_id
    devices = bot_auth.allowed_devices(role_id)
    if devices:
        lines += ["", _msg("help.text"), "/devices — Daftar perangkat", "/status — Lihat status perangkat"]
        if any(entry["access"]["can_on"] for entry in devices):
            lines.append("/on <nama> — Nyalakan perangkat")
        if any(entry["access"]["can_off"] for entry in devices):
            lines.append("/off <nama> — Matikan perangkat")
    else:
        lines += ["", _msg("help.none")]
    if bot_auth.can(role_id, "manage_users"):
        lines += [
            "",
            "Pengguna Telegram",
            "/users — Daftar pengguna",
            "/adduser <telegram_id> <role> — Daftarkan pengguna",
            "/removeuser <telegram_id> — Hapus pengguna",
        ]
    if bot_auth.can(role_id, "view_logs"):
        lines += ["", "/logs — Lihat aktivitas terakhir"]
    await _reply(update, "\n".join(lines), reply_markup=menu_keyboard(principal))


async def whoami(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    principal = _principal(context)
    if principal is None:
        await _reply(update, _msg("deny.public", uid=_user_id(update)), reply_markup=menu_keyboard(principal))
        return
    await _reply(
        update,
        _msg(
            "account.info",
            uid=principal.actor_id,
            name=principal.label,
            role=_role_name(principal),
        ),
        reply_markup=menu_keyboard(principal),
    )


async def devices_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    principal = _principal(context)
    if principal is None:
        _deny(principal, "devices", "monitoring")
        await _reply(update, _msg("deny.role", action="perintah ini"))
        return
    if not _allowed(update, context):
        await _reply(update, _msg("deny.rate_limit"))
        return

    visible = registry.visible_to(principal)
    if not visible:
        await _reply(update, _msg("device.none"))
        return
    header = _msg("devices.header")
    if header in ("📱 *Perangkat*", "📱 Perangkat"):
        header = "📱 List Perangkat"
    lines = [header, ""]
    for device in visible:
        icon = _device_icon(device)
        lines.append(f"{icon} {device['label']} ({device['type']})")
    await _reply(update, "\n".join(lines))


async def status_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    principal = _principal(context)
    if principal is None:
        _deny(principal, "status", "monitoring")
        await _reply(update, _msg("deny.role", action="perintah ini"))
        return
    if not _allowed(update, context):
        await _reply(update, _msg("deny.rate_limit"))
        return

    header = _msg("status.header")
    if header == "📊 *Status*":
        header = "📊 Status Perangkat"
    lines = [header, ""]
    for device in registry.visible_to(principal):
        result = await state_cache.get_status(device)
        if result.get("success"):
            state = "🟢 NYALA" if result.get("switch_on") else "🔴 MATI"
            power = result.get("power_w")
            suffix = f" ({power:.1f}W)" if isinstance(power, (int, float)) else ""
            lines.append(f"{_device_icon(device)} {device['label']}: {state}{suffix}")
        else:
            lines.append(_msg("notify.device_offline", device=device["label"]))
    await _reply(update, "\n".join(lines).rstrip())


async def _toggle(update: Update, context: ContextTypes.DEFAULT_TYPE, on: bool) -> None:
    principal = _principal(context)
    # There is no role-wide control permission: the right is per device and per
    # action, so /on and /off are decided separately below.
    if principal is None:
        _deny(principal, "control", "monitoring")
        await _reply(update, _msg("deny.role", action="mengontrol perangkat"))
        return
    if not _allowed(update, context):
        await _reply(update, _msg("deny.rate_limit"))
        return

    args = context.args or []
    if not args:
        await _reply(update, _msg("help.control_format", action="on/off"))
        return

    device = registry.get_by_name(args[0])
    if device is None:
        await _reply(update, _msg("device.not_found", name=args[0]))
        return
    if not registry.can_view(principal, device):
        await _reply(update, _msg("device.not_found", name=args[0]))
        return
    if not registry.can_control(principal, device, "on" if on else "off"):
        # The device exists and is visible, but this role may not send that
        # command. Saying "not found" here would hide why nothing happened.
        action = "menyalakan" if on else "mematikan"
        _deny(principal, action, "control")
        await _reply(update, _msg("deny.device", device=args[0]))
        return

    from ..devices import service as device_service
    from . import watchdog as watchdog_module

    actor_label = principal.label
    if not actor_label or actor_label == str(principal.actor_id):
        actor_label = getattr(update.effective_user, "full_name", None)

    menu_message = update.effective_message if getattr(update, "callback_query", None) is not None else None
    controls = menu_message.reply_markup if menu_message is not None else None
    pending_message = await _reply(update, _msg("control.pending", device=device["label"]), menu_message=menu_message)
    if pending_message is None:
        pending_message = menu_message
    watchdog_cancelled = False
    async with device_service.control_lock(device["id"]):
        result = await device_service.run_tuya(controller.controller.set_switch, device, on)
        if result.get("no_op"):
            watchdog_cancelled = watchdog_module.handle_unchanged_control(device, on, principal, actor_label)
            state_cache.cache.invalidate(device["name"])
        else:
            if result.get("success"):
                # The ACK only says the frame was accepted. Read the DP back, as the web
                # path does, or the bot claims success for a switch that did not move.
                verified = await device_service.run_tuya(controller.controller.switch_state, device)
                if verified is not None and verified is not on:
                    result = {
                        "success": False,
                        "message": (
                            f"saklar tidak berubah (diharapkan {'nyala' if on else 'mati'}). "
                            "Periksa pemetaan DP switch."
                        ),
                    }

            if result.get("success"):
                state_cache.cache.invalidate(device["name"])
                await state_cache.get_status(device, force=True)
                watchdog_module.sync_after_control(
                    watchdog_module.watchdog,
                    device,
                    on,
                    principal.role_id,
                    user_id=principal.actor_id,
                    user_name=principal.label,
                    actor_kind=principal.actor_kind,
                )

    if result.get("no_op"):
        if watchdog_cancelled:
            text = f"✅ {device['label']} tetap menyala dan watchdog dihentikan."
        else:
            text = f"ℹ️ {device['label']} sudah {'menyala' if on else 'mati'}."
        await _reply(update, text, menu_message=pending_message)
        return

    logs.log_activity(
        device_id=device["id"],
        user_id=principal.actor_id,
        actor="bot",
        actor_label=actor_label,
        action="turn_on" if on else "turn_off",
        status="success" if result.get("success") else "failed",
        message=str(result.get("message", "")),
    )
    if result.get("success"):
        key = "control.ok_on" if on else "control.ok_off"
        text = _msg(key, device=device["label"])
    else:
        # The controller says whether the device was unreachable; guessing from
        # the message text mislabels a DP error as a network one and vice versa.
        key = "control.offline" if result.get("unreachable") else "control.fail"
        text = _msg(
            key,
            action="menyalakan" if on else "mematikan",
            device=device["label"],
            message=result.get("message", "perangkat tidak merespons"),
        )
    await _reply(update, text, reply_markup=None if result.get("success") else controls, menu_message=pending_message)

    from .manager import manager
    recipients = telegram_users.notification_recipients(
        include_selected=watchdog_module.watchdog.should_arm(device, principal.role_id), exclude=principal.actor_id,
    )
    if recipients:
        action = "🟢 NYALA" if on else "🔴 MATI"
        if result.get("success"):
            status = "✅ Berhasil dinyalakan" if on else "✅ Berhasil dimatikan"
        else:
            status = "❌ Gagal menyalakan" if on else "❌ Gagal mematikan"
            detail = "Perangkat tidak dapat dijangkau." if result.get("unreachable") else "Periksa status perangkat sebelum mencoba lagi."
            status += f"\n💬 <b>Detail</b> {detail}"

        name = escape(actor_label or str(principal.actor_id))
        username = getattr(update.effective_user, "username", None)
        if username:
            name += f" (@{escape(username)})"
        timestamp = datetime.now().astimezone().strftime("%d/%m/%Y %H:%M:%S %Z")
        text = (
            "🚨 <b>Notifikasi Kontrol Perangkat</b>\n\n"
            f"👤 <b>Pengguna</b> {name}\n"
            f"🆔 <b>ID Telegram</b> <code>{principal.actor_id}</code>\n"
            f"🏷️ <b>Role</b> {escape(_role_name(principal) or 'Publik')}\n\n"
            f"🔧 <b>Aksi</b> {escape(_device_icon(device))} {escape(device['label'])} → {action}\n"
            f"⏰ <b>Waktu</b> <code>{timestamp}</code>\n"
            f"📌 <b>Status</b> {status}"
        )
        for chat_id in recipients:
            await manager.send(chat_id, text, parse_mode="HTML")


async def on_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await _toggle(update, context, True)


async def off_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await _toggle(update, context, False)


async def users_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    principal = _principal(context)
    if principal is None or not _has(context, "manage_users"):
        _deny(principal, "users", "manage_users")
        await _reply(update, _msg("deny.role", action="perintah ini"))
        return
    rows = telegram_users.list_all()
    if not rows:
        await _reply(update, _msg("users.empty"))
        return
    lines = [_msg("users.header")]
    for row in rows:
        lines.append(
            _msg(
                "users.row",
                id=row["telegram_id"],
                label=row.get("label") or "-",
                role=row["role_slug"],
                active="" if row["is_active"] else " (nonaktif)",
            )
        )
    await _reply(update, "\n".join(lines))


async def adduser_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    principal = _principal(context)
    if principal is None or not _has(context, "manage_users"):
        _deny(principal, "adduser", "manage_users")
        await _reply(update, _msg("deny.role", action="perintah ini"))
        return

    args = context.args or []
    if len(args) < 2 or not args[0].lstrip("-").isdigit():
        await _reply(update, _msg("users.adduser_format"))
        return

    target_id = int(args[0])
    if not 0 < target_id <= 2**63 - 1:
        await _reply(update, _msg("users.adduser_format"))
        return
    role = roles_repo.get_by_slug(args[1].lower())
    if role is None:
        available = ", ".join(r["slug"] for r in roles_repo.list_all())
        await _reply(update, _msg("users.role_unknown", available=available))
        return
    if not guards_can_grant(principal, role):
        _deny(principal, "adduser", "manage_users")
        await _reply(update, _msg("users.subset_denied"))
        return

    previous = telegram_users.get(target_id)
    if previous and not guards_can_grant(principal, roles_repo.get(previous["role_id"]) or {}):
        await _reply(update, _msg("users.subset_denied"))
        return
    telegram_users.upsert(
        target_id,
        role["id"],
        label=args[2] if len(args) > 2 else None,
        created_by_telegram_id=principal.actor_id,
    )
    audit.write(
        "telegram",
        principal.actor_id,
        principal.label,
        "telegram_users.create",
        target_kind="telegram_user",
        target_id=target_id,
        details={"role_id": role["id"], "role_slug": role["slug"]},
    )
    await _reply(update, f"✅ `{target_id}` terdaftar dengan role *{role['slug']}*.")
    if previous is None or (previous["is_active"] and previous["role_id"] != role["id"]):
        from .manager import manager

        await manager.refresh_user_menu(target_id)


def guards_can_grant(actor, role) -> bool:
    from .guards import can_grant

    return can_grant(actor, role)


async def removeuser_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    principal = _principal(context)
    if principal is None or not _has(context, "manage_users"):
        _deny(principal, "removeuser", "manage_users")
        await _reply(update, _msg("deny.role", action="perintah ini"))
        return

    args = context.args or []
    if not args or not args[0].lstrip("-").isdigit():
        await _reply(update, _msg("users.removeuser_format"))
        return

    target_id = int(args[0])
    record = telegram_users.get(target_id)
    if record is None:
        await _reply(update, _msg("users.not_found"))
        return
    if not guards_can_grant(principal, roles_repo.get(record["role_id"]) or {}):
        await _reply(update, "Tidak boleh menghapus user dengan izin melebihi izin Anda.")
        return

    telegram_users.delete(target_id)
    audit.write(
        "telegram",
        principal.actor_id,
        principal.label,
        "telegram_users.delete",
        target_kind="telegram_user",
        target_id=target_id,
    )
    await _reply(update, f"🗑️ `{target_id}` dihapus.")
    if record["is_active"]:
        from .manager import manager

        await manager.refresh_user_menu(target_id)


def _telegram_superadmin(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    principal = _principal(context)
    return (
        principal is not None and principal.role_slug == "superadmin"
        and principal.actor_id == _user_id(update)
        and getattr(getattr(update, "effective_chat", None), "type", None) == "private"
    )


async def _manage_users(
    update: Update, context: ContextTypes.DEFAULT_TYPE, data: str, *, menu_message: Message | None = None,
) -> None:
    if not _telegram_superadmin(update, context):
        await _reply(update, "Menu ini hanya untuk Superadmin di chat pribadi.")
        return

    _, action, *args = data.split(":")
    principal = _principal(context)
    rows = []

    def button(label: str, callback: str) -> InlineKeyboardButton:
        return InlineKeyboardButton(label, callback_data=f"manage:{callback}")

    def page(entries: list[dict], offset: int, callback: str) -> tuple[list[dict], list[InlineKeyboardButton]]:
        offset = max(0, offset)
        items = entries[offset:offset + 8]
        nav = []
        if offset:
            nav.append(button("⬅️", f"{callback}:{max(0, offset - 8)}"))
        if offset + 8 < len(entries):
            nav.append(button("➡️", f"{callback}:{offset + 8}"))
        return items, nav

    if action == "menu":
        text = "👑 Manajemen Tuyabot"
        rows = [
            [button("👥 Daftar pengguna", "list:0")],
            [button("➕ Tambah pengguna", "add")],
            [button("🔔 Penerima notifikasi", "recipients:0")],
        ]
    elif action == "add":
        text = "Kirim ID Telegram pengguna. Pengguna bisa melihat ID-nya lewat /whoami."
    elif action in ("list", "recipients"):
        offset = int(args[0])
        items, nav = page(telegram_users.list_all(), offset, action)
        text = (
            "🔔 Penerima notifikasi\nSuperadmin menerima notifikasi otomatis. Pilih pengguna untuk mengatur salinan tambahan."
            if action == "recipients" else "👥 Pilih pengguna Telegram"
        )
        for record in items:
            uid = record["telegram_id"]
            name = (record["label"] or str(uid))[:35]
            recipient = record["receive_notifications"] or record["role_slug"] == "superadmin"
            mark = "🔔" if recipient and record["is_active"] else "🔕"
            label = f"{mark} {name}" if action == "recipients" else f"👤 {name} · {record['role_name'][:20]}"
            rows.append([button(label, f"profile:{uid}")])
        if nav:
            rows.append(nav)
        if not items:
            text += "\nBelum ada pengguna di halaman ini."
    else:
        uid = int(args[0])
        if not 0 < uid <= 2**63 - 1:
            await _reply(update, "ID Telegram tidak valid.", menu_message=menu_message)
            return
        record = telegram_users.get(uid)
        if action == "roles":
            offset = int(args[1])
            items, nav = page(
                [role for role in roles_repo.list_all() if guards_can_grant(principal, role)], offset, f"roles:{uid}"
            )
            text = f"Pilih role untuk ID Telegram {uid}."
            operation = "grant" if record else "register"
            rows = [[button(f"🛡️ {role['name'][:50]}", f"{operation}:{uid}:{role['id']}")] for role in items]
            if nav:
                rows.append(nav)
        elif action in ("grant", "register"):
            role = roles_repo.get(int(args[1]))
            if role is None or uid == principal.actor_id:
                await _reply(update, "Role tidak bisa diubah.")
                return
            if (action == "grant") != (record is not None):
                await _reply(update, "Data pengguna sudah berubah. Buka menu manajemen lagi.")
                return
            context.args = [str(uid), role["slug"]]
            await adduser_command(update, context)
            return
            return
        elif record is None:
            text = _msg("users.not_found")
        elif action == "delete" and uid != principal.actor_id:
            context.args = [str(uid)]
            await removeuser_command(update, context)
            return
            return
        elif action == "confirm" and uid != principal.actor_id:
            text = f"Hapus pengguna Telegram {uid}?"
            rows.append([button("🗑️ Ya, hapus", f"delete:{uid}"), button("❌ Batal", f"profile:{uid}")])
        else:
            if action == "notify" and record["role_slug"] != "superadmin":
                telegram_users.set_receive_notifications(uid, args[1] == "1")
                event = {"receive_notifications": args[1] == "1"}
            elif action == "active" and uid != principal.actor_id:
                telegram_users.set_active(uid, args[1] == "1")
                event = {"is_active": args[1] == "1"}
            else:
                event = None
            if event:
                audit.write("telegram", principal.actor_id, principal.label, "telegram_users.update",
                            target_kind="telegram_user", target_id=uid, details=event)
                record.update(event)
                if "is_active" in event:
                    from .manager import manager

                    await manager.refresh_user_menu(uid)
            active = bool(record["is_active"])
            receiving = bool(record["receive_notifications"])
            automatic = record["role_slug"] == "superadmin"
            notice = "Otomatis" if automatic else ("Aktif" if receiving else "Nonaktif")
            text = (
                f"{record['label'] or uid}\nID Telegram: {uid}\nPeran: {record['role_name']}\n"
                f"Akun: {'Aktif' if active else 'Nonaktif'}\nNotifikasi: {notice}"
            )
            if not automatic:
                label = "🔕 Matikan notifikasi" if receiving else "🔔 Aktifkan notifikasi"
                rows.append([button(label, f"notify:{uid}:{int(not receiving)}")])
            if uid != principal.actor_id:
                label = "⏸️ Nonaktifkan" if active else "▶️ Aktifkan"
                rows += [
                    [button("🛡️ Ubah role", f"roles:{uid}:0"), button(label, f"active:{uid}:{int(not active)}")],
                    [button("🗑️ Hapus pengguna", f"confirm:{uid}")],
                ]
    if action != "menu":
        rows.append([_MANAGE_BACK_BUTTON])
    rendered = await _reply(update, text, reply_markup=InlineKeyboardMarkup(rows), menu_message=menu_message)
    if action == "add":
        context.user_data["manage_add_user"] = (
            rendered if isinstance(rendered, Message) else menu_message or update.effective_message
        )


async def logs_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    principal = _principal(context)
    if principal is None or not _has(context, "view_logs"):
        _deny(principal, "logs", "view_logs")
        await _reply(update, _msg("deny.role", action="perintah ini"))
        return
    rows = logs.recent_activities(limit=10)
    if not rows:
        await _reply(update, _msg("logs.empty"))
        return
    lines = [_msg("logs.header")]
    for row in rows:
        action = "Watchdog dihentikan" if row["action"] == "watchdog_cancelled" else row["action"]
        lines.append(
            f"{row['created_at']} — {row.get('device_label') or '-'} — {action} — {row['status']}"
        )
    await _reply(update, "\n".join(lines))


CALLBACK_COMMANDS = {
    "whoami": whoami,
    "help": help_command,
    "devices": devices_command,
    "status": status_command,
    "users": users_command,
}


async def menu_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    if message is None or not message.text:
        return
    _, actions = _main_menu(_principal(context))
    action = actions.get(message.text)
    pending_add = context.user_data.pop("manage_add_user", None)
    if action is None and pending_add is not None and _telegram_superadmin(update, context):
        value = message.text.strip()
        if value.isascii() and value.isdecimal() and len(value) <= 19 and 0 < int(value) <= 2**63 - 1:
            await _manage_users(update, context, f"manage:roles:{int(value)}:0", menu_message=pending_add)
        else:
            await _manage_users(update, context, "manage:add", menu_message=pending_add)
        return
    if isinstance(action, list):
        rows = []
        descriptions = []
        for device in action:
            name = device["name"]
            suffix = f" · {name}" if len(action) > 1 else ""
            if description := device.get("description"):
                descriptions.append(f"{name}: {description}" if suffix else description)
            rows.append([
                InlineKeyboardButton(f"{_msg(key)}{suffix}", callback_data=f"{operation}:{name}")
                for operation, key in (("on", "btn.turn_on"), ("off", "btn.turn_off"))
                if device["access"][f"can_{operation}"]
            ])
        detail = "\n\n".join(descriptions) or "Pilih tombol di bawah untuk mengontrol perangkat ini."
        text = f"{message.text}\n\n{detail}"
        if len(text) > 4096:
            text = text[:4095] + "…"
        await _reply(update, text, reply_markup=InlineKeyboardMarkup(rows))
    elif action == "monitoring":
        await _reply(update, _msg("menu.monitoring"), reply_markup=_MONITORING_KEYBOARD)
    elif action == "users" and _telegram_superadmin(update, context):
        await _manage_users(update, context, "manage:menu")
    elif action in CALLBACK_COMMANDS:
        await CALLBACK_COMMANDS[action](update, context)


async def callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if query is None:
        return
    await query.answer()
    data = query.data or ""

    if data.startswith("manage:"):
        context.user_data.pop("manage_add_user", None)
        try:
            await _manage_users(update, context, data)
        except (ValueError, IndexError, OverflowError):
            await _reply(update, "Tombol ini tidak valid. Buka menu Manajemen Tuyabot lagi.")
        return

    if data in CALLBACK_COMMANDS:
        await CALLBACK_COMMANDS[data](update, context)
        return

    # on:<name> / off:<name> — the per-device buttons.
    for prefix, flag in (("on:", True), ("off:", False)):
        if data.startswith(prefix):
            context.args = [data[len(prefix):]]
            await _toggle(update, context, flag)
            return


def register(application) -> None:
    """Attach every handler to an Application."""
    from telegram.ext import CallbackQueryHandler, CommandHandler, MessageHandler, filters

    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(CommandHandler("whoami", whoami))
    application.add_handler(CommandHandler("devices", devices_command))
    application.add_handler(CommandHandler("status", status_command))
    application.add_handler(CommandHandler("on", on_command))
    application.add_handler(CommandHandler("off", off_command))
    application.add_handler(CommandHandler("users", users_command))
    application.add_handler(CommandHandler("adduser", adduser_command))
    application.add_handler(CommandHandler("removeuser", removeuser_command))
    application.add_handler(CommandHandler("logs", logs_command))
    application.add_handler(CallbackQueryHandler(callback))
    application.add_handler(MessageHandler(filters.UpdateType.MESSAGE & filters.TEXT & ~filters.COMMAND, menu_text))


def _unused(_: Any) -> None:  # pragma: no cover - keeps typing honest
    return None
