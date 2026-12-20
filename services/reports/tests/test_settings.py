"""Report settings, logos and preview (006 T21; FR-006-27; AC-006-14; plan A16)."""

from datetime import timedelta
from urllib.parse import urlsplit

from getaudits_reports.consumer_app import make_handlers
from getaudits_shared.events import Event
from getaudits_shared.ids import new_id

from .conftest import NOW
from .test_report_files import reports_of, submit
from .test_reports import AT, CHECKLIST, hid

EDIT = ("report:portal:view", "report:portal:create", "report:portal:edit")
FULL = (*EDIT, "report:portal:archive")
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 64


def headers(api, tenant, actions=FULL, **scope):
    return api.as_user(tenant, actions, **scope)


def put_settings(api, tenant, body, checklist=None, **grant):
    path = f"/api/reports/settings/checklists/{checklist}" if checklist else "/api/reports/settings"
    return api.client.put(path, json=body, headers=headers(api, tenant, **grant))


def add_logo(api, tenant, blobs, data=PNG, content_type="image/png") -> dict:
    h = headers(api, tenant)
    r = api.client.post(
        "/api/reports/logos",
        json={"fileName": "logo.png", "contentType": content_type, "size": len(data)},
        headers=h,
    )
    assert r.status_code == 201, r.text
    created = r.json()
    assert created["upload"]["fields"]["Content-Type"] == content_type
    blobs.write(created["upload"]["fields"]["key"], data)
    r = api.client.post(f"/api/reports/logos/{created['logo']['id']}/complete", headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def outbox(db_rows, tenant, kind):
    rows = db_rows(tenant, "SELECT kind, data FROM reports.outbox ORDER BY created_at")
    found = [r["data"]["data"] for r in rows if r["kind"] == kind]
    # Rows made at the same clock time have no order of their own: settings by version.
    return (
        sorted(found, key=lambda d: d.get("version", 0)) if kind.startswith("report.s") else found
    )


def test_defaults_until_settings_are_saved(api, tenant):
    r = api.client.get(
        "/api/reports/settings", headers=headers(api, tenant, ("report:portal:view",))
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert (body["version"], body["isDefault"], body["checklistId"]) == (1, True, None)
    assert body["settings"]["title"] == "Audit report"
    assert body["settings"]["parts"][0] == "header"


def test_saving_tenant_settings_logs_bumps_version_and_asks_for_new_pdfs(api, tenant, db_rows):
    body = {
        "title": "Site inspection",
        "parts": ["header", "summary", "confidentiality"],
        "confidentiality": {"enabled": True, "text": "For internal use only."},
    }
    r = put_settings(api, tenant, body)
    assert r.status_code == 200, r.text
    saved = r.json()
    assert (saved["version"], saved["isDefault"]) == (2, False)
    assert saved["settings"]["parts"] == ["header", "summary", "confidentiality"]
    r = put_settings(api, tenant, {**body, "title": "Inspection"})
    assert r.json()["version"] == 3
    [log1, log2] = db_rows(
        tenant, "SELECT action, entity_type, user_name FROM reports.activity_log ORDER BY at, id"
    )
    assert {log1["action"], log2["action"]} == {"update"}
    assert log1["entity_type"] == "report_settings" and log1["user_name"] == "Ada Lovelace"
    changed = outbox(db_rows, tenant, "report.settings_changed")
    assert [c["version"] for c in changed] == [2, 3]
    assert all(c["checklist_id"] is None for c in changed)


def test_settings_input_is_checked(api, tenant):
    bad = [
        {"title": ""},
        {"title": "x" * 121},
        {"parts": []},
        {"parts": ["header", "header"]},
        {"parts": ["header", "cover"]},
        {"confidentiality": {"enabled": True, "text": "x" * 2001}},
        {"logos": {"primary": {"logoId": "not-an-id"}}},
    ]
    for body in bad:
        r = put_settings(api, tenant, body)
        assert r.status_code == 422, (body, r.text)
    r = put_settings(api, tenant, {"logos": {"primary": {"logoId": hid(9)}}})
    assert r.status_code == 422 and r.json()["error"]["code"] == "unknown_logo"


def test_settings_need_edit_access_without_limits(api, tenant):
    body = {"title": "Mine"}
    r = put_settings(api, tenant, body, actions=("report:portal:view",))
    assert r.status_code == 403
    # A capsule limited to some locations may not change every report of the tenant.
    r = put_settings(api, tenant, body, location_ids=[hid(5)])
    assert r.status_code == 403 and r.json()["error"]["code"] == "out_of_scope"


def test_a_checklist_override_wins_and_removing_it_falls_back(api, tenant, db_rows):
    put_settings(api, tenant, {"title": "Tenant title"})
    r = put_settings(api, tenant, {"title": "Fire report"}, checklist=CHECKLIST)
    assert r.status_code == 200, r.text
    assert (r.json()["checklistId"], r.json()["version"]) == (CHECKLIST, 1)
    h = headers(api, tenant)
    got = api.client.get(f"/api/reports/settings/checklists/{CHECKLIST}", headers=h).json()
    assert (got["settings"]["title"], got["inherited"]) == ("Fire report", False)
    listed = api.client.get("/api/reports/settings/checklists", headers=h).json()
    assert [x["checklistId"] for x in listed["items"]] == [CHECKLIST]
    r = api.client.post(f"/api/reports/settings/checklists/{CHECKLIST}/remove", headers=h)
    assert r.status_code == 200, r.text
    got = api.client.get(f"/api/reports/settings/checklists/{CHECKLIST}", headers=h).json()
    assert (got["settings"]["title"], got["inherited"]) == ("Tenant title", True)
    assert api.client.get("/api/reports/settings/checklists", headers=h).json()["items"] == []
    # Saving it again continues its version.
    r = put_settings(api, tenant, {"title": "Fire report 2"}, checklist=CHECKLIST)
    assert r.json()["version"] == 3
    changed = outbox(db_rows, tenant, "report.settings_changed")
    assert [c["version"] for c in changed if c["checklist_id"] == CHECKLIST] == [1, 2, 3]
    assert [c["version"] for c in changed if c["checklist_id"] is None] == [2]


def test_checklist_override_needs_reach_to_the_checklist(api, tenant):
    r = put_settings(api, tenant, {"title": "x"}, checklist=CHECKLIST, checklist_ids=[hid(77)])
    assert r.status_code == 403
    r = put_settings(api, tenant, {"title": "x"}, checklist=CHECKLIST, checklist_ids=[CHECKLIST])
    assert r.status_code == 200
    r = api.client.post(
        f"/api/reports/settings/checklists/{CHECKLIST}/remove",
        headers=headers(api, tenant, EDIT),
    )
    assert r.status_code == 403


def test_logo_upload_is_checked_by_content(api, tenant, blobs):
    logo = add_logo(api, tenant, blobs)
    assert (logo["state"], logo["contentType"], logo["fileName"]) == (
        "stored",
        "image/png",
        "logo.png",
    )
    h = headers(api, tenant)
    # Declared JPEG, sent PNG: refused and removed.
    r = api.client.post(
        "/api/reports/logos",
        json={"fileName": "x.jpg", "contentType": "image/jpeg", "size": len(PNG)},
        headers=h,
    )
    created = r.json()
    blobs.write(created["upload"]["fields"]["key"], PNG)
    r = api.client.post(f"/api/reports/logos/{created['logo']['id']}/complete", headers=h)
    assert r.status_code == 422 and r.json()["error"]["code"] == "unsupported_file"
    for body in (
        {"fileName": "x.gif", "contentType": "image/gif", "size": 10},
        {"fileName": "x.png", "contentType": "image/png", "size": 1024 * 1024 + 1},
    ):
        assert api.client.post("/api/reports/logos", json=body, headers=h).status_code == 422
    listed = api.client.get("/api/reports/logos", headers=h).json()
    assert [x["id"] for x in listed["items"]] == [logo["id"]]
    link = api.client.get(f"/api/reports/logos/{logo['id']}/link", headers=h).json()
    parts = urlsplit(link["url"])
    assert api.client.get(f"{parts.path}?{parts.query}").content == PNG


def test_a_logo_in_use_cannot_be_archived(api, tenant, blobs):
    logo = add_logo(api, tenant, blobs)
    body = {"logos": {"primary": {"logoId": logo["id"], "placement": "right"}}}
    assert put_settings(api, tenant, body).status_code == 200
    h = headers(api, tenant)
    r = api.client.post(f"/api/reports/logos/{logo['id']}/archive", headers=h)
    assert r.status_code == 409 and r.json()["error"]["code"] == "logo_in_use"
    put_settings(api, tenant, {"title": "No logos"})
    r = api.client.post(f"/api/reports/logos/{logo['id']}/archive", headers=h)
    assert r.status_code == 200 and r.json()["state"] == "removed"
    assert put_settings(api, tenant, body).json()["error"]["code"] == "unknown_logo"


def test_preview_uses_the_given_settings_on_a_sample(api, tenant):
    body = {
        "title": "Preview title",
        "parts": ["header", "sections", "confidentiality"],
        "confidentiality": {"enabled": True, "text": "Private"},
    }
    h = headers(api, tenant, EDIT)
    r = api.client.post("/api/reports/settings/preview", json=body, headers=h)
    assert r.status_code == 200, r.text
    model = r.json()
    assert (model["title"], model["parts"]) == ("Preview title", body["parts"])
    assert model["confidentiality"] == "Private"
    assert model["header"]["checklistName"] == "Sample checklist"
    assert model["sections"]
    r = api.client.post("/api/reports/settings/preview/pdf", json=body, headers=h)
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
    assert r.content.startswith(b"%PDF")


def test_settings_changes_remake_current_pdfs_without_announcing(
    api, tenant, in_tenant, internal, reporter, db_rows
):
    """FR-006-26: the PDF is made again when the settings change; links keep working."""
    first = submit(in_tenant, internal, reporter, tenant)
    second = submit(in_tenant, internal, reporter, tenant, at=AT + timedelta(hours=1))
    link = outbox(db_rows, tenant, "report.ready")[0]["link"]
    put_settings(api, tenant, {"title": "New title"})
    [changed] = outbox(db_rows, tenant, "report.settings_changed")
    handlers = make_handlers(reporter)
    e = Event(
        id=new_id(),
        kind="report.settings_changed",
        tenant_id=tenant,
        at=NOW,
        producer="reports",
        data=changed,
    )
    in_tenant(tenant, lambda cur: handlers[e.kind](cur, e))
    for audit_id in (first, second):
        rows = reports_of(db_rows, tenant, audit_id)
        assert [(r["version"], r["withdrawn"]) for r in rows] == [(1, True), (2, False)]
        assert rows[1]["settings_version"] == 2
    # No new report.ready: distribution is not sent again for a settings change.
    assert len(outbox(db_rows, tenant, "report.ready")) == 2
    # The link sent with the first version opens the newest PDF of the same submission.
    r = api.client.get(link, follow_redirects=False)
    assert r.status_code == 302


def test_an_older_settings_change_is_skipped(api, tenant, in_tenant, internal, reporter, db_rows):
    audit_id = submit(in_tenant, internal, reporter, tenant)
    put_settings(api, tenant, {"title": "One"})
    put_settings(api, tenant, {"title": "Two"})
    old = outbox(db_rows, tenant, "report.settings_changed")[0]
    handlers = make_handlers(reporter)
    e = Event(
        id=new_id(),
        kind="report.settings_changed",
        tenant_id=tenant,
        at=NOW,
        producer="reports",
        data=old,
    )
    in_tenant(tenant, lambda cur: handlers[e.kind](cur, e))
    assert len(reports_of(db_rows, tenant, audit_id)) == 1


def test_another_tenants_settings_and_logos_are_invisible(api, tenant, blobs):
    logo = add_logo(api, tenant, blobs)
    put_settings(api, tenant, {"title": "Mine"})
    other = new_id()
    h = headers(api, other)
    assert api.client.get("/api/reports/settings", headers=h).json()["isDefault"] is True
    assert api.client.get("/api/reports/logos", headers=h).json()["items"] == []
    r = api.client.get(f"/api/reports/logos/{logo['id']}/link", headers=h)
    assert r.status_code == 404
