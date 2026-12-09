import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

from tuyabot.storage.repos import roles, telegram_users
from tuyabot.telegram import guards, handlers


def test_web_can_set_and_clear_the_label_of_a_bot_registered_user(client, login_as):
    login_as("superadmin")
    operator = roles.get_by_slug("operator")["id"]
    telegram_users.upsert(12, operator, created_by_telegram_id=11)
    telegram_users.set_receive_notifications(12, True)

    saved = client.patch("/api/telegram-users/12", json={"label": "  Pompa rumah  "})
    assert saved.status_code == 200
    assert saved.json()["label"] == "Pompa rumah"

    invalid = client.patch("/api/telegram-users/12", json={"label": False})
    assert invalid.status_code == 422
    cleared = client.patch("/api/telegram-users/12", json={"label": None})
    assert cleared.status_code == 200
    row = cleared.json()
    assert row["label"] is None
    assert row["role_id"] == operator and row["receive_notifications"] == 1
    assert row["created_by_telegram_id"] == 11


def test_web_can_choose_active_notification_recipients(client, login_as):
    login_as("superadmin")
    superadmin = roles.get_by_slug("superadmin")["id"]
    operator = roles.get_by_slug("operator")["id"]
    telegram_users.upsert(11, superadmin)
    telegram_users.upsert(12, operator)
    telegram_users.upsert(13, operator)
    assert client.patch("/api/telegram-users/12", json={"receive_notifications": "yes"}).status_code == 422
    response = client.patch("/api/telegram-users/12", json={"receive_notifications": True})
    assert response.status_code == 200 and response.json()["receive_notifications"] == 1
    assert telegram_users.notification_recipients(include_selected=True) == [11, 12]
    assert telegram_users.notification_recipients(include_selected=False) == [11]
    telegram_users.set_active(12, False)
    assert telegram_users.notification_recipients(include_selected=True) == [11]


def test_bot_menu_can_update_recipient_and_rejects_other_roles(ready_db):
    telegram_users.upsert(11, roles.get_by_slug("superadmin")["id"])
    telegram_users.upsert(12, roles.get_by_slug("operator")["id"])
    message = SimpleNamespace(text="👑 Manajemen Tuyabot", reply_text=AsyncMock())
    update = SimpleNamespace(
        effective_chat=SimpleNamespace(type="private"), effective_message=message,
        effective_user=SimpleNamespace(id=11), callback_query=None,
    )
    context = SimpleNamespace(user_data={"principal": guards.resolve(11)})
    asyncio.run(handlers.menu_text(update, context))
    keyboard = message.reply_text.await_args.kwargs["reply_markup"]
    assert [button.text for row in keyboard.inline_keyboard for button in row] == [
        "👥 Daftar pengguna", "➕ Tambah pengguna", "🔔 Penerima notifikasi",
    ]

    update.callback_query = SimpleNamespace(data="manage:notify:12:1", answer=AsyncMock(), edit_message_text=AsyncMock())
    asyncio.run(handlers.callback(update, context))
    assert telegram_users.get(12)["receive_notifications"] == 1
    update.callback_query.edit_message_text.assert_awaited_once()
    assert "Notifikasi: Aktif" in update.callback_query.edit_message_text.await_args.args[0]
    keyboard = update.callback_query.edit_message_text.await_args.kwargs["reply_markup"]
    assert [button.text for row in keyboard.inline_keyboard for button in row] == [
        "🔕 Matikan notifikasi", "🛡️ Ubah role", "⏸️ Nonaktifkan", "🗑️ Hapus pengguna",
        "↩️ Kembali ke manajemen",
    ]
    message.reply_text.assert_awaited_once()

    update.effective_user.id = 12
    context.user_data["principal"] = guards.resolve(12)
    update.callback_query.data = "manage:notify:12:0"
    asyncio.run(handlers.callback(update, context))
    assert telegram_users.get(12)["receive_notifications"] == 1


def test_superadmin_manages_registration_and_access_from_inline_menu(ready_db, monkeypatch):
    admin_role = roles.get_by_slug("superadmin")["id"]
    operator = roles.get_by_slug("operator")["id"]
    viewer = roles.get_by_slug("viewer")["id"]
    telegram_users.upsert(11, admin_role)
    refresh = AsyncMock()
    monkeypatch.setattr("tuyabot.telegram.manager.manager.refresh_user_menu", refresh)
    menu = SimpleNamespace(edit_text=AsyncMock(), reply_text=AsyncMock())
    message = SimpleNamespace(text="12", reply_text=AsyncMock())
    query = SimpleNamespace(data="", answer=AsyncMock(), edit_message_text=menu.edit_text)
    update = SimpleNamespace(
        effective_chat=SimpleNamespace(type="private"), effective_message=message,
        effective_user=SimpleNamespace(id=11), callback_query=query,
    )
    context = SimpleNamespace(user_data={"principal": guards.resolve(11)}, args=[])

    async def click(data):
        query.data = data
        update.callback_query = query
        update.effective_message = menu
        await handlers.callback(update, context)

    async def manage():
        await click("manage:add")
        update.callback_query = None
        update.effective_message = message
        await handlers.menu_text(update, context)
        buttons = menu.edit_text.await_args.kwargs["reply_markup"].inline_keyboard
        assert f"manage:register:12:{operator}" in [button.callback_data for row in buttons for button in row]
        previous_edits = menu.edit_text.await_count
        await click(f"manage:register:12:{operator}")
        assert menu.edit_text.await_count == previous_edits + 1
        assert "terdaftar" in menu.edit_text.await_args.args[0]
        assert telegram_users.get(12)["role_id"] == operator
        await click(f"manage:grant:12:{viewer}")
        assert telegram_users.get(12)["role_id"] == viewer
        await click("manage:active:12:0")
        assert not telegram_users.get(12)["is_active"]
        await click("manage:confirm:12")
        assert telegram_users.get(12) is not None
        await click("manage:delete:12")
        assert telegram_users.get(12) is None
        await click(f"manage:grant:12:{viewer}")
        assert telegram_users.get(12) is None

    asyncio.run(manage())
    assert refresh.await_count == 3
    message.reply_text.assert_not_awaited()
    menu.reply_text.assert_not_awaited()
