"""The person's own notifications, preferences and broadcast banners (006 T25; FR-006-36, 39,
40; AC-006-13)."""

from datetime import timedelta

from getaudits_shared.ids import new_id

from .conftest import DIRECTORY, NOW

ME = "/api/notifications/me"
ADA, BOB = "2" * 32, "3" * 32
ADMIN = (
    "notification_setting:portal:view",
    "notification_setting:portal:create",
    "notification_setting:portal:edit",
    "notification_setting:portal:archive",
)


def add_item(db_rows, tenant, user, title="Hello", age=timedelta(0), read=False) -> str:
    item_id = new_id()
    db_rows(
        tenant,
        "INSERT INTO notifications.items (tenant_id, id, user_id, key, title, link, read_at,"
        " created_at) VALUES (%s, %s, %s, 'action_assigned', %s, '/actions/x', %s, %s)",
        (tenant, item_id, user, title, NOW if read else None, NOW - age),
    )
    return item_id


def test_list_count_and_mark_read_are_per_person(api, tenant, db_rows):
    first = add_item(db_rows, tenant, ADA, "First", age=timedelta(hours=2))
    add_item(db_rows, tenant, ADA, "Second", age=timedelta(hours=1))
    add_item(db_rows, tenant, ADA, "Old", age=timedelta(days=91))
    add_item(db_rows, tenant, ADA, "Seen", read=True)
    add_item(db_rows, tenant, BOB, "Bob's")
    ada = api.as_user(tenant, (), user_id=ADA)

    assert api.client.get(f"{ME}/unread-count", headers=ada).json() == {"count": 2}
    page = api.client.get(f"{ME}/notifications", headers=ada).json()
    assert [i["title"] for i in page["items"]] == ["Seen", "Second", "First"]
    assert page["total"] == 3 and page["items"][0]["read"] is True
    unread = api.client.get(f"{ME}/notifications", params={"unread": True}, headers=ada).json()
    assert [i["title"] for i in unread["items"]] == ["Second", "First"]

    marked = api.client.post(f"{ME}/notifications/{first}/read", headers=ada)
    assert marked.status_code == 200 and marked.json()["read"] is True
    assert api.client.get(f"{ME}/unread-count", headers=ada).json() == {"count": 1}
    # Bob cannot read or mark Ada's.
    bob = api.as_user(tenant, (), user_id=BOB)
    assert api.client.post(f"{ME}/notifications/{first}/read", headers=bob).status_code == 404
    all_read = api.client.post(f"{ME}/notifications/read-all", headers=ada).json()
    assert all_read == {"updated": 1}
    assert api.client.get(f"{ME}/unread-count", headers=bob).json() == {"count": 1}


def test_preferences_list_only_user_controlled_and_can_be_turned_off(api, tenant, db_rows):
    admin = api.as_user(tenant, ADMIN)
    api.client.put(
        "/api/notifications/system-notifications/action_overdue",
        json={"enabled": True, "channels": ["email"], "userControlled": False},
        headers=admin,
    )
    ada = api.as_user(tenant, (), user_id=ADA)
    keys = {p["key"]: p for p in api.client.get(f"{ME}/preferences", headers=ada).json()["items"]}
    assert "action_overdue" not in keys and keys["action_assigned"]["on"] is True

    off = api.client.put(f"{ME}/preferences/action_assigned", json={"on": False}, headers=ada)
    assert off.status_code == 200 and off.json()["on"] is False
    stored = db_rows(tenant, "SELECT user_id, key, off FROM notifications.preferences")
    assert stored == [{"user_id": ADA, "key": "action_assigned", "off": True}]
    again = api.client.get(f"{ME}/preferences", headers=ada).json()["items"]
    assert next(p for p in again if p["key"] == "action_assigned")["on"] is False

    refused = api.client.put(f"{ME}/preferences/action_overdue", json={"on": False}, headers=ada)
    assert refused.status_code == 409
    assert refused.json()["error"]["code"] == "not_user_controlled"
    assert (
        api.client.put(f"{ME}/preferences/nope", json={"on": False}, headers=ada).status_code == 404
    )


