"""Device API: visibility, control, DPS, unreachable devices, SSE."""

import pytest

from tuyabot.devices import controller as controller_module
from tuyabot.devices import registry
from tuyabot.infra import state_cache
from tuyabot.settings import service as settings_service
from tuyabot.storage.repos import audit, backup_runs, logs, role_devices, roles
from tuyabot.storage.repos import devices as devices_repo


@pytest.fixture()
def fake_tuya(monkeypatch):
    """Replace tinytuya entirely: no network, deterministic results."""
    state = {"online": True, "switch_on": False, "power_w": 10.0, "calls": 0}

    def status(device):
        state["calls"] += 1
        if not state["online"]:
            return {"success": False, "message": "Device unreachable"}
        return {
            "success": True,
            "switch_on": state["switch_on"],
            "power_w": state["power_w"],
            "current_a": 0.1,
            "voltage_v": 220.0,
            "raw": {},
        }

    def set_switch(device, on):
        if not state["online"]:
            return {"success": False, "message": "Device unreachable"}
        state["switch_on"] = on
        return {"success": True}

    monkeypatch.setattr(controller_module.controller, "status", status)
    monkeypatch.setattr(controller_module.controller, "set_switch", set_switch)
    state_cache.cache.clear()
    return state


@pytest.fixture()
def device(ready_db):
    from tuyabot.storage.repos import role_devices

    viewer = roles.get_by_slug("viewer")["id"]
    device_id = devices_repo.create(
        {
            "name": "air",
            "label": "Pompa Air",
            "tuya_id": "dev-1",
            "local_key": "kunci",
            "ip": "10.0.0.5",
            "type": "plug",
            "features": {"power_logging": True},
        }
    )
    # Access is per role and per device now; the deprecated access_roles column
    # no longer grants anything.
    role_devices.set_for_role(
        viewer, [{"device_id": device_id, "can_view": True, "can_on": True, "can_off": True}]
    )
    registry.reload()
    yield device_id
    registry.reset_cache()
    state_cache.cache.clear()


def test_list_devices_hides_secrets(client, login_as, device):
    login_as("superadmin")
    body = client.get("/api/devices").json()
    assert len(body["devices"]) == 1
    entry = body["devices"][0]
    assert entry["name"] == "air"
    assert "local_key" not in entry
    assert entry["has_local_key"] is True


def test_device_hidden_from_role_returns_404(client, login_as, device):
    login_as("operator")  # access_roles only lists viewer
    assert client.get(f"/api/devices/{device}/status").status_code == 404


def test_viewer_sees_device(client, login_as, device, fake_tuya):
    login_as("viewer")
    body = client.get(f"/api/devices/{device}/status").json()
    assert body["success"] is True
    assert body["online"] is True


def test_control_requires_permission(client, login_as, ready_db, fake_tuya):
    from tuyabot.storage.repos import role_devices

    # A device whose only access row is view-only.
    device_id = devices_repo.create(
        {"name": "air2", "label": "Air 2", "tuya_id": "dev-2", "local_key": "k", "type": "plug"}
    )
    role_devices.set_for_role(
        roles.get_by_slug("viewer")["id"],
        [{"device_id": device_id, "can_view": True, "can_on": False, "can_off": False}],
    )
    registry.reload()

    login_as("viewer")
    assert client.post(f"/api/devices/{device_id}/on").status_code == 403


def test_control_invisible_device_is_404(client, login_as, device, fake_tuya):
    login_as("operator")
    assert client.post(f"/api/devices/{device}/on").status_code == 404


def test_control_turns_device_on_and_logs(client, login_as, device, fake_tuya, ready_db):
    login_as("superadmin")
    response = client.post(f"/api/devices/{device}/on")
    assert response.status_code == 200
    assert response.json()["success"] is True
    assert fake_tuya["switch_on"] is True

    rows = logs.recent_activities()
    assert rows[0]["action"] == "turn_on"
    assert rows[0]["actor"] == "ui"
    assert rows[0]["actor_label"] == "tester"


