"""Delivery log, CSV and channels (006 T25; FR-006-37, 38; AC-006-12)."""

from datetime import timedelta

from getaudits_shared.ids import new_id

from .conftest import NOW

ADMIN = (
    "notification_setting:portal:view",
    "notification_setting:portal:create",
    "notification_setting:portal:edit",
)


def add(
    db_rows,
    tenant,
    recipient,
    *,
    feature="actions",
    channel="email",
    status="sent",
    name="Action assigned",
    age=timedelta(hours=1),
    reason=None,
    who=None,
):
    db_rows(
        tenant,
        "INSERT INTO notifications.deliveries (tenant_id, id, key, feature, name, recipient,"
        " recipient_name, channel, status, reason, event_id, created_at)"
        " VALUES (%s, %s, 'k', %s, %s, %s, %s, %s, %s, %s, %s, %s)",
        (
            tenant,
            new_id(),
            feature,
            name,
            recipient,
            who,
            channel,
            status,
            reason,
            new_id(),
            NOW - age,
        ),
    )


def test_filters_period_search_and_paging(api, tenant, db_rows):
    add(db_rows, tenant, "ada@example.test", who="Ada Lovelace")
    add(db_rows, tenant, "bob@example.test", status="bounced", reason="550", age=timedelta(days=2))
    add(
        db_rows,
        tenant,
        "2" * 32,
        channel="in_app",
        status="delivered",
        feature="schedules",
        name="Schedule missed",
        age=timedelta(minutes=30),
    )
    add(db_rows, tenant, "old@example.test", age=timedelta(days=40))
    h = api.as_user(tenant, ADMIN)
    base = "/api/notifications/deliveries"

    page = api.client.get(base, headers=h).json()
    assert page["total"] == 3
    assert page["items"][0]["recipient"] == "2" * 32  # newest first
    ninety = api.client.get(base, params={"period": 90}, headers=h).json()
    assert ninety["total"] == 4
    bounced = api.client.get(base, params={"status": "bounced"}, headers=h).json()["items"]
    assert [(d["recipient"], d["reason"]) for d in bounced] == [("bob@example.test", "550")]
    inapp = api.client.get(base, params={"channel": "in_app"}, headers=h).json()["items"]
    assert [d["name"] for d in inapp] == ["Schedule missed"]
    by_name = api.client.get(base, params={"search": "lovelace"}, headers=h).json()["items"]
    assert [d["recipient"] for d in by_name] == ["ada@example.test"]
    wild = api.client.get(base, params={"search": "%"}, headers=h).json()
    assert wild["total"] == 0
    small = api.client.get(base, params={"size": 2, "page": 2}, headers=h).json()
    assert small["totalPages"] == 2 and len(small["items"]) == 1
    assert api.client.get(base, params={"period": 5}, headers=h).status_code == 422


def test_csv_holds_the_filtered_rows(api, tenant, db_rows):
    add(db_rows, tenant, "ada@example.test", who="Ada Lovelace")
    add(db_rows, tenant, "=cmd@example.test", status="failed", reason="Email is not configured")
    r = api.client.get(
        "/api/notifications/deliveries/export",
        params={"status": "failed"},
        headers=api.as_user(tenant, ADMIN),
    )
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    lines = r.content.decode("utf-8-sig").strip().splitlines()
    assert lines[0].startswith("Time (UTC),Notification,Feature,Recipient")
    assert len(lines) == 2 and "'=cmd@example.test" in lines[1]  # formula cells neutralised


def test_needs_view_and_is_per_tenant(api, tenant, db_rows):
    add(db_rows, tenant, "ada@example.test")
    none = api.as_user(tenant, ())
    assert api.client.get("/api/notifications/deliveries", headers=none).status_code == 403
    other = api.as_user(new_id(), ADMIN)
    assert api.client.get("/api/notifications/deliveries", headers=other).json()["total"] == 0


def test_channels_count_enabled_notifications(api, tenant):
    h = api.as_user(tenant, ADMIN)
    items = {
        c["channel"]: c
        for c in api.client.get("/api/notifications/channels", headers=h).json()["items"]
    }
    # Fifteen system notifications (009 adds two, 010 one, 019 one) on both channels; email is on.
    assert items["in_app"] == {"channel": "in_app", "enabled": True, "notifications": 15}
    assert items["email"]["enabled"] is True and items["email"]["notifications"] == 15
    api.client.put(
        "/api/notifications/system-notifications/action_closed",
        json={"enabled": False, "channels": [], "userControlled": True},
        headers=h,
    )
    api.client.post(
        "/api/notifications/custom-notifications",
        json={
            "name": "Low score",
            "feature": "audits",
            "trigger": {"type": "score_below", "value": 50},
            "recipients": {"users": ["2" * 32]},
            "channels": ["email"],
        },
        headers=h,
    )
    items = {
        c["channel"]: c
        for c in api.client.get("/api/notifications/channels", headers=h).json()["items"]
    }
    assert items["in_app"]["notifications"] == 14 and items["email"]["notifications"] == 15
