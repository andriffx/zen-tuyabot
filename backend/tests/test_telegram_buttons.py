"""Telegram menus dispatch to the actions granted by each role."""

import asyncio
from typing import Any

from tuyabot.storage.repos import bot_messages, role_devices, roles, telegram_users
from tuyabot.storage.repos import devices as devices_repo
from tuyabot.telegram import handlers


class FakeQuery:
    def __init__(self, data: str) -> None:
        self.data = data
        self.answered = False
        self.edits: list[str] = []

    async def answer(self) -> None:
        self.answered = True

    async def edit_message_text(self, text, **kwargs):
        self.edits.append(text)


class FakeMessage:
    def __init__(self) -> None:
        self.sent: list[str] = []
        self.edits: list[str] = []
        self.text = None
        self.markup = None

    @property
    def reply_markup(self):
        return self.markup

    async def reply_text(self, text, **kwargs):
        self.sent.append(text)
        self.markup = kwargs.get("reply_markup")

    async def edit_text(self, text, **kwargs):
        self.edits.append(text)
        self.markup = kwargs.get("reply_markup")
        return self


class FakeUpdate:
    def __init__(self, data: str, user_id: int) -> None:
        self.callback_query = FakeQuery(data)
        self.effective_message = FakeMessage()
        self.effective_user = type("U", (), {"id": user_id})()


class FakeContext:
    def __init__(self, telegram_id: int, args: list[str] | None = None) -> None:
        from tuyabot.telegram import guards

        self.user_data = {"principal": guards.resolve(telegram_id)}
        self.args = args or []
        self.bot = None


def _setup_role(device_id: int, **rights: bool) -> int:
    role_id = roles.create("tombol", "Tombol", None, ["monitoring", "manage_users"])
    role_devices.set_for_role(role_id, [{"device_id": device_id, **rights}])
    return role_id


def _device() -> int:
    return devices_repo.create(
        {"name": "pompa", "label": "Pompa Air", "tuya_id": "t1", "local_key": "k", "type": "plug"}
    )


def test_every_main_menu_button_replies(ready_db):
    device_id = _device()
    role_id = _setup_role(device_id, can_view=True, can_on=True, can_off=True)
    telegram_users.upsert(8001, role_id, label="Budi")
    context = FakeContext(8001)
    # Dashboard labels can be edited independently, including to the same text.
    bot_messages.set_text("menu.account", "Profil")
    bot_messages.set_text("menu.help", "Profil")
    update = FakeUpdate("", 8001)
    asyncio.run(handlers.start(update, context))
    offered = [button.text for row in update.effective_message.markup.keyboard for button in row]
    assert len(set(offered)) == len(offered) == 5
    assert "Profil" in offered

    replies = []
    for label in offered:
        tap = FakeUpdate("", 8001)
        tap.effective_message.text = label
        asyncio.run(handlers.menu_text(tap, context))
        replies.append(tap.effective_message.sent[0])

    assert len(set(replies)) == len(offered)


def test_monitoring_buttons_edit_the_same_menu(ready_db, monkeypatch):
    from unittest.mock import AsyncMock

    device_id = _device()
    role_id = _setup_role(device_id, can_view=True, can_on=True, can_off=True)
    telegram_users.upsert(8010, role_id)
    status = AsyncMock(return_value={"success": True, "switch_on": True})
    monkeypatch.setattr("tuyabot.infra.state_cache.get_status", status)
    update = FakeUpdate("devices", 8010)
    edit = AsyncMock()
    update.callback_query.edit_message_text = edit

    async def navigate():
        context = FakeContext(8010)
        await handlers.callback(update, context)
        update.callback_query.data = "status"
        await handlers.callback(update, context)

    asyncio.run(navigate())

    assert update.effective_message.sent == []
    assert edit.await_count == 2
    assert edit.await_args_list[0].args[0] == "📱 List Perangkat\n\n🔌 Pompa Air (plug)"
    assert edit.await_args_list[1].args[0] == "📊 Status Perangkat\n\n🔌 Pompa Air: 🟢 NYALA"
    for call in edit.await_args_list:
        buttons = call.kwargs["reply_markup"].inline_keyboard
        assert {button.callback_data for row in buttons for button in row} == {"status", "devices"}


def test_tapping_account_replies(ready_db):
    device_id = _device()
    role_id = _setup_role(device_id, can_view=True, can_on=True, can_off=True)
    telegram_users.upsert(8002, role_id, label="Budi")
    update = FakeUpdate("whoami", 8002)

    asyncio.run(handlers.callback(update, FakeContext(8002)))

    assert update.callback_query.answered is True
    assert update.effective_message.sent, "tombol Akun Saya tidak mengirim balasan"