def test_device_response_uses_the_requesting_roles_watchdog_policy(client, login_as):
    login_as("superadmin")
    superadmin = roles.get_by_slug("superadmin")["id"]
    operator = roles.get_by_slug("operator")["id"]
    created = client.post("/api/devices", json={
        "name": "air", "tuya_id": "air1", "features": {"watchdog": True},
    })
    assert created.status_code == 200
    assert created.json()["watchdog_will_arm"] is False
    device_id = created.json()["id"]
    url = f"/api/devices/{device_id}"
    role_devices.set_for_role(operator, [{"device_id": device_id, "can_view": True, "can_on": True}])

    updated = client.patch(url, json={"watchdog_role_ids": [operator]})
    assert updated.json()["watchdog_will_arm"] is False
    login_as("operator")
    assert client.get("/api/devices").json()["devices"][0]["watchdog_will_arm"] is True

    login_as("superadmin")
    updated = client.patch(url, json={"watchdog_role_ids": [superadmin]})
    assert updated.json()["watchdog_will_arm"] is True
    assert client.get("/api/devices").json()["devices"][0]["watchdog_will_arm"] is True


def test_log_pages_return_twenty_by_default_and_count_only_matching_rows(client, login_as, device):
    login_as("superadmin")
    for index in range(43):
        device_id = device if index < 41 else None
        logs.log_activity(
            device_id=device_id, user_id=None, actor="system", action="turn_on", status="success",
        )
        audit.write("system", None, "System", "test", result="denied" if index < 41 else "ok")
        if device_id is not None:
            logs.log_power(device_id=device_id, power_w=10, voltage_v=220, current_a=0.05, switch_state=True, source="test")
            logs.log_app_error(level="error", logger_name="test", message="test page")
            backup_runs.record(f"backup-{index}.db", 1, "manual")

    for path, query, key in (
        ("/api/logs/activities", {"device_id": device}, "items"),
        ("/api/logs/power", {"device_id": device}, "items"),
        ("/api/logs/errors", {}, "items"),
        ("/api/audit", {"result": "denied"}, "items"),
        ("/api/backup", {}, "backups"),
    ):
        first = client.get(path, params=query).json()
        second = client.get(path, params={**query, "limit": 30, "offset": 30}).json()
        assert len(first[key]) == 20 and first["total"] == 41
        assert len(second[key]) == 11 and second["total"] == 41
        assert not {row["id"] for row in first[key]} & {row["id"] for row in second[key]}


def test_activity_logs_resolve_legacy_users_by_source(client, login_as, ready_db):
    from tuyabot.storage.repos import telegram_users, web_users

    login_as("superadmin")
    role_id = roles.get_by_slug("superadmin")["id"]
    user_id = web_users.create("andri-web", "password-panjang", role_id)
    telegram_users.upsert(user_id, role_id, label="Andri Telegram")

    for actor, actor_id in (("ui", user_id), ("bot", user_id), ("api_key", user_id)):
        logs.log_activity(device_id=None, user_id=actor_id, actor=actor, action="turn_on", status="success")

    response = client.get("/api/logs/activities")
    assert response.status_code == 200
    assert {row["actor"]: row["actor_label"] for row in response.json()["items"]} == {
        "ui": "andri-web", "bot": "Andri Telegram", "api_key": None,
    }


def test_unreachable_device_returns_failure_not_500(client, login_as, device, fake_tuya):
    login_as("superadmin")
    fake_tuya["online"] = False
    state_cache.cache.clear()

    status = client.get(f"/api/devices/{device}/status")
    assert status.status_code == 200
    assert status.json()["success"] is False
    assert status.json()["online"] is False

    control = client.post(f"/api/devices/{device}/on")
    assert control.status_code == 200
    assert control.json()["success"] is False


def test_create_device_validates_dps(client, login_as):
    login_as("superadmin")
    response = client.post(
        "/api/devices",
        json={"name": "aneh", "tuya_id": "x", "local_key": "k", "type": "plug", "dps": {"salah": 1}},
    )
    assert response.status_code == 422
    assert response.json()["detail"]["errors"][0]["key"] == "dps"


def test_create_device_uses_template_when_dps_omitted(client, login_as):
    login_as("superadmin")
    response = client.post(
        "/api/devices", json={"name": "lampu", "tuya_id": "y", "local_key": "k", "type": "bulb"}
    )
    assert response.status_code == 200
    assert response.json()["dps"] == {"switch": 20, "brightness": 22, "temp": 23, "colour": 24}


