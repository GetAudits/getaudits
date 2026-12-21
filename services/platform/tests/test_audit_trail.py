"""The audit trail (009 T16; FR-009-21; AC-009-07; plan A11).

The platform's own changes reach the trail through the activity log's trigger; the other
modules' changes arrive as `activity.recorded` events and are stored once each. Full users with
the Audit trail row read it newest first, filter it by user, module, record type, reference,
action and time, and export it as CSV (logged like any export).
"""

import asyncio
import csv
import io
import json
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from getaudits_platform.consumer_app import create_platform_consumer_app
from getaudits_platform.routes import audit_trail
from getaudits_shared.ids import new_id

URL = "/api/platform/audit-trail"


@pytest.fixture(scope="module")
def tenants(seed_factory):
    return seed_factory()


@pytest.fixture(scope="module")
def consumer(migrated_db):
    app = create_platform_consumer_app(database_url=migrated_db.app_url, open_timeout=5)
    loop = {"loop_factory": asyncio.SelectorEventLoop}
    with TestClient(app, backend_options=loop, raise_server_exceptions=False) as c:
        yield c


def event(tenant_id, module, **data):
    activity_id = data.pop("activity_id", new_id())
    at = data.pop("at", "2027-01-06T09:00:00+00:00")
    return {
        "id": new_id(),
        "kind": "activity.recorded",
        "tenant_id": tenant_id,
        "at": at,
        "producer": module,
        "data": {
            "activity_id": activity_id,
            "module": module,
            "at": at,
            "summary": [],
            **data,
        },
    }


def deliver(consumer, *events):
    records = [{"messageId": e["id"], "body": json.dumps(e)} for e in events]
    r = consumer.post("/events", json={"Records": records})
    assert r.status_code == 200, r.text
    assert r.json() == {"batchItemFailures": []}


def listing(api, tenant, **params):
    r = api.client.get(URL, params=params, headers=api.as_user(tenant, "admin"))
    assert r.status_code == 200, r.text
    return r.json()


def test_platform_changes_reach_the_trail_with_the_fields_that_changed(api, tenants):
    a = tenants["a"]
    admin = a["users"]["admin"]["id"]
    saved = api.client.put(
        "/api/platform/governance",
        json={
            "captureAtStart": "required",
            "captureAtCompletion": "off",
            "stampPhotos": True,
            "galleryPhotoDetails": False,
            "accuracy": "standard",
            "dateFormat": "D MMM YYYY",
        },
        headers=api.as_user(a, "admin"),
    )
    assert saved.status_code == 200, saved.text
    body = listing(api, a, module="platform", recordType="governance")
    assert body["total"] == 1
    [entry] = body["items"]
    assert entry["userId"] == admin
    assert entry["userName"]
    assert (entry["module"], entry["action"], entry["recordId"]) == (
        "platform",
        "update",
        a["tenant_id"],
    )
    assert entry["summary"] == ["capture_at_start", "stamp_photos"]


def test_module_events_are_stored_once_and_filtered(api, tenants, consumer):
    """AC-009-07: changes in forms, schedules and actions appear once each, by user."""
    a, b = tenants["a"], tenants["b"]
    admin = a["users"]["admin"]["id"]
    auditor = a["users"]["auditor"]["id"]
    forms = event(
        a["tenant_id"],
        "forms",
        user_id=admin,
        user_name="Ada Admin",
        record_type="checklist",
        record_id=new_id(),
        reference="Fire safety",
        action="publish",
        at="2027-01-06T09:00:00+00:00",
        summary=["status", "version"],
    )
    schedules = event(
        a["tenant_id"],
        "schedules",
        user_id=admin,
        record_type="schedule",
        record_id=new_id(),
        reference="Weekly kitchen",
        action="create",
        at="2027-01-06T10:00:00+00:00",
    )
    actions = event(
        a["tenant_id"],
        "actions",
        user_id=auditor,
        record_type="action",
        record_id=new_id(),
        reference="ACT-0007",
        action="close",
        at="2027-01-06T11:00:00+00:00",
    )
    other = event(
        b["tenant_id"], "forms", record_type="checklist", record_id=new_id(), action="create"
    )
    deliver(consumer, forms, schedules, actions, other)
    deliver(consumer, forms)  # a repeat delivery
    # The same log row sent again under a new event id is still stored once.
    deliver(consumer, {**forms, "id": new_id()})

    by_admin = listing(api, a, userId=admin, **{"from": "2027-01-06T00:00:00Z"})
    assert [(i["module"], i["reference"]) for i in by_admin["items"]] == [
        ("schedules", "Weekly kitchen"),
        ("forms", "Fire safety"),
    ]
    assert by_admin["items"][1]["userName"] == "Ada Admin"
    assert by_admin["items"][0]["userName"]  # from the user's record
    assert by_admin["items"][1]["summary"] == ["status", "version"]
    assert listing(api, a, module="actions")["items"][0]["userId"] == auditor
    assert listing(api, a, reference="act-00")["total"] == 1
    assert listing(api, a, action="publish", recordType="checklist")["total"] == 1
    window = listing(api, a, **{"from": "2027-01-06T09:30:00Z", "to": "2027-01-06T10:30:00Z"})
    assert [i["module"] for i in window["items"]] == ["schedules"]
    paged = listing(api, a, size=1, page=2, **{"from": "2027-01-06T00:00:00Z"})
    assert (paged["total"], paged["totalPages"], paged["items"][0]["module"]) == (
        3,
        3,
        "schedules",
    )
    facets = api.client.get(f"{URL}/facets", headers=api.as_user(a, "admin")).json()
    assert {"actions", "forms", "platform", "schedules"} <= set(facets["modules"])
    assert "close" in facets["actions"]
    # Tenant B sees only its own row from these.
    assert listing(api, b, module="forms")["total"] == 1