def new_broadcast(api, tenant, **over) -> dict:
    r = api.client.post(
        "/api/notifications/broadcasts",
        json={
            "message": "Fire drill at 3pm",
            "startsAt": (NOW - timedelta(hours=1)).isoformat(),
            "endsAt": (NOW + timedelta(hours=8)).isoformat(),
            **over,
        },
        headers=api.as_user(tenant, ADMIN),
    )
    assert r.status_code == 201, r.text
    return r.json()


def test_ac_006_13_banner_until_acknowledged_with_the_percentage(api, tenant):
    DIRECTORY.everyone = [ADA, BOB]
    made = new_broadcast(api, tenant)
    assert made["status"] == "active" and made["acknowledgedPercent"] == 0.0
    assert made["audienceSize"] == 2

    ada = api.as_user(tenant, (), user_id=ADA)
    banners = api.client.get(f"{ME}/broadcasts", headers=ada).json()["items"]
    assert [b["message"] for b in banners] == ["Fire drill at 3pm"]
    ack = api.client.post(f"{ME}/broadcasts/{made['id']}/acknowledge", headers=ada)
    assert ack.status_code == 204
    assert api.client.get(f"{ME}/broadcasts", headers=ada).json()["items"] == []
    listed = api.client.get(
        "/api/notifications/broadcasts", headers=api.as_user(tenant, ADMIN)
    ).json()["items"]
    assert listed[0]["acknowledged"] == 1 and listed[0]["acknowledgedPercent"] == 50.0


def test_daily_broadcast_returns_the_next_day(api, tenant, db_rows):
    DIRECTORY.everyone = [ADA]
    made = new_broadcast(
        api, tenant, frequency="daily", endsAt=(NOW + timedelta(days=3)).isoformat()
    )
    db_rows(
        tenant,
        "INSERT INTO notifications.broadcast_acks (tenant_id, broadcast_id, user_id,"
        " acknowledged_at) VALUES (%s, %s, %s, %s)",
        (tenant, made["id"], ADA, NOW - timedelta(days=1)),
    )
    ada = api.as_user(tenant, (), user_id=ADA)
    assert len(api.client.get(f"{ME}/broadcasts", headers=ada).json()["items"]) == 1


def test_audience_by_role_and_unreachable_platform(api, tenant):
    role = new_id()
    DIRECTORY.by_role = {role: [BOB]}
    new_broadcast(api, tenant, audience={"roles": [role]})
    ada = api.as_user(tenant, (), user_id=ADA)
    bob = api.as_user(tenant, (), user_id=BOB)
    assert api.client.get(f"{ME}/broadcasts", headers=ada).json()["items"] == []
    assert len(api.client.get(f"{ME}/broadcasts", headers=bob).json()["items"]) == 1
    DIRECTORY.down = True
    try:
        assert api.client.get(f"{ME}/broadcasts", headers=bob).json()["items"] == []
        listed = api.client.get(
            "/api/notifications/broadcasts", headers=api.as_user(tenant, ADMIN)
        ).json()["items"]
        assert listed[0]["audienceSize"] is None and listed[0]["acknowledgedPercent"] is None
    finally:
        DIRECTORY.down = False


def test_scheduled_ended_and_archived_broadcasts_do_not_show(api, tenant):
    DIRECTORY.everyone = [ADA]
    later = new_broadcast(
        api,
        tenant,
        startsAt=(NOW + timedelta(days=1)).isoformat(),
        endsAt=(NOW + timedelta(days=2)).isoformat(),
    )
    assert later["status"] == "scheduled"
    gone = new_broadcast(api, tenant)
    admin = api.as_user(tenant, ADMIN)
    archived = api.client.post(f"/api/notifications/broadcasts/{gone['id']}/archive", headers=admin)
    assert archived.json()["status"] == "archived"
    ada = api.as_user(tenant, (), user_id=ADA)
    assert api.client.get(f"{ME}/broadcasts", headers=ada).json()["items"] == []
    bad = api.client.post(
        "/api/notifications/broadcasts",
        json={"message": "x", "startsAt": NOW.isoformat(), "endsAt": NOW.isoformat()},
        headers=admin,
    )
    assert bad.status_code == 422 and bad.json()["error"]["code"] == "ends_before_start"
    reader = api.as_user(tenant)
    assert (
        api.client.post(
            "/api/notifications/broadcasts",
            json={"message": "x", "startsAt": NOW.isoformat(), "endsAt": NOW.isoformat()},
            headers=reader,
        ).status_code
        == 403
    )