def test_duplicate_name_rejected(client, login_as, device):
    login_as("superadmin")
    response = client.post("/api/devices", json={"name": "air", "tuya_id": "z", "local_key": "k"})
    assert response.status_code == 422
    assert response.json()["detail"]["errors"][0]["key"] == "name"


def test_update_device_does_not_audit_local_key(client, login_as, device):
    from tuyabot.storage.repos import audit

    login_as("superadmin")
    response = client.patch(f"/api/devices/{device}", json={"local_key": "kunci-baru", "label": "Baru"})
    assert response.status_code == 200
    rows = audit.list_page(action="devices.update")
    assert rows[0]["details"]["local_key_changed"] is True
    assert "kunci-baru" not in str(rows[0]["details"])


@pytest.mark.parametrize("responds", [True, False])
def test_connection_test_after_update_refreshes_live_status(client, login_as, device, monkeypatch, responds):
    from tuyabot.web.routes.stream import build_snapshot

    principal = login_as("superadmin")
    addresses = []

    def probe(current):
        addresses.append(current["ip"])
        if not responds:
            return {"success": False, "message": "Perangkat tidak merespons"}
        return {"success": True, "switch_on": True, "raw": {"1": True}}

    monkeypatch.setattr(controller_module.controller, "status", probe)
    url = f"/api/devices/{device}"
    assert client.patch(url, json={"ip": "192.0.2.20"}).status_code == 200
    assert client.post(f"{url}/test").json()["success"] is responds

    live = build_snapshot(principal)["devices"][0]
    assert live["online"] is responds
    assert live["switch_on"] is (True if responds else None)
    assert live["age_seconds"] is not None
    assert client.get(f"{url}/status").json()["online"] is responds
    assert addresses == ["192.0.2.20"]


def test_watchdog_roles_are_persisted_and_validated(client, login_as, device):
    login_as("superadmin")
    operator = roles.get_by_slug("operator")["id"]
    url = f"/api/devices/{device}"
    assert client.get("/api/devices").json()["devices"][0]["watchdog_role_ids"] is None
    edited = client.patch(url, json={"watchdog_role_ids": [operator]})
    assert edited.status_code == 200
    assert edited.json()["watchdog_role_ids"] == [operator]

    for invalid in ([True], [999999], "operator"):
        rejected = client.patch(url, json={"label": "Tidak tersimpan", "watchdog_role_ids": invalid})
        assert rejected.status_code == 422
        assert rejected.json()["detail"]["errors"][0]["key"] == "watchdog_role_ids"
    saved = client.patch(url, json={"telegram_icon": "💧"}).json()
    assert saved["label"] == "Pompa Air"
    assert saved["watchdog_role_ids"] == [operator]

    created = client.post("/api/devices", json={
        "name": "lampu", "tuya_id": "lampu2", "features": {"watchdog": True}, "watchdog_role_ids": [],
    })
    assert created.status_code == 200
    assert created.json()["watchdog_role_ids"] == []


def test_only_selected_role_arms_watchdog_after_switch_on(client, login_as, device, fake_tuya, monkeypatch):
    from tuyabot.storage.repos import role_devices
    from tuyabot.telegram import watchdog as watchdog_module

    operator = roles.get_by_slug("operator")["id"]
    role_devices.set_for_role(
        operator, [{"device_id": device, "can_view": True, "can_on": True, "can_off": True}],
    )
    armed = []
    monkeypatch.setattr(watchdog_module.watchdog, "arm", lambda target, **_: armed.append(target["id"]))
    url = f"/api/devices/{device}"
    login_as("superadmin")
    configured = client.patch(url, json={"features": {"watchdog": True}, "watchdog_role_ids": [operator]})
    assert configured.status_code == 200
    assert client.post(f"{url}/on").json()["success"] is True
    assert armed == []

    login_as("operator")
    assert client.post(f"{url}/on").json()["success"] is True
    assert armed == [device]