def test_device_description_from_dashboard_appears_above_telegram_controls(client, login_as, monkeypatch):
    login_as("superadmin")
    monkeypatch.setattr(handlers.registry, "_snapshot", None)
    created = client.post("/api/devices", json={
        "name": "air", "label": "Air", "telegram_icon": "💧", "tuya_id": "air1",
        "description": "  Pompa untuk mengisi tandon.  ",
    })
    assert created.status_code == 200
    assert created.json().get("description") == "Pompa untuk mengisi tandon."
    device_id = created.json()["id"]
    role_id = _setup_role(device_id, can_view=True, can_on=True, can_off=False)
    telegram_users.upsert(8005, role_id)
    url = f"/api/devices/{device_id}"

    def tap_device(expected_text: str) -> None:
        tap = FakeUpdate("", 8005)
        tap.effective_message.text = "💧 Air"
        asyncio.run(handlers.menu_text(tap, FakeContext(8005)))
        assert tap.effective_message.sent == [f"💧 Air\n\n{expected_text}"]
        buttons = [button for row in tap.effective_message.markup.inline_keyboard for button in row]
        assert [button.callback_data for button in buttons] == ["on:air"]

    tap_device("Pompa untuk mengisi tandon.")
    description = "Pompa di halaman belakang."
    updated = client.patch(url, json={"description": description})
    assert updated.json()["description"] == description
    assert client.get("/api/devices").json()["devices"][0]["description"] == description
    tap_device(description)

    rejected = client.patch(url, json={"description": "x" * 301})
    assert rejected.status_code == 422
    assert rejected.json()["detail"]["errors"][0]["key"] == "description"
    tap_device(description)

    assert client.patch(url, json={"description": None}).json()["description"] is None
    tap_device("Pilih tombol di bawah untuk mengontrol perangkat ini.")


def test_tapping_an_on_button_switches_the_device(ready_db, monkeypatch):
    device_id = _device()
    role_id = _setup_role(device_id, can_view=True, can_on=True, can_off=False)
    telegram_users.upsert(8003, role_id, label="Budi")
    calls: list[Any] = []

    async def fake_run(fn, device, on=None, **kwargs):
        # switch_state is called without an "on" value.
        if on is None:
            return True
        calls.append((device["name"], on))
        return {"success": True}

    async def fake_status(device, force=False):
        return {"success": True, "switch_on": True}

    monkeypatch.setattr("tuyabot.devices.service.run_tuya", fake_run)
    monkeypatch.setattr("tuyabot.infra.state_cache.get_status", fake_status)
    context = FakeContext(8003)
    menu = FakeUpdate("", 8003)
    menu.effective_message.text = "🔌 Pompa Air"
    asyncio.run(handlers.menu_text(menu, context))
    on_button = menu.effective_message.markup.inline_keyboard[0][0]
    update = FakeUpdate(on_button.callback_data, 8003)
    update.effective_message.markup = menu.effective_message.markup

    asyncio.run(handlers.callback(update, context))

    assert calls == [("pompa", True)]
    assert update.effective_message.edits == ["⏳ Mengirim perintah…", "✅ Pompa Air berhasil dinyalakan"]
    assert update.effective_message.markup == menu.effective_message.markup
    assert update.effective_message.sent == []


def test_an_off_button_is_refused_for_a_role_that_has_no_off_right(ready_db, monkeypatch):
    device_id = _device()
    role_id = _setup_role(device_id, can_view=True, can_on=True, can_off=False)
    telegram_users.upsert(8004, role_id, label="Budi")
    calls: list[Any] = []

    async def fake_run(fn, device, on=None, **kwargs):
        if on is None:
            return True
        calls.append(on)
        return {"success": True}

    async def fake_status(device, force=False):
        return {"success": True, "switch_on": True}

    monkeypatch.setattr("tuyabot.devices.service.run_tuya", fake_run)
    monkeypatch.setattr("tuyabot.infra.state_cache.get_status", fake_status)
    update = FakeUpdate("off:pompa", 8004)

    asyncio.run(handlers.callback(update, FakeContext(8004)))

    assert calls == [], "role tanpa hak matikan tidak boleh mengirim perintah mati"


def test_the_menu_offers_only_the_actions_the_role_holds(ready_db):
    device_id = _device()
    role_id = _setup_role(device_id, can_view=True, can_on=True, can_off=False)
    telegram_users.upsert(8005, role_id, label="Budi")
    update = FakeUpdate("", 8005)
    update.effective_message.text = "🔌 Pompa Air"

    asyncio.run(handlers.menu_text(update, FakeContext(8005)))

    offered = [button.callback_data for row in update.effective_message.markup.inline_keyboard for button in row]
    assert offered == ["on:pompa"]

    public = FakeUpdate("", 8006)
    public.effective_message.text = "🔌 Pompa Air"
    asyncio.run(handlers.menu_text(public, FakeContext(8006)))
    assert public.effective_message.sent == []


def test_devices_with_the_same_label_share_a_menu_button(ready_db):
    first_id = _device()
    devices_repo.update(first_id, {"description": "Tandon depan"})
    second_id = devices_repo.create(
        {"name": "pompa-2", "label": "Pompa Air", "tuya_id": "t2", "description": "Tandon belakang"}
    )
    role_id = _setup_role(first_id, can_view=True, can_on=True, can_off=False)
    role_devices.set_for_role(role_id, [
        {"device_id": first_id, "can_view": True, "can_on": True, "can_off": False},
        {"device_id": second_id, "can_view": True, "can_on": False, "can_off": True},
    ])
    telegram_users.upsert(8007, role_id, label="Budi")
    context = FakeContext(8007)
    update = FakeUpdate("", 8007)
    asyncio.run(handlers.start(update, context))
    markup = update.effective_message.markup
    assert [button.text for button in markup.keyboard[0]] == ["🔌 Pompa Air"]

    update.effective_message.text = "🔌 Pompa Air"
    asyncio.run(handlers.menu_text(update, context))
    assert update.effective_message.sent[-1] == "🔌 Pompa Air\n\npompa: Tandon depan\n\npompa-2: Tandon belakang"
    rows = update.effective_message.markup.inline_keyboard
    assert {button.callback_data: button.text for row in rows for button in row} == {
        "on:pompa": "🟢 Nyalakan · pompa",
        "off:pompa-2": "🔴 Matikan · pompa-2",
    }
