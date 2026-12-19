"""Audit events for reports, actions and notifications (006 T4; FR-006-41; plan A2)."""

from getaudits_shared.ids import new_id

from .test_audits_api import save, started
from .test_lifecycle import post, three_question_checklist


def events(db_rows, tenant, kind=None) -> list[dict]:
    rows = db_rows(tenant, "SELECT data FROM audits.outbox ORDER BY created_at, id")
    out = [r["data"] for r in rows]
    return [e for e in out if kind is None or e["kind"] == kind]


def submitted_audit(api, tenant, in_tenant):
    cl = three_question_checklist(in_tenant, tenant)
    occurrence = new_id()
    audit = started(api, tenant, cl, occurrenceId=occurrence)
    (a, a_yes, _), (b, b_yes, _), (c, _, c_no) = cl["three"]
    changes = [
        {"questionId": a, "value": [a_yes]},
        {"questionId": b, "value": [b_yes]},
        {"questionId": c, "value": [c_no]},
    ]
    assert save(api, tenant, audit, changes).status_code == 200
    r = post(api, tenant, audit, "submit")
    assert r.status_code == 200, r.text
    return audit, cl, occurrence, r.json(), c


def test_submitted_event_carries_what_other_services_need(api, tenant, in_tenant, db_rows):
    audit, _cl, occurrence, body, failed_q = submitted_audit(api, tenant, in_tenant)
    [event] = events(db_rows, tenant, "audit.submitted")
    data = event["data"]
    # What schedules already reads is unchanged.
    assert data["audit_id"] == audit["id"]
    assert data["occurrence_id"] == occurrence
    assert data["user_name"] == "Ada Lovelace"
    # FR-006-41.
    assert (data["score"], data["max_score"], data["percentage"]) == (2, 3, 66.7)
    assert data["rating"] == "poor"
    assert data["failed_count"] == 1
    assert data["failed_questions"] == [
        {"id": failed_q, "text": data["failed_questions"][0]["text"]}
    ]
    assert data["report_no"] == body["reportNo"]
    assert data["checklist_id"] == body["checklistId"]
    assert data["checklist_name"] == body["checklistName"]
    assert data["version_id"] == body["versionId"]
    assert data["version_number"] == body["versionNumber"]
    assert data["department_ids"] == body["departmentIds"]
    assert data["company_id"] == body["companyId"]
    assert data["company_name"] == body["companyName"]
    assert data["location_id"] == body["location"]["id"]
    assert data["location_name"] == body["location"]["name"]
    assert data["time_zone"] == body["location"]["timeZone"]
    assert data["audit_date"] == body["auditDate"]
    assert data["auditor_id"] == body["auditorId"]
    assert data["auditor_name"] == body["auditorName"]
    assert data["submitted_at"] is not None


def test_archive_and_restore_tell_reports_and_actions(api, tenant, in_tenant, db_rows):
    audit, *_ = submitted_audit(api, tenant, in_tenant)
    assert post(api, tenant, audit, "archive", {"reason": "Wrong site"}).status_code == 200
    assert post(api, tenant, audit, "restore").status_code == 200
    archived = [e["data"] for e in events(db_rows, tenant, "audit.archived")]
    assert [(e["audit_id"], e["archived"]) for e in archived] == [
        (audit["id"], True),
        (audit["id"], False),
    ]
    assert archived[0]["reason"] == "Wrong site"