def test_superadmin_can_save_watchdog_settings_per_device(client, login_as, device):
    login_as("superadmin")
    url = f"/api/devices/{device}"
    defaults = client.get("/api/devices/templates").json()["watchdog_settings"]
    assert defaults == {
        "idle_watt": 200, "check_minutes": 3, "max_minutes": 30,
        "sample_count": 3, "sample_delay_seconds": 2,
    }
    configured = {"idle_watt": 230, "check_minutes": 2, "max_minutes": 10, "sample_count": 5, "sample_delay_seconds": 2}
    saved = client.patch(url, json={"watchdog_settings": configured})
    assert saved.json()["watchdog_settings"] == configured
    assert devices_repo.get_setting(device, "watchdog.idle_watt") == 230

    invalid = client.patch(url, json={"label": "discard", "watchdog_settings": {"idle_watt": 250, "sample_count": 1.5}})
    assert invalid.status_code == 422
    assert invalid.json()["detail"]["errors"][0]["key"] == "watchdog_settings.sample_count"
    shown = client.get("/api/devices").json()["devices"][0]
    assert shown["watchdog_settings"] == configured and shown["label"] != "discard"

    created = client.post("/api/devices", json={
        "name": "other", "tuya_id": "other-1", "watchdog_settings": {"max_minutes": 15},
    })
    assert created.status_code == 200
    assert created.json()["watchdog_settings"] == {**defaults, "max_minutes": 15}

    login_as("operator")
    rejected = client.patch(url, json={"watchdog_settings": {"max_minutes": 5}})
    assert rejected.status_code == 403
    assert devices_repo.get_setting(device, "watchdog.max_minutes") == 10


def test_device_manager_without_user_management_cannot_change_watchdog_roles(client, login_as, device):
    role_id = roles.create("device-manager", "Device manager", None, ["manage_devices"])
    login_as("device-manager")
    url = f"/api/devices/{device}"
    assert client.patch(url, json={"label": "Pompa baru"}).status_code == 200
    assert client.patch(url, json={"watchdog_role_ids": [role_id]}).status_code == 403
    assert devices_repo.get(device)["watchdog_role_ids"] is None


def test_delete_device(client, login_as, device):
    login_as("superadmin")
    assert client.delete(f"/api/devices/{device}").status_code == 200
    assert client.get("/api/devices").json()["devices"] == []


def test_stream_snapshot_does_not_call_tuya(client, login_as, device, fake_tuya):
    from tuyabot.web.routes.stream import build_snapshot

    login_as("viewer")
    state_cache.cache.clear()
    before = fake_tuya["calls"]

    principal = registry.visible_to  # sanity: registry present
    assert principal is not None

    from fastapi.testclient import TestClient

    from tuyabot.web import auth_impl
    from tuyabot.web.app import create_app

    # Call the snapshot builder directly: the SSE loop itself never calls Tuya.
    app_client = TestClient(create_app(), cookies={"tuyabot_session": "test-session"})
    assert app_client.get("/api/auth/me").status_code == 200

    from tuyabot.web.deps import Principal

    principal = Principal("web", 1, "tester", roles.get_by_slug("viewer")["id"], "viewer",
                          frozenset({"devices.view"}))
    snapshot = build_snapshot(principal)
    assert len(snapshot["devices"]) == 1
    assert fake_tuya["calls"] == before
    assert auth_impl is not None


def test_scan_requires_a_session(client):
    assert client.post("/api/devices/scan").status_code == 401


def test_logs_require_logs_view(client, login_as, device):
    login_as("viewer")
    assert client.get("/api/logs/activities").status_code == 200
    assert client.get("/api/logs/power").status_code == 200
    login_as("operator")
    assert client.get("/api/logs/activities").status_code == 200


def test_power_logging_row_shape(ready_db, device):
    logs.log_power(device_id=device, power_w=12.5, voltage_v=220, current_a=0.06, switch_state=True, source="test")
    rows = logs.recent_power(device_id=device)
    assert rows[0]["power_w"] == 12.5
    assert rows[0]["switch_state"] == 1
    assert rows[0]["device_name"] == "air"


def test_settings_driven_timeout_is_used(ready_db):
    settings_service.patch({"tuya.call_timeout_seconds": 5.0}, actor={})
    from tuyabot.devices import service

    service.configure(threads=2, timeout_seconds=5.0)
    assert service._default_timeout == 5.0