def test_export_is_csv_and_logged(api, tenants, consumer, monkeypatch):
    a = tenants["a"]
    deliver(
        consumer,
        event(
            a["tenant_id"],
            "media",
            record_type="media_report",
            record_id=new_id(),
            reference="=HYPERLINK()",
            action="create",
            at="2027-02-01T09:00:00+00:00",
        ),
    )
    params = {"module": "media"}
    r = api.client.get(f"{URL}/csv", params=params, headers=api.as_user(a, "admin"))
    assert r.status_code == 200, r.text
    assert r.headers["content-type"].startswith("text/csv")
    rows = list(csv.reader(io.StringIO(r.content.decode("utf-8-sig"))))
    assert rows[0] == [
        "Time (UTC)",
        "User",
        "Module",
        "Record type",
        "Record",
        "Record id",
        "Action",
        "Fields changed",
    ]
    assert rows[1][1:5] == ["System", "media", "media_report", "'=HYPERLINK()"]
    exports = listing(api, a, recordType="audit_trail_export")
    assert exports["total"] == 1
    assert exports["items"][0]["module"] == "platform"

    monkeypatch.setattr(audit_trail, "MAX_EXPORT_ROWS", 1)
    big = api.client.get(f"{URL}/csv", headers=api.as_user(a, "admin"))
    assert (big.status_code, big.json()["error"]["code"]) == (422, "export_too_large")


def test_only_full_configuration_access_reads_it(api, tenants):
    a = tenants["a"]
    for path in (URL, f"{URL}/facets", f"{URL}/csv"):
        r = api.client.get(path, headers=api.as_user(a, "auditor"))
        assert r.status_code == 403, (path, r.text)


def test_times_need_a_zone_and_ranges_run_forward(api, tenants):
    a = tenants["a"]
    headers = api.as_user(a, "admin")
    naive = api.client.get(URL, params={"from": "2027-01-06T00:00:00"}, headers=headers)
    assert (naive.status_code, naive.json()["error"]["code"]) == (422, "invalid_time")
    backwards = api.client.get(
        URL,
        params={"from": "2027-01-07T00:00:00Z", "to": "2027-01-06T00:00:00Z"},
        headers=headers,
    )
    assert (backwards.status_code, backwards.json()["error"]["code"]) == (422, "invalid_range")
    assert api.client.get(URL, params={"userId": "nope"}, headers=headers).status_code == 422


def test_the_trail_cannot_be_changed(migrated_db, tenants):
    a = tenants["a"]
    with migrated_db.admin() as conn:
        conn.execute(
            "INSERT INTO platform.audit_trail (tenant_id, module, id, at, record_type,"
            " record_id, action) VALUES (%s, 'forms', %s, %s, 'checklist', %s, 'create')",
            (a["tenant_id"], new_id(), datetime(2027, 1, 1, tzinfo=UTC), new_id()),
        )
    with pytest.raises(Exception, match="append-only"), migrated_db.admin() as conn:
        conn.execute(
            "UPDATE platform.audit_trail SET action = 'x' WHERE tenant_id = %s",
            (a["tenant_id"],),
        )
