"""Handler behaviour with a fake Telegram update; no network."""

import pytest

from tuyabot.devices import controller as controller_module
from tuyabot.devices import registry
from tuyabot.storage.repos import devices as devices_repo
from tuyabot.storage.repos import logs, roles, telegram_users
from tuyabot.telegram import guards, handlers


class FakeMessage:
    def __init__(self) -> None:
        self.sent: list[str] = []

    async def reply_text(self, text, **kwargs):
        self.sent.append(text)


class FakeUser:
    def __init__(self, user_id: int) -> None:
        self.id = user_id


class FakeUpdate:
    def __init__(self, user_id: int) -> None:
        self.effective_user = FakeUser(user_id)
        self.effective_message = FakeMessage()


class FakeContext:
    def __init__(self, telegram_id: int, args: list[str] | None = None) -> None:
        self.user_data = {"principal": guards.resolve(telegram_id)}
        self.args = args or []


def _role(slug: str) -> int:
    return roles.get_by_slug(slug)["id"]


@pytest.fixture()
def device(ready_db):
    device_id = devices_repo.create(
        {"name": "pompa", "label": "Pompa", "tuya_id": "d1", "local_key": "k", "type": "plug"}
    )
    registry.reload()
    yield device_id
    registry.reset_cache()


def grant(slug: str, device_id: int, *, view=True, on=True, off=True) -> None:
    """Give a role access to a device. Access is per role and per device now."""
    from tuyabot.storage.repos import role_devices

    role_id = roles.get_by_slug(slug)["id"]
    role_devices.set_for_role(role_id, [
        {"device_id": device_id, "can_view": view, "can_on": on, "can_off": off}
    ])


@pytest.fixture()
def fake_switch(monkeypatch):
    state = {"on": False, "calls": 0}

    def set_switch(device, on):
        state["calls"] += 1
        state["on"] = on
        return {"success": True}

    async def status(device, force=False):
        return {"success": True, "switch_on": state["on"], "power_w": 5.0}

    def switch_state(device):
        # The bot verifies the DP after a control command, as the web path does.
        return state["on"]

    monkeypatch.setattr(controller_module.controller, "set_switch", set_switch)
    monkeypatch.setattr(controller_module.controller, "switch_state", switch_state)
    monkeypatch.setattr("tuyabot.infra.state_cache.get_status", status)
    return state


def test_unregistered_user_only_gets_public_commands(ready_db):
    update = FakeUpdate(1000)
    context = FakeContext(1000)
    assert context.user_data["principal"] is None

    import asyncio

    asyncio.run(handlers.devices_command(update, context))
    assert "akses terbatas" in update.effective_message.sent[0].lower()


def test_registered_operator_can_toggle_device(device, fake_switch):
    grant("operator", device)
    telegram_users.upsert(2001, _role("operator"))
    update = FakeUpdate(2001)
    update.effective_user.full_name = "Andri Telegram"
    context = FakeContext(2001, ["pompa"])

    import asyncio

    asyncio.run(handlers.on_command(update, context))
    assert fake_switch["calls"] == 1
    assert fake_switch["on"] is True
    assert "dinyalakan" in update.effective_message.sent[-1]
    telegram_users.delete(2001)
    row = logs.recent_activities()[0]
    assert row["actor"] == "bot"
    assert row["actor_label"] == "Andri Telegram"


