"""Distribution rules API (006 T24; FR-006-31; AC-006-12)."""

from getaudits_shared.ids import new_id

BASE = "/api/notifications/distribution-rules"
RULES = (
    "distribution:portal:view",
    "distribution:portal:create",
    "distribution:portal:edit",
    "distribution:portal:archive",
)
ADMIN = (
    "notification_setting:portal:view",
    "notification_setting:portal:create",
    "notification_setting:portal:edit",
    "notification_setting:portal:archive",
)


def headers(api, tenant, distribution=RULES):
    return api.as_user(tenant, ADMIN, distribution=distribution)


def template_id(api, tenant) -> str:
    items = api.client.get("/api/notifications/templates", headers=headers(api, tenant)).json()
    return next(t["id"] for t in items["items"] if t["defaultKey"] == "completion")


def body(api, tenant, **over):
    return {
        "name": "Fire safety to managers",
        "checklistIds": ["c" * 32],
        "locationIds": [],
        "recipients": {"users": ["2" * 32, "3" * 32], "emails": [" Owner@Example.TEST "]},
        "templateId": template_id(api, tenant),
        **over,
    }


def test_create_read_edit_archive_restore_with_log(api, tenant, db_rows):
    h = headers(api, tenant)
    made = api.client.post(BASE, json=body(api, tenant), headers=h)
    assert made.status_code == 201, made.text
    rule = made.json()
    assert rule["recipients"]["emails"] == ["owner@example.test"]
    assert rule["templateName"] == "Completion notice" and rule["active"] and rule["version"] == 1

    edited = api.client.put(
        f"{BASE}/{rule['id']}",
        json={**body(api, tenant, name="Renamed", active=False), "version": 1},
        headers=h,
    )
    assert edited.status_code == 200, edited.text
    assert edited.json()["name"] == "Renamed" and edited.json()["version"] == 2

    stale = api.client.put(
        f"{BASE}/{rule['id']}", json={**body(api, tenant), "version": 1}, headers=h
    )
    assert stale.status_code == 409 and stale.json()["error"]["code"] == "version_conflict"

    assert api.client.post(f"{BASE}/{rule['id']}/archive", headers=h).json()["archived"]
    assert api.client.get(BASE, headers=h).json()["items"] == []
    archived = api.client.get(BASE, params={"archived": True}, headers=h).json()["items"]
    assert [r["id"] for r in archived] == [rule["id"]]
    assert not api.client.post(f"{BASE}/{rule['id']}/restore", headers=h).json()["archived"]

    actions = [
        r["action"]
        for r in db_rows(
            tenant,
            "SELECT action FROM notifications.activity_log WHERE entity_id = %s ORDER BY at, id",
            (rule["id"],),
        )
    ]
    assert sorted(actions) == ["archive", "create", "restore", "update"]


def test_refuses_no_recipients_unknown_template_and_bad_addresses(api, tenant):
    h = headers(api, tenant)
    none = api.client.post(BASE, json=body(api, tenant, recipients={}), headers=h)
    assert none.status_code == 422 and none.json()["error"]["code"] == "no_recipients"
    unknown = api.client.post(BASE, json=body(api, tenant, templateId=new_id()), headers=h)
    assert unknown.status_code == 422 and unknown.json()["error"]["code"] == "unknown_template"
    bad = api.client.post(
        BASE, json=body(api, tenant, recipients={"emails": ["not an address"]}), headers=h
    )
    assert bad.status_code == 422


def test_needs_the_distribution_actions(api, tenant):
    reader = headers(api, tenant, distribution=("distribution:portal:view",))
    assert api.client.get(BASE, headers=reader).status_code == 200
    refused = api.client.post(BASE, json=body(api, tenant), headers=reader)
    assert refused.status_code == 403
    # Notification settings alone do not give distribution rules.
    none = api.as_user(tenant, ADMIN)
    assert api.client.get(BASE, headers=none).status_code == 403


def test_another_tenant_cannot_see_a_rule(api, tenant):
    rule = api.client.post(BASE, json=body(api, tenant), headers=headers(api, tenant)).json()
    other = new_id()
    r = api.client.get(f"{BASE}/{rule['id']}", headers=headers(api, other))
    assert r.status_code == 404
