import json

from tuyabot.storage.repos import roles, telegram_users


def restore(client, backup):
    return client.post("/api/telegram-users/restore", files={
        "file": ("telegram-users.json", json.dumps(backup), "application/json"),
    })


def test_backup_restores_users_by_role_slug_without_removing_other_accounts(client, login_as):
    login_as("superadmin")
    source_role = roles.create("pump-user", "Pump user", None, ["monitoring"])
    telegram_users.upsert(12, source_role, label="Pompa rumah")
    telegram_users.set_active(12, False)
    telegram_users.set_receive_notifications(12, True)

    exported = client.get("/api/telegram-users/backup")
    assert exported.status_code == 200
    assert 'attachment' in exported.headers["content-disposition"]
    backup = exported.json()
    assert backup["users"] == [{
        "telegram_id": "12", "label": "Pompa rumah", "role_slug": "pump-user",
        "is_active": False, "receive_notifications": True,
    }]

    telegram_users.delete(12)
    roles.delete(source_role)
    operator = roles.get_by_slug("operator")["id"]
    telegram_users.upsert(99, operator, label="Local user")
    assert restore(client, backup).status_code == 422
    assert telegram_users.get(12) is None

    destination_role = roles.create("pump-user", "Pump user", None, ["monitoring"])
    assert destination_role != source_role
    result = restore(client, backup)
    assert result.json() == {"created": 1, "updated": 0, "unchanged": 0}
    user = telegram_users.get(12)
    assert user["role_id"] == destination_role
    assert user["label"] == "Pompa rumah" and not user["is_active"] and user["receive_notifications"]
    assert telegram_users.get(99)["label"] == "Local user"

    telegram_users.set_label(12, "Different")
    assert restore(client, backup).json() == {"created": 0, "updated": 1, "unchanged": 0}
    assert restore(client, backup).json() == {"created": 0, "updated": 0, "unchanged": 1}


def test_invalid_backup_is_atomic_and_requires_dashboard_superadmin(client, login_as):
    login_as("superadmin")
    telegram_users.upsert(12, roles.get_by_slug("operator")["id"], label="Original")
    backup = client.get("/api/telegram-users/backup").json()
    edited = {**backup["users"][0], "label": "Edited"}
    invalid = {**edited, "telegram_id": "13", "role_slug": "missing-role"}
    assert restore(client, {**backup, "users": [edited, invalid]}).status_code == 422
    assert restore(client, {**backup, "users": [edited, edited]}).status_code == 422
    assert telegram_users.get(12)["label"] == "Original"
    assert telegram_users.get(13) is None

    login_as("operator")
    assert client.get("/api/telegram-users/backup").status_code == 403
    assert restore(client, backup).status_code == 403
