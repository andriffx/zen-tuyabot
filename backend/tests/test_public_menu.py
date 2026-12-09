"""Even an unregistered user gets a menu.

The reference shows PUBLIC a keyboard with "Akun Saya" and "Bantuan": those
actions need no permission, so withholding the whole menu because the user has
no device is wrong. "/start" must never promise a menu it does not attach.
"""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from telegram import ReplyKeyboardMarkup
from telegram.error import Forbidden

from tuyabot.storage.repos import devices as devices_repo
from tuyabot.storage.repos import role_devices, roles, telegram_users
from tuyabot.telegram import handlers
from tuyabot.telegram import manager as manager_module


class FakeMessage:
    def __init__(self) -> None:
        self.sent: list[str] = []
        self.markup = None
        self.text = None

    async def reply_text(self, text, **kwargs):
        self.sent.append(text)
        self.markup = kwargs.get("reply_markup")


class FakeUpdate:
    def __init__(self, user_id: int) -> None:
        self.effective_user = type("U", (), {"id": user_id, "first_name": "Tamu"})()
        self.effective_message = FakeMessage()


class FakeContext:
    def __init__(self, telegram_id: int) -> None:
        from tuyabot.telegram import guards

        self.user_data = {"principal": guards.resolve(telegram_id)}
        self.args = []
        self.bot = None


def _buttons(markup) -> list[str]:
    assert isinstance(markup, ReplyKeyboardMarkup)
    return [button.text for row in markup.keyboard for button in row]


def test_a_public_user_still_gets_a_menu(ready_db):
    """No role, no device — and still a keyboard."""
    update = FakeUpdate(5555)

    asyncio.run(handlers.start(update, FakeContext(5555)))

    markup = update.effective_message.markup
    assert markup is not None, "/start untuk publik tidak mengirim menu"
    assert markup.resize_keyboard
    assert markup.is_persistent
    assert _buttons(markup) == ["🪪 Akun Saya", "📖 Bantuan"]


def test_menu_replies_are_clear_for_registered_and_public_accounts(ready_db):
    role_id = roles.create("operator-shift", "Operator Shift", None, [])
    telegram_users.upsert(5559, role_id, label="Andri_Tech")
    registered = FakeUpdate(5559)
    context = FakeContext(5559)
    asyncio.run(handlers.start(registered, context))
    asyncio.run(handlers.whoami(registered, context))
    greeting, account = registered.effective_message.sent
    assert "Halo, Andri_Tech!" in greeting
    assert "Zen Tuyabot" in greeting
    assert "Peran: Operator Shift" in greeting and "Peran: Operator Shift" in account
    assert "ID Telegram: 5559" in account
    assert all("*" not in message and "`" not in message for message in (greeting, account))

    public = FakeUpdate(5565)
    context = FakeContext(5565)
    asyncio.run(handlers.whoami(public, context))
    asyncio.run(handlers.help_command(public, context))
    account, help_text = public.effective_message.sent
    assert account.startswith("🪪 Akun Saya\n\n")
    assert "ID Telegram: 5565" in account and "Superadmin" in account
    assert help_text.startswith("📖 Bantuan\n\n")
    assert "/start" in help_text and "/whoami" in help_text
    assert "/status" not in help_text


@pytest.mark.parametrize("button_index", [0, 1])
def test_public_buttons_reload_the_menu_after_a_role_is_granted(ready_db, button_index):
    update = FakeUpdate(5560)
    asyncio.run(handlers.start(update, FakeContext(5560)))
    public_buttons = _buttons(update.effective_message.markup)
    role_id = roles.get_by_slug("superadmin")["id"]
    telegram_users.upsert(5560, role_id, label="Budi")

    tap = FakeUpdate(5560)
    tap.effective_message.text = public_buttons[button_index]
    asyncio.run(handlers.menu_text(tap, FakeContext(5560)))

    assert tap.effective_message.sent
    assert _buttons(tap.effective_message.markup) == ["📊 Monitoring", "👑 Manajemen Tuyabot", *public_buttons]


def test_web_role_changes_push_a_new_keyboard_to_the_private_chat(client, login_as, monkeypatch):
    login_as("superadmin")
    blocked = AsyncMock(side_effect=Forbidden("bot was blocked"))
    reachable = AsyncMock()
    applications = {
        1: SimpleNamespace(bot=SimpleNamespace(send_message=blocked)),
        2: SimpleNamespace(bot=SimpleNamespace(send_message=reachable)),
    }
    monkeypatch.setattr(manager_module.manager, "_apps", applications)
    chat_id = 5561
    role_id = roles.get_by_slug("superadmin")["id"]
    response = client.post("/api/telegram-users", json={"telegram_id": chat_id, "role_id": role_id})
    assert response.status_code == 200
    blocked.assert_awaited_once()
    reachable.assert_awaited_once()
    sent = reachable.await_args.kwargs
    assert sent["chat_id"] == chat_id
    assert "👑 Manajemen Tuyabot" in _buttons(sent["reply_markup"])
    assert telegram_users.get(chat_id)["last_seen_at"] is None

    url = f"/api/telegram-users/{chat_id}"
    assert client.patch(url, json={"label": "Budi", "role_id": role_id, "is_active": True}).status_code == 200
    reachable.assert_awaited_once()

    assert client.patch(url, json={"is_active": False}).status_code == 200
    assert reachable.await_count == 2
    assert _buttons(reachable.await_args.kwargs["reply_markup"]) == ["🪪 Akun Saya", "📖 Bantuan"]