@pytest.mark.parametrize(("source", "action", "outcome", "final_text"), [
    ("command", "off", "success", "berhasil dimatikan"),
    ("button", "on", "success", "berhasil dinyalakan"),
    ("button", "off", "success", "berhasil dimatikan"),
    ("button", "on", "no_op", "sudah menyala"),
    ("button", "on", "failure", "Gagal menyalakan"),
    ("stale_button", "on", "success", "berhasil dinyalakan"),
])
async def test_control_updates_the_pending_message(device, fake_switch, monkeypatch, source, action, outcome, final_text):
    from types import SimpleNamespace
    from unittest.mock import AsyncMock, call

    from telegram.error import BadRequest

    grant("operator", device)
    telegram_users.upsert(2001, _role("operator"))
    if outcome != "success":
        result = {"success": True, "no_op": True} if outcome == "no_op" else {"success": False, "message": "DP error"}
        monkeypatch.setattr(controller_module.controller, "set_switch", lambda *args: result)

    update = FakeUpdate(2001)
    pending = SimpleNamespace(edit_text=AsyncMock())
    message = update.effective_message
    message.reply_text = AsyncMock(return_value=pending)
    fake_switch["on"] = action == "off"
    if source == "command":
        await handlers.off_command(update, FakeContext(2001, ["pompa"]))
        pending.edit_text.assert_awaited_once()
        assert final_text in pending.edit_text.await_args.args[0]
    else:
        markup = object()
        message.reply_markup = markup
        message.edit_text = AsyncMock(return_value=message)
        if source == "stale_button":
            message.edit_text.side_effect = BadRequest("Message can't be edited")
        update.callback_query = SimpleNamespace(data=f"{action}:pompa", answer=AsyncMock())
        await handlers.callback(update, FakeContext(2001))

        update.callback_query.answer.assert_awaited_once()
        assert message.edit_text.await_args_list[0] == call("⏳ Mengirim perintah…", reply_markup=None)
        final_edit = pending.edit_text if source == "stale_button" else message.edit_text
        assert final_text in final_edit.await_args.args[0]
        assert final_edit.await_args.kwargs == {"reply_markup": markup if outcome == "failure" else None}
        if source == "button":
            assert message.edit_text.await_count == 2
            message.reply_text.assert_not_awaited()
            return

    message.reply_text.assert_awaited_once_with("⏳ Mengirim perintah…", reply_markup=None)


def test_already_on_does_not_restart_watchdog_or_notify_users(device, monkeypatch):
    import asyncio
    from unittest.mock import AsyncMock, Mock

    grant("operator", device)
    telegram_users.upsert(2001, _role("operator"))
    monkeypatch.setattr(
        controller_module.controller, "set_switch", Mock(return_value={"success": True, "no_op": True})
    )
    sync = Mock()
    send = AsyncMock()
    monkeypatch.setattr("tuyabot.telegram.watchdog.sync_after_control", sync)
    monkeypatch.setattr("tuyabot.telegram.manager.manager.send", send)
    update = FakeUpdate(2001)

    asyncio.run(handlers.on_command(update, FakeContext(2001, ["pompa"])))

    assert "sudah menyala" in update.effective_message.sent[-1]
    assert logs.recent_activities() == []
    sync.assert_not_called()
    send.assert_not_awaited()


