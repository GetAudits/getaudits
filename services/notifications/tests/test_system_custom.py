"""System and custom notifications API (006 T24; FR-006-34, 35; AC-006-12)."""

from getaudits_shared.ids import new_id

SYSTEM = "/api/notifications/system-notifications"
CUSTOM = "/api/notifications/custom-notifications"
VIEW = "notification_setting:portal:view"
ADMIN = (
    VIEW,
    "notification_setting:portal:create",
    "notification_setting:portal:edit",
    "notification_setting:portal:archive",
)


def test_system_notifications_default_on_and_can_be_changed(api, tenant, db_rows):
    h = api.as_user(tenant, ADMIN)
    items = api.client.get(SYSTEM, headers=h).json()["items"]
    keys = [i["key"] for i in items]
    assert "action_assigned" in keys and "schedule_missed" in keys and len(keys) == 11
    first = next(i for i in items if i["key"] == "action_assigned")
    assert first["enabled"] and first["channels"] == ["in_app", "email"] and first["userControlled"]

    changed = api.client.put(
        f"{SYSTEM}/action_assigned",
        json={"enabled": True, "channels": ["email"], "userControlled": False},
        headers=h,
    )
    assert changed.status_code == 200, changed.text
    assert changed.json()["channels"] == ["email"] and not changed.json()["userControlled"]
    again = api.client.get(SYSTEM, headers=api.as_user(tenant)).json()["items"]
    assert next(i for i in again if i["key"] == "action_assigned")["channels"] == ["email"]
    logged = db_rows(
        tenant,
        "SELECT action FROM notifications.activity_log WHERE entity_type = 'system_notification'",
    )
    assert [r["action"] for r in logged] == ["update"]


def test_system_refuses_unknown_keys_no_channels_and_readers(api, tenant):
    h = api.as_user(tenant, ADMIN)
    on = {"enabled": True, "channels": [], "userControlled": True}
    assert api.client.put(f"{SYSTEM}/nope", json=on, headers=h).status_code == 404
    empty = api.client.put(f"{SYSTEM}/action_overdue", json=on, headers=h)
    assert empty.status_code == 422 and empty.json()["error"]["code"] == "no_channels"
    off = {"enabled": False, "channels": [], "userControlled": True}
    assert api.client.put(f"{SYSTEM}/action_overdue", json=off, headers=h).status_code == 200
    reader = api.as_user(tenant)
    assert api.client.put(f"{SYSTEM}/action_overdue", json=off, headers=reader).status_code == 403


def custom(**over):
    return {
        "name": "Score below 70",
        "feature": "audits",
        "trigger": {"type": "score_below", "value": 70},
        "scope": {"locationIds": ["b" * 32]},
        "recipients": {"users": ["2" * 32]},
        "channels": ["in_app", "email"],
        **over,
    }


def test_custom_notification_lifecycle(api, tenant):
    h = api.as_user(tenant, ADMIN)
    made = api.client.post(CUSTOM, json=custom(), headers=h)
    assert made.status_code == 201, made.text
    item = made.json()
    assert item["trigger"] == {"type": "score_below", "value": 70, "questionIds": [], "days": None}
    assert item["scope"]["locationIds"] == ["b" * 32] and item["escalation"] is None

    action = custom(
        name="Overdue three days",
        feature="actions",
        trigger={"type": "overdue_days", "days": 3},
        escalation={"afterHours": 24, "recipients": {"roles": ["4" * 32]}},
    )
    made2 = api.client.post(CUSTOM, json=action, headers=h)
    assert made2.status_code == 201, made2.text
    assert made2.json()["escalation"]["afterHours"] == 24

    edited = api.client.put(
        f"{CUSTOM}/{item['id']}", json={**custom(enabled=False), "version": 1}, headers=h
    )
    assert edited.status_code == 200 and not edited.json()["enabled"]
    assert api.client.post(f"{CUSTOM}/{item['id']}/archive", headers=h).json()["archived"]
    names = [i["name"] for i in api.client.get(CUSTOM, headers=h).json()["items"]]
    assert names == ["Overdue three days"]


def test_custom_refuses_mismatched_parts(api, tenant):
    h = api.as_user(tenant, ADMIN)
    cases = {
        "trigger_feature": custom(feature="actions"),
        "missing_questions": custom(trigger={"type": "failed_question"}),
        "emails_not_allowed": custom(recipients={"emails": ["a@example.test"]}),
        "no_recipients": custom(recipients={}),
        "escalation_feature": custom(
            escalation={"afterHours": 2, "recipients": {"users": ["2" * 32]}}
        ),
    }
    for code, payload in cases.items():
        r = api.client.post(CUSTOM, json=payload, headers=h)
        assert r.status_code == 422, (code, r.text)
        assert r.json()["error"]["code"] == code
    assert api.client.post(CUSTOM, json=custom(channels=[]), headers=h).status_code == 422


def test_custom_is_per_tenant_and_needs_create(api, tenant):
    item = api.client.post(CUSTOM, json=custom(), headers=api.as_user(tenant, ADMIN)).json()
    assert api.client.post(CUSTOM, json=custom(), headers=api.as_user(tenant)).status_code == 403
    other = api.as_user(new_id(), ADMIN)
    assert api.client.get(f"{CUSTOM}/{item['id']}", headers=other).status_code == 404