def test_role_permission_and_device_edits_refresh_only_active_members(client, login_as, monkeypatch):
    login_as("superadmin")
    sent = AsyncMock()
    monkeypatch.setattr(manager_module.manager, "_apps", {1: SimpleNamespace(bot=SimpleNamespace(send_message=sent))})
    role_id = roles.create("uji-menu", "Uji Menu", None, [])
    other_role_id = roles.get_by_slug("viewer")["id"]
    telegram_users.upsert(5562, role_id)
    telegram_users.upsert(5563, role_id)
    telegram_users.set_active(5563, False)
    telegram_users.upsert(5564, other_role_id)
    device_id = devices_repo.create({"name": "pompa", "label": "Pompa", "tuya_id": "p1"})

    url = f"/api/roles/{role_id}"
    assert client.patch(url, json={"permissions": ["monitoring"]}).status_code == 200
    assert sent.await_args.kwargs["chat_id"] == 5562
    assert "📊 Monitoring" in _buttons(sent.await_args.kwargs["reply_markup"])
    access = {"entries": [{"device_id": device_id, "can_view": True, "can_on": True}]}
    assert client.put(f"{url}/devices", json=access).status_code == 200
    assert sent.await_count == 2
    assert sent.await_args.kwargs["chat_id"] == 5562
    assert "🔌 Pompa" in _buttons(sent.await_args.kwargs["reply_markup"])
    assert client.put(f"{url}/devices", json=access).status_code == 200
    assert sent.await_count == 2


def test_a_registered_role_without_devices_also_gets_the_menu(ready_db):
    role_id = roles.create("kosong", "Kosong", None, [])
    telegram_users.upsert(5556, role_id, label="Budi")
    update = FakeUpdate(5556)

    asyncio.run(handlers.start(update, FakeContext(5556)))

    markup = update.effective_message.markup
    assert markup is not None
    assert "🪪 Akun Saya" in _buttons(markup)


def test_device_buttons_appear_only_with_access(ready_db):
    role_id = roles.create("punya", "Punya", None, ["monitoring"])
    device_id = devices_repo.create(
        {"name": "pompa", "label": "Pompa", "tuya_id": "t1", "local_key": "k", "type": "plug"}
    )
    inactive_id = devices_repo.create(
        {"name": "lampu", "label": "Lampu", "tuya_id": "t2", "local_key": "k", "type": "bulb", "is_active": False}
    )
    role_devices.set_for_role(
        role_id,
        [
            {"device_id": entry_id, "can_view": True, "can_on": True, "can_off": False}
            for entry_id in (device_id, inactive_id)
        ],
    )
    telegram_users.upsert(5557, role_id, label="Budi")
    update = FakeUpdate(5557)

    asyncio.run(handlers.start(update, FakeContext(5557)))

    buttons = _buttons(update.effective_message.markup)
    assert buttons == ["🔌 Pompa", "📊 Monitoring", "🪪 Akun Saya", "📖 Bantuan"]

    asyncio.run(handlers.help_command(update, FakeContext(5557)))
    assert "/on <nama>" in update.effective_message.sent[-1]
    assert "/off <nama>" not in update.effective_message.sent[-1]


def test_device_telegram_icon_is_saved_and_used_by_the_bot(client, login_as):
    login_as("superadmin")
    created = client.post("/api/devices", json={
        "name": "pompa", "label": "Pompa Air", "tuya_id": "pompa1", "local_key": "k", "telegram_icon": " 💧 ",
    })
    assert created.status_code == 200
    assert created.json()["telegram_icon"] == "💧"
    device_id = created.json()["id"]
    role_id = roles.get_by_slug("viewer")["id"]
    role_devices.set_for_role(role_id, [
        {"device_id": device_id, "can_view": True, "can_on": True, "can_off": False},
    ])
    telegram_users.upsert(5558, role_id, label="Budi")
    context = FakeContext(5558)
    update = FakeUpdate(5558)
    asyncio.run(handlers.start(update, context))
    assert update.effective_message.markup.keyboard[0][0].text == "💧 Pompa Air"

    url = f"/api/devices/{device_id}"
    edited = client.patch(url, json={"telegram_icon": "👨‍🔧"})
    assert edited.status_code == 200
    assert client.get("/api/devices").json()["devices"][0]["telegram_icon"] == "👨‍🔧"
    asyncio.run(handlers.start(update, context))
    assert update.effective_message.markup.keyboard[0][0].text == "👨‍🔧 Pompa Air"
    asyncio.run(handlers.devices_command(update, context))
    assert update.effective_message.sent[-1] == "📱 List Perangkat\n\n👨‍🔧 Pompa Air (plug)"

    rejected = client.patch(url, json={"telegram_icon": "pompa air"})
    assert rejected.status_code == 422
    assert rejected.json()["detail"]["errors"][0]["key"] == "telegram_icon"
    assert client.patch(url, json={"label": "Pompa Air"}).json()["telegram_icon"] == "👨‍🔧"

    cleared = client.patch(url, json={"telegram_icon": None})
    assert cleared.status_code == 200
    assert cleared.json()["telegram_icon"] is None
    asyncio.run(handlers.start(update, context))
    assert update.effective_message.markup.keyboard[0][0].text == "🔌 Pompa Air"
