import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient
from telegram import Update
from telegram.error import BadRequest, Forbidden
from telegram.ext import ApplicationHandlerStop

from tuyabot import main
from tuyabot.maintenance import service as maintenance
from tuyabot.storage.repos import roles, telegram_users, web_users
from tuyabot.telegram import manager as telegram_manager
from tuyabot.web.app import create_app


def test_manual_maintenance_allows_only_a_valid_superadmin_session(ready_db):
    web_users.create("root", "password-panjang", roles.get_by_slug("superadmin")["id"])
    admin = TestClient(create_app())
    assert admin.post("/api/maintenance", json={"enabled": True}).status_code == 401
    login = admin.post("/api/auth/login", json={"username": "root", "password": "password-panjang"})
    assert login.status_code == 200
    headers = {"X-CSRF-Token": login.json()["csrf_token"]}
    assert admin.post("/api/maintenance", json={"enabled": True}, headers=headers).status_code == 200

    assert admin.get("/api/devices").status_code == 200
    assert admin.patch("/api/settings", json={"values": {"ui.title": "Maintenance"}}).status_code == 403
    assert admin.patch("/api/settings", json={"values": {"ui.title": "Maintenance"}}, headers=headers).status_code == 200
    assert admin.get("/api/devices", headers={"x-api-key": "invalid"}).status_code == 503
    public = TestClient(create_app())
    assert public.get("/api/devices").status_code == 503
    assert public.get("/api/maintenance/status").json()["maintenance"] is True


@pytest.mark.parametrize("callback", [False, True])
def test_telegram_maintenance_blocks_commands_and_buttons_for_other_roles(ready_db, callback):
    telegram_users.upsert(41, roles.get_by_slug("operator")["id"])
    telegram_users.upsert(42, roles.get_by_slug("superadmin")["id"])
    maintenance.enable("uji")
    handler = telegram_manager._principal_handler()
    assert handler.check_update(Update(update_id=1))

    async def dispatch(telegram_id, *, allowed=False):
        message = SimpleNamespace(reply_text=AsyncMock())
        query = SimpleNamespace(answer=AsyncMock()) if callback else None
        update = SimpleNamespace(
            effective_user=SimpleNamespace(id=telegram_id), effective_message=message, callback_query=query,
        )
        context = SimpleNamespace(user_data={})
        if allowed:
            await handler.callback(update, context)
            assert context.user_data["principal"].role_slug == "superadmin"
            message.reply_text.assert_not_awaited()
            if query:
                query.answer.assert_not_awaited()
        else:
            with pytest.raises(ApplicationHandlerStop):
                await handler.callback(update, context)
            reply = query.answer if query else message.reply_text
            assert "pemeliharaan" in reply.await_args.args[0].lower()

    for telegram_id in (41, 42, 43):
        asyncio.run(dispatch(telegram_id, allowed=telegram_id == 42))

    expired_query = SimpleNamespace(answer=AsyncMock(side_effect=BadRequest("query expired")))
    update = SimpleNamespace(effective_user=SimpleNamespace(id=41), callback_query=expired_query)
    with pytest.raises(ApplicationHandlerStop):
        asyncio.run(handler.callback(update, SimpleNamespace(user_data={})))

    maintenance.enable("restore database", restoring=True)
    asyncio.run(dispatch(42))


def test_manual_maintenance_notifies_active_users_once_per_transition(client, login_as, monkeypatch):
    login_as("superadmin")
    role_id = roles.get_by_slug("operator")["id"]
    for chat_id in (51, 52, 53):
        telegram_users.upsert(chat_id, role_id)
    telegram_users.set_active(53, False)

    async def send_first(*, chat_id, **kwargs):
        if chat_id == 51:
            raise Forbidden("blocked")

    first = AsyncMock(side_effect=send_first)
    second = AsyncMock()
    monkeypatch.setattr(telegram_manager.manager, "_apps", {
        1: SimpleNamespace(bot=SimpleNamespace(send_message=first)),
        2: SimpleNamespace(bot=SimpleNamespace(send_message=second)),
    })

    for enabled in (True, True, False, False):
        assert client.post("/api/maintenance", json={"enabled": enabled}).status_code == 200

    assert [call.kwargs["chat_id"] for call in first.await_args_list] == [51, 52, 51, 52]
    assert [call.kwargs["chat_id"] for call in second.await_args_list] == [51, 51]
    started, finished = [call.kwargs["text"].lower() for call in second.await_args_list]
    assert "sedang dalam pemeliharaan" in started
    assert "pemeliharaan selesai" in finished


def test_expired_maintenance_notifies_without_user_traffic(ready_db, monkeypatch):
    telegram_users.upsert(51, roles.get_by_slug("operator")["id"])
    send = AsyncMock()
    monkeypatch.setattr(telegram_manager.manager, "_apps", {1: SimpleNamespace(bot=SimpleNamespace(send_message=send))})
    job = main.build_scheduler().get("maintenance-expiry")
    assert job is not None

    async def tick_twice():
        await job.func()
        await job.func()

    maintenance.enable("uji", auto_off_minutes=5)
    asyncio.run(tick_twice())
    send.assert_not_awaited()

    maintenance.enable("uji", auto_off_minutes=-1)
    assert not maintenance.is_on()  # A status read must not consume the notification.
    asyncio.run(tick_twice())

    send.assert_awaited_once()
    assert send.await_args.kwargs["chat_id"] == 51
    assert "pemeliharaan selesai" in send.await_args.kwargs["text"].lower()
