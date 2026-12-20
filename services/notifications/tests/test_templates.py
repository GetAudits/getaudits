"""Email templates API (006 T23; FR-006-32; BR-006-06; AC-006-12)."""

from getaudits_shared.ids import new_id

BASE = "/api/notifications/templates"
VIEW = "notification_setting:portal:view"
CREATE = "notification_setting:portal:create"
EDIT = "notification_setting:portal:edit"
ARCHIVE = "notification_setting:portal:archive"
ADMIN = (VIEW, CREATE, EDIT, ARCHIVE)


def new_template(api, tenant, name="Weekly notice", body="Score {{score}} at {{location}}"):
    r = api.client.post(
        BASE,
        json={"name": name, "subject": "Audit {{report_no}}", "body": body},
        headers=api.as_user(tenant, ADMIN),
    )
    assert r.status_code == 201, r.text
    return r.json()


def test_first_list_makes_the_two_defaults_once(api, tenant):
    h = api.as_user(tenant)
    first = api.client.get(BASE, headers=h).json()["items"]
    assert sorted(t["defaultKey"] for t in first) == ["completion", "critical"]
    assert {t["name"] for t in first} == {"Completion notice", "Critical findings alert"}
    again = api.client.get(BASE, headers=h).json()["items"]
    assert [t["id"] for t in again] == [t["id"] for t in first]


def test_create_edit_archive_and_restore_with_the_activity_log(api, tenant, db_rows):
    made = new_template(api, tenant)
    assert made["version"] == 1 and made["defaultKey"] is None
    h = api.as_user(tenant, ADMIN)
    edited = api.client.put(
        f"{BASE}/{made['id']}",
        json={"name": "Weekly", "subject": "S {{rating}}", "body": "B", "version": 1},
        headers=h,
    )
    assert edited.status_code == 200, edited.text
    assert edited.json()["version"] == 2 and edited.json()["name"] == "Weekly"
    stale = api.client.put(
        f"{BASE}/{made['id']}",
        json={"name": "Weekly", "subject": "S", "body": "B", "version": 1},
        headers=h,
    )
    assert stale.status_code == 409 and stale.json()["error"]["code"] == "version_conflict"
    archived = api.client.post(f"{BASE}/{made['id']}/archive", headers=h).json()
    assert archived["archived"] is True
    listed = api.client.get(BASE, params={"archived": True}, headers=h).json()["items"]
    assert [t["id"] for t in listed] == [made["id"]]
    restored = api.client.post(f"{BASE}/{made['id']}/restore", headers=h).json()
    assert restored["archived"] is False
    actions = [
        r["action"]
        for r in db_rows(
            tenant,
            "SELECT action FROM notifications.activity_log WHERE entity_id = %s",
            (made["id"],),
        )
    ]
    assert sorted(actions) == ["archive", "create", "restore", "update"]


def test_unknown_placeholders_are_refused(api, tenant):
    r = api.client.post(
        BASE,
        json={"name": "Bad", "subject": "{{nope}}", "body": "Hi {{name}}"},
        headers=api.as_user(tenant, ADMIN),
    )
    assert r.status_code == 422
    body = r.json()["error"]
    assert body["code"] == "unknown_placeholder"
    assert body["details"] == {"unknown": ["nope", "name"]}


def test_active_names_are_unique_ignoring_case(api, tenant):
    new_template(api, tenant, "Monthly")
    r = api.client.post(
        BASE,
        json={"name": "monthly", "subject": "S", "body": "B"},
        headers=api.as_user(tenant, ADMIN),
    )
    assert r.status_code == 409 and r.json()["error"]["code"] == "duplicate_name"


def test_a_template_an_active_rule_uses_cannot_be_archived(api, tenant, db_rows):
    made = new_template(api, tenant)
    db_rows(
        tenant,
        "INSERT INTO notifications.distribution_rules (tenant_id, id, name, template_id)"
        " VALUES (%s, %s, 'Rule', %s)",
        (tenant, new_id(), made["id"]),
    )
    r = api.client.post(f"{BASE}/{made['id']}/archive", headers=api.as_user(tenant, ADMIN))
    assert r.status_code == 409 and r.json()["error"]["code"] == "template_in_use"


def test_preview_fills_sample_values_escaped(api, tenant):
    r = api.client.post(
        f"{BASE}/preview",
        json={"subject": "Audit {{report_no}}", "body": "<i>{{location}}</i>"},
        headers=api.as_user(tenant),
    )
    assert r.status_code == 200
    out = r.json()
    assert out["subject"] == "Audit AUD-000001"
    assert out["text"] == "<i>Sample site</i>"
    assert "&lt;i&gt;Sample site&lt;/i&gt;" in out["html"]


def test_placeholders_are_listed(api, tenant):
    r = api.client.get(f"{BASE}/placeholders", headers=api.as_user(tenant))
    keys = [p["key"] for p in r.json()["items"]]
    assert keys[:3] == ["audit_date", "location_code", "location"]
    assert "report_link" in keys


def test_each_change_needs_its_action(api, tenant):
    made = new_template(api, tenant)
    viewer = api.as_user(tenant)
    assert (
        api.client.post(
            BASE, json={"name": "X", "subject": "S", "body": "B"}, headers=viewer
        ).status_code
        == 403
    )
    edit = {"name": "X", "subject": "S", "body": "B", "version": 1}
    assert api.client.put(f"{BASE}/{made['id']}", json=edit, headers=viewer).status_code == 403
    assert api.client.post(f"{BASE}/{made['id']}/archive", headers=viewer).status_code == 403
    nobody = api.as_user(tenant, ())
    assert api.client.get(BASE, headers=nobody).status_code == 403


def test_another_tenant_never_sees_a_template(api, tenant):
    """AC-006-12."""
    made = new_template(api, tenant)
    other = api.as_user(new_id(), ADMIN)
    assert api.client.get(f"{BASE}/{made['id']}", headers=other).status_code == 404
    edit = {"name": "X", "subject": "S", "body": "B", "version": 1}
    assert api.client.put(f"{BASE}/{made['id']}", json=edit, headers=other).status_code == 404
    names = {t["name"] for t in api.client.get(BASE, headers=other).json()["items"]}
    assert "Weekly notice" not in names


def test_a_bad_id_is_404(api, tenant):
    r = api.client.get(f"{BASE}/not-an-id", headers=api.as_user(tenant))
    assert r.status_code == 404