@pytest.mark.parametrize(("web_role", "telegram_role", "first_channel", "takeover"), [
    ("superadmin", "operator", "web", False),
    ("admin", "operator", "web", False),
    ("superadmin", "operator", "telegram", True),
    ("operator", "superadmin", "web", True),
    ("admin", "operator", "telegram", False),
    ("operator", "operator", "telegram", False),
])
def test_overlapping_on_only_allows_superadmin_to_stop_watchdog(
    device, monkeypatch, web_role, telegram_role, first_channel, takeover,
):
    import asyncio
    from unittest.mock import AsyncMock

    from tuyabot.devices import service
    from tuyabot.telegram import watchdog as watchdog_module
    from tuyabot.web.deps import Principal
    from tuyabot.web.routes import devices as web_devices

    operator = _role("operator")
    grant("operator", device)
    telegram_users.upsert(2001, _role(telegram_role))
    devices_repo.update(device, {"features": {"watchdog": True}, "watchdog_role_ids": [operator]})
    registry.reload()
    actor = Principal("web", 1, web_role.title(), _role(web_role), web_role)
    update = FakeUpdate(2001)
    writes = 0
    relay_on = False
    first_write = asyncio.Event()
    settled = asyncio.Event()

    async def run_tuya(fn, target, *args):
        nonlocal writes
        if fn == controller_module.controller.set_switch:
            assert args == (True,)
            if relay_on:
                return {"success": True, "no_op": True}
            writes += 1
            first_write.set()
            return {"success": True}
        assert fn == controller_module.controller.switch_state
        await settled.wait()
        return relay_on

    dog = watchdog_module.Watchdog()
    monkeypatch.setattr(service, "run_tuya", run_tuya)
    monkeypatch.setattr(web_devices, "CONTROL_VERIFY_DELAY", 0)
    monkeypatch.setattr("tuyabot.infra.state_cache.get_status", AsyncMock())
    monkeypatch.setattr(watchdog_module, "watchdog", dog)
    monkeypatch.setattr("tuyabot.telegram.manager.manager.send", AsyncMock())

    async def overlap():
        nonlocal relay_on
        web = web_devices._control(device, True, actor, None)
        telegram = handlers.on_command(update, FakeContext(2001, ["pompa"]))
        first, second = (web, telegram) if first_channel == "web" else (telegram, web)
        first_task = asyncio.create_task(first)
        await first_write.wait()
        second_task = asyncio.create_task(second)
        await asyncio.sleep(0)
        relay_on = True
        settled.set()
        await first_task
        return await second_task, dog.status().get(device)

    result, watchdog_state = asyncio.run(asyncio.wait_for(overlap(), timeout=2))

    assert writes == 1
    activities = logs.recent_activities()
    first_role = web_role if first_channel == "web" else telegram_role
    first_source = "ui" if first_channel == "web" else "bot"
    if takeover:
        assert watchdog_state is None
        assert [(row["action"], row["actor"]) for row in activities] == [
            ("watchdog_cancelled", "bot" if first_channel == "web" else "ui"),
            ("turn_on", first_source),
        ]
    else:
        assert [(row["action"], row["actor"]) for row in activities] == [("turn_on", first_source)]
        if first_role == "operator":
            assert watchdog_state["user_id"] == (1 if first_channel == "web" else 2001)
        else:
            assert watchdog_state is None
    if first_channel == "web":
        assert ("watchdog dihentikan" if takeover else "sudah menyala") in update.effective_message.sent[-1]
    else:
        assert result["no_op"] is True
        assert result.get("watchdog_cancelled", False) is takeover


@pytest.mark.parametrize(
    ("on", "failure", "action", "status", "detail"),
    [
        (True, None, "🟢 NYALA", "✅ Berhasil dinyalakan", None),
        (False, None, "🔴 MATI", "✅ Berhasil dimatikan", None),
        (True, {"unreachable": True}, "🟢 NYALA", "❌ Gagal menyalakan", "Perangkat tidak dapat dijangkau."),
        (False, {}, "🔴 MATI", "❌ Gagal mematikan", "Periksa status perangkat sebelum mencoba lagi."),
    ],
)
def test_telegram_control_notifies_superadmin_and_selected_users(
    device, fake_switch, monkeypatch, on, failure, action, status, detail,
):
    import asyncio
    from unittest.mock import AsyncMock

    operator = _role("operator")
    grant("operator", device)
    devices_repo.update(device, {
        "features": {"watchdog": True}, "watchdog_role_ids": [operator],
        "label": "Pompa <Utama>", "telegram_icon": "💧",
    })
    registry.reload()
    for uid, role in ((2001, operator), (2002, _role("superadmin")), (2003, operator), (2004, operator)):
        telegram_users.upsert(uid, role)
    telegram_users.set_receive_notifications(2001, True)
    telegram_users.set_receive_notifications(2003, True)
    send = AsyncMock()
    monkeypatch.setattr("tuyabot.telegram.manager.manager.send", send)

    fake_switch["on"] = not on
    if failure is not None:
        result = {"success": False, "message": "balasan mentah perangkat", **failure}
        monkeypatch.setattr(controller_module.controller, "set_switch", lambda *args: result)
    update = FakeUpdate(2001)
    update.effective_user.full_name = "Andri & Tim"
    update.effective_user.username = "andri_tim" if on else None
    command = handlers.on_command if on else handlers.off_command
    asyncio.run(command(update, FakeContext(2001, ["pompa"])))

    assert [call.args[0] for call in send.await_args_list] == [2002, 2003]
    for call in send.await_args_list:
        message = call.args[1]
        assert call.kwargs == {"parse_mode": "HTML"}
        assert "<b>Notifikasi Kontrol Perangkat</b>" in message
        assert "<b>Pengguna</b> Andri &amp; Tim" in message
        assert ("@andri_tim" in message) is on
        assert "<b>ID Telegram</b> <code>2001</code>" in message
        assert f"<b>Role</b> {roles.get(operator)['name']}" in message
        assert f"<b>Aksi</b> 💧 Pompa &lt;Utama&gt; → {action}" in message
        assert "<b>Waktu</b> <code>" in message
        assert f"<b>Status</b> {status}" in message
        assert "balasan mentah perangkat" not in message
        if detail:
            assert f"<b>Detail</b> {detail}" in message
        else:
            assert "<b>Detail</b>" not in message


