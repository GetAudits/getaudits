"""What analytics needs from audits (007 T3; FR-007-35; plan A4, A19)."""

from .test_audits_api import started
from .test_events_006 import events, submitted_audit
from .test_internal import internal  # noqa: F401  (module fixture)
from .test_lifecycle import post, three_question_checklist


def test_started_event_carries_the_in_progress_row(api, tenant, in_tenant, db_rows):
    cl = three_question_checklist(in_tenant, tenant)
    audit = started(api, tenant, cl)
    [event] = events(db_rows, tenant, "audit.started")
    data = event["data"]
    assert data["audit_id"] == audit["id"]
    assert data["report_no"] == audit["reportNo"]
    assert data["checklist_id"] == audit["checklistId"]
    assert data["checklist_name"] == audit["checklistName"]
    assert data["department_ids"] == audit["departmentIds"]
    assert isinstance(data["tag_ids"], list)
    assert data["company_id"] == audit["companyId"]
    assert data["company_name"] == audit["companyName"]
    assert data["location_id"] == audit["location"]["id"]
    assert data["location_name"] == audit["location"]["name"]
    assert data["time_zone"] == audit["location"]["timeZone"]
    assert data["audit_date"] == audit["auditDate"]
    assert data["auditor_id"] == audit["auditorId"]
    assert data["auditor_name"] == audit["auditorName"]
    assert data["started_at"] is not None


def ids(client, tenant, after=None, limit=500):
    args = {"after": after, "limit": limit}
    return client.post(
        "/invoke", json={"op": "submitted_ids", "tenant_id": tenant, "args": args}
    ).json()


def test_submitted_ids_pages_in_id_order_and_skips_others(api, tenant, in_tenant, internal):  # noqa: F811
    done = sorted(submitted_audit(api, tenant, in_tenant)[0]["id"] for _ in range(3))
    started(api, tenant, three_question_checklist(in_tenant, tenant))  # in progress: skipped
    archived = submitted_audit(api, tenant, in_tenant)[0]
    assert post(api, tenant, archived, "archive", {"reason": "Wrong site"}).status_code == 200

    first = ids(internal, tenant, limit=2)
    assert first["ok"] is True, first
    assert first["result"]["ids"] == done[:2]
    rest = ids(internal, tenant, after=done[1], limit=2)["result"]["ids"]
    assert rest == done[2:]
    assert archived["id"] not in first["result"]["ids"] + rest


def test_submitted_ids_stay_in_the_tenant_and_check_their_arguments(
    api,
    tenant,
    in_tenant,
    internal,  # noqa: F811
):
    submitted_audit(api, tenant, in_tenant)
    assert ids(internal, "f" * 32)["result"]["ids"] == []
    assert ids(internal, tenant, limit=501)["error"]["code"] == "invalid_request"
    assert ids(internal, tenant, after="nope")["error"]["code"] == "invalid_request"