def test_viewer_cannot_toggle(device, fake_switch):
    from tuyabot.storage.repos import audit

    # View only: no can_on, so the toggle must be refused.
    grant("viewer", device, on=False, off=False)
    telegram_users.upsert(2002, _role("viewer"))
    update = FakeUpdate(2002)
    context = FakeContext(2002, ["pompa"])

    import asyncio

    asyncio.run(handlers.on_command(update, context))
    assert fake_switch["calls"] == 0
    assert "tidak memiliki akses" in update.effective_message.sent[0].lower()
    assert audit.list_page(action="access.denied", result="denied")


def test_adduser_enforces_subset(device):
    from tuyabot.storage.repos import roles as roles_repo

    # A role that may manage Telegram users but holds fewer rights than
    # superadmin: it must not be able to grant that role.
    manager_role = roles_repo.get_by_slug("operator")
    roles_repo.update(manager_role["id"], permissions=["manage_users"])
    telegram_users.upsert(3000, manager_role["id"])
    update = FakeUpdate(3000)
    context = FakeContext(3000, ["9999", "superadmin"])

    import asyncio

    asyncio.run(handlers.adduser_command(update, context))
    assert telegram_users.get(9999) is None
    assert "Tidak boleh" in update.effective_message.sent[-1]


def test_adduser_creates_telegram_user_only(device):
    from tuyabot.storage.repos import web_users

    telegram_users.upsert(3001, _role("superadmin"))
    update = FakeUpdate(3001)
    context = FakeContext(3001, ["4004", "operator"])

    import asyncio

    asyncio.run(handlers.adduser_command(update, context))
    created = telegram_users.get(4004)
    assert created is not None
    assert created["role_slug"] == "operator"
    assert web_users.list_all() == []


def test_status_lists_only_visible_devices(device, fake_switch):
    viewer = _role("viewer")
    grant("viewer", device)  # only "pompa" is visible to this role
    devices_repo.create(
        {
            "name": "rahasia",
            "label": "Rahasia",
            "tuya_id": "d2",
            "local_key": "k",
            "type": "plug",
        }
    )
    registry.reload()
    telegram_users.upsert(5000, viewer)

    update = FakeUpdate(5000)
    context = FakeContext(5000)
    import asyncio

    asyncio.run(handlers.status_command(update, context))
    text = update.effective_message.sent[-1]
    assert "Pompa" in text
    assert "Rahasia" not in text


def test_help_adapts_to_permissions(device):
    grant("viewer", device, on=False, off=False)
    telegram_users.upsert(6000, _role("viewer"))
    update = FakeUpdate(6000)
    context = FakeContext(6000)

    import asyncio

    asyncio.run(handlers.help_command(update, context))
    text = update.effective_message.sent[-1]
    assert "/devices" in text
    assert "/adduser" not in text


def test_start_for_unregistered_user_explains(ready_db):
    update = FakeUpdate(7000)
    context = FakeContext(7000)

    import asyncio

    asyncio.run(handlers.start(update, context))
    # An unregistered user now gets the public welcome (start.public) plus a
    # menu, following the reference, instead of a bare denial.
    text = update.effective_message.sent[-1].lower()
    assert "akun saya" in text
    assert "id telegram" in text and "superadmin" in text
