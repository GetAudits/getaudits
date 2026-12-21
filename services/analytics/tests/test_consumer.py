"""Fact copies the analytics service keeps of audit and action events (007 T8; FR-007-30;
plan A3, A8, A10, A19; AC-007-03)."""

from datetime import UTC, datetime, timedelta
from typing import Any

from getaudits_analytics.consumer_app import create_analytics_consumer_app, make_handlers
from getaudits_shared.events import Event, kinds_for
from getaudits_shared.ids import new_id

AT = datetime(2027, 1, 6, 12, 0, tzinfo=UTC)


def hid(n: int) -> str:
    return f"{n:032x}"


def yes_no(qid: int, base: int, **extra: Any) -> dict[str, Any]:
    return {
        "id": hid(qid),
        "type": "single-choice",
        "text": f"Question {qid}",
        "options": [
            {"id": hid(base + 1), "label": "Yes", "score": 1},
            {"id": hid(base + 2), "label": "No", "score": 0, "failed": True},
            {"id": hid(base + 3), "label": "N/A", "score": None, "na": True},
        ],
        **extra,
    }


def content(*questions: dict[str, Any], kind: str = "audit") -> dict[str, Any]:
    section = {"id": hid(2), "title": "Kitchen", "questions": list(questions)}
    return {
        "scoring": True,
        "kind": kind,
        "pages": [{"id": hid(1), "title": "Page", "sections": [section]}],
    }


def audit_out(audit_id: str, answers: dict[str, Any], **over: Any) -> dict[str, Any]:
    return {
        "id": audit_id,
        "reportNo": "AUD-000001",
        "status": "submitted",
        "archived": False,
        "companyId": "a" * 32,
        "companyName": "Company One",
        "location": {"id": "b" * 32, "code": "S1", "name": "Site One", "timeZone": "Asia/Kolkata"},
        "checklistId": "c" * 32,
        "checklistName": "Kitchen check",
        "departmentIds": ["e" * 32],
        "versionId": "d" * 32,
        "versionNumber": 2,
        "occurrenceId": None,
        "auditorId": "1" * 32,
        "auditorName": "Ada Lovelace",
        "auditDate": "2027-01-06",
        "score": 1,
        "maxScore": 2,
        "percentage": 50,
        "rating": "poor",
        "failedCount": 1,
        "answers": answers,
        "startedAt": (AT - timedelta(hours=1)).isoformat(),
        "submittedAt": AT.isoformat(),
        **over,
    }


class Source:
    """The audits internal read: what `submitted_audit` would answer, or None when gone."""

    def __init__(self) -> None:
        self.audits: dict[str, dict[str, Any]] = {}
        self.reads = 0

    async def read(self, tenant_id: str, audit_id: str) -> dict[str, Any] | None:
        self.reads += 1
        return self.audits.get(audit_id)

    def put(self, audit_id: str, answers: dict[str, Any], raw: dict[str, Any], **over: Any):
        self.audits[audit_id] = {
            "audit": audit_out(audit_id, answers, **over),
            "tag_ids": ["f" * 32],
            "content": raw,
            "attachments": [],
        }


def event(kind: str, tenant: str, at: datetime, producer: str = "audits", **data: Any) -> Event:
    return Event(id=new_id(), kind=kind, tenant_id=tenant, at=at, producer=producer, data=data)


def started(tenant: str, audit_id: str, at: datetime = AT) -> Event:
    return event(
        "audit.started",
        tenant,
        at,
        audit_id=audit_id,
        occurrence_id=None,
        user_id="1" * 32,
        user_name="Ada Lovelace",
        report_no="AUD-000001",
        checklist_id="c" * 32,
        checklist_name="Kitchen check",
        version_id="d" * 32,
        version_number=2,
        department_ids=["e" * 32],
        tag_ids=["f" * 32],
        company_id="a" * 32,
        company_name="Company One",
        location_id="b" * 32,
        location_name="Site One",
        time_zone="Asia/Kolkata",
        audit_date="2027-01-06",
        auditor_id="1" * 32,
        auditor_name="Ada Lovelace",
        started_at=at.isoformat(),
    )


def simple(kind: str, tenant: str, audit_id: str, at: datetime = AT, **data: Any) -> Event:
    return event(kind, tenant, at, audit_id=audit_id, occurrence_id=None, **data)


def changed(tenant: str, action_id: str, at: datetime = AT, **over: Any) -> Event:
    data = {
        "action_id": action_id,
        "number": "ACT-000001",
        "title": "Fix the fire door",
        "status": "open",
        "archived": False,
        "priority": "High",
        "due_at": (AT + timedelta(days=3)).isoformat(),
        "raised_at": AT.isoformat(),
        "closed_at": None,
        "pending_due_at": None,
        "time_zone": "Asia/Kolkata",
        "company_id": "a" * 32,
        "company_name": "Company One",
        "location_id": "b" * 32,
        "location_name": "Site One",
        "checklist_id": "c" * 32,
        "checklist_name": "Kitchen check",
        "audit_id": None,
        "report_no": None,
        "question_id": None,
        "repeat_of": None,
        "assignees": [{"user_id": "2" * 32, "email": "x@example.com", "name": "Grace Hopper"}],
        "change": "updated",
        **over,
    }
    return event("action.changed", tenant, at, producer="actions", **data)


def run(in_tenant, handlers, e: Event) -> None:
    in_tenant(e.tenant_id, lambda cur: handlers[e.kind](cur, e))


def facts(db_rows, tenant: str, audit_id: str) -> list[dict]:
    return db_rows(tenant, "SELECT * FROM analytics.audit_facts WHERE audit_id = %s", (audit_id,))


def answers(db_rows, tenant: str, audit_id: str) -> list[dict]:
    return db_rows(
        tenant,
        "SELECT * FROM analytics.answer_facts WHERE audit_id = %s ORDER BY question_id",
        (audit_id,),
    )


def test_handlers_cover_the_kinds_analytics_consumes():
    handlers = make_handlers(Source().read)
    assert set(handlers) == set(kinds_for("analytics"))
    assert set(kinds_for("analytics")) == {
        "audit.started",
        "audit.submitted",
        "audit.reopened",
        "audit.archived",
        "action.changed",
        "approval.started",
        "approval.decided",
    }


def test_the_consumer_app_builds():
    assert create_analytics_consumer_app(None).title


def test_started_audit_is_an_in_progress_row(in_tenant, db_rows, tenant):
    audit_id = new_id()
    run(in_tenant, make_handlers(Source().read), started(tenant, audit_id))
    [row] = facts(db_rows, tenant, audit_id)
    assert row["status"] == "in_progress"
    assert row["submitted_at"] is None and row["percentage"] is None
    assert row["checklist_tag_ids"] == ["f" * 32]
    assert row["time_zone"] == "Asia/Kolkata"
    assert answers(db_rows, tenant, audit_id) == []


def test_submitted_audit_is_copied_with_its_answers(in_tenant, db_rows, tenant):
    source, audit_id = Source(), new_id()
    raw = content(yes_no(10, 100), yes_no(11, 200), yes_no(12, 300))
    source.put(
        audit_id,
        {
            hid(10): {"value": [hid(101)]},
            hid(11): {"value": [hid(202)], "note": "  Door left open  "},
        },
        raw,
    )
    handlers = make_handlers(source.read)
    run(in_tenant, handlers, started(tenant, audit_id, AT - timedelta(hours=1)))
    run(in_tenant, handlers, simple("audit.submitted", tenant, audit_id))

    [row] = facts(db_rows, tenant, audit_id)
    assert row["status"] == "submitted"
    assert float(row["percentage"]) == 50 and row["failed_count"] == 1
    assert row["checklist_kind"] == "audit" and row["incident_category"] is None
    assert row["department_ids"] == ["e" * 32]
    # The unanswered question has no row; answered ones keep their score and section.
    rows = answers(db_rows, tenant, audit_id)
    assert [r["question_id"] for r in rows] == [hid(10), hid(11)]
    yes, no = rows
    assert yes["option_labels"] == ["Yes"] and float(yes["score"]) == 1 and not yes["failed"]
    assert no["failed"] and float(no["score"]) == 0 and float(no["max_score"]) == 1
    assert no["comment"] == "Door left open"
    assert no["section_title"] == "Kitchen"


def test_ac_007_03_a_resubmitted_audit_counts_once(in_tenant, db_rows, tenant):
    source, audit_id = Source(), new_id()
    raw = content(yes_no(10, 100))
    source.put(audit_id, {hid(10): {"value": [hid(102)]}}, raw)
    handlers = make_handlers(source.read)
    run(in_tenant, handlers, simple("audit.submitted", tenant, audit_id, AT))
    run(in_tenant, handlers, simple("audit.reopened", tenant, audit_id, AT + timedelta(hours=1)))
    assert facts(db_rows, tenant, audit_id) == []

    source.put(audit_id, {hid(10): {"value": [hid(101)]}}, raw, percentage=100, failedCount=0)
    run(in_tenant, handlers, simple("audit.submitted", tenant, audit_id, AT + timedelta(hours=2)))
    [row] = facts(db_rows, tenant, audit_id)
    assert float(row["percentage"]) == 100
    [answer] = answers(db_rows, tenant, audit_id)
    assert answer["option_labels"] == ["Yes"]


def test_a_submit_for_an_audit_no_longer_submitted_removes_it(in_tenant, db_rows, tenant):
    source, audit_id = Source(), new_id()
    handlers = make_handlers(source.read)
    run(in_tenant, handlers, started(tenant, audit_id, AT - timedelta(hours=1)))
    run(in_tenant, handlers, simple("audit.submitted", tenant, audit_id))
    assert facts(db_rows, tenant, audit_id) == []


def test_archive_removes_and_restore_puts_back(in_tenant, db_rows, tenant):
    source, audit_id = Source(), new_id()
    source.put(audit_id, {hid(10): {"value": [hid(101)]}}, content(yes_no(10, 100)))
    handlers = make_handlers(source.read)
    run(in_tenant, handlers, simple("audit.submitted", tenant, audit_id, AT))
    later = AT + timedelta(hours=1)
    run(in_tenant, handlers, simple("audit.archived", tenant, audit_id, later, archived=True))
    assert facts(db_rows, tenant, audit_id) == []
    assert answers(db_rows, tenant, audit_id) == []
    restore = AT + timedelta(hours=2)
    run(in_tenant, handlers, simple("audit.archived", tenant, audit_id, restore, archived=False))
    assert len(facts(db_rows, tenant, audit_id)) == 1


def test_a_late_older_event_does_not_undo_a_newer_one(in_tenant, db_rows, tenant):
    source, audit_id = Source(), new_id()
    source.put(audit_id, {hid(10): {"value": [hid(101)]}}, content(yes_no(10, 100)))
    handlers = make_handlers(source.read)
    run(in_tenant, handlers, simple("audit.submitted", tenant, audit_id, AT))
    # A started event delivered late never turns a submitted row back.
    run(in_tenant, handlers, started(tenant, audit_id, AT - timedelta(hours=1)))
    # A reopen older than the stored submit does not remove it.
    run(in_tenant, handlers, simple("audit.reopened", tenant, audit_id, AT - timedelta(minutes=5)))
    [row] = facts(db_rows, tenant, audit_id)
    assert row["status"] == "submitted"
    # An older submit is not read again.
    reads = source.reads
    run(in_tenant, handlers, simple("audit.submitted", tenant, audit_id, AT - timedelta(hours=2)))
    assert source.reads == reads


def test_incident_fields_come_from_the_question_roles(in_tenant, db_rows, tenant):
    source, audit_id = Source(), new_id()
    category = {
        "id": hid(20),
        "type": "single-choice",
        "text": "What happened?",
        "incident_role": "category",
        "options": [
            {"id": hid(401), "label": "Slip or trip", "score": 0},
            {"id": hid(402), "label": "Fire", "score": 0},
        ],
    }
    severity = {
        "id": hid(21),
        "type": "dropdown",
        "text": "How serious?",
        "incident_role": "severity",
        "options": [
            {"id": hid(501), "label": "Minor", "score": 0},
            {"id": hid(502), "label": "Major", "score": 0},
        ],
    }
    raw = content(category, severity, kind="incident")
    source.put(audit_id, {hid(20): {"value": [hid(402)]}, hid(21): {"value": [hid(502)]}}, raw)
    run(in_tenant, make_handlers(source.read), simple("audit.submitted", tenant, audit_id))
    [row] = facts(db_rows, tenant, audit_id)
    assert row["checklist_kind"] == "incident"
    assert (row["incident_category"], row["incident_category_id"]) == ("Fire", hid(402))
    assert (row["incident_severity"], row["incident_severity_id"]) == ("Major", hid(502))
    assert row["incident_classification"] is None


def test_action_facts_keep_the_latest_change(in_tenant, db_rows, tenant):
    handlers = make_handlers(Source().read)
    action_id = new_id()
    closed = AT + timedelta(days=1)
    run(
        in_tenant,
        handlers,
        changed(tenant, action_id, closed, status="closed", closed_at=closed.isoformat()),
    )
    # The older event arrives late and is ignored.
    run(in_tenant, handlers, changed(tenant, action_id, AT))
    [row] = db_rows(
        tenant, "SELECT * FROM analytics.action_facts WHERE action_id = %s", (action_id,)
    )
    assert row["status"] == "closed" and row["closed_at"] == closed
    assert row["assignee_ids"] == ["2" * 32] and row["assignee_names"] == ["Grace Hopper"]
    assert row["repeat"] is False


def test_third_party_assignees_keep_their_email_domain(in_tenant, db_rows, tenant):
    """009 T11 (FR-009-15): a third party is an email with no person id; its domain is kept
    lower case and once, and people with an email are not third parties."""
    action_id = new_id()
    people = [
        {"user_id": "2" * 32, "email": "grace@staff.example", "name": "Grace Hopper"},
        {"user_id": None, "email": "Bob@FixIt.Example", "name": None},
        {"user_id": None, "email": "amy@fixit.example", "name": None},
        {"user_id": None, "email": "sam@acme.example", "name": None},
    ]
    run(in_tenant, make_handlers(Source().read), changed(tenant, action_id, AT, assignees=people))
    [row] = db_rows(
        tenant, "SELECT * FROM analytics.action_facts WHERE action_id = %s", (action_id,)
    )
    assert row["third_party_domains"] == ["fixit.example", "acme.example"]
    assert row["assignee_ids"] == ["2" * 32]


def test_copies_stay_in_their_tenant(in_tenant, db_rows, tenant):
    source, audit_id = Source(), new_id()
    source.put(audit_id, {hid(10): {"value": [hid(101)]}}, content(yes_no(10, 100)))
    run(in_tenant, make_handlers(source.read), simple("audit.submitted", tenant, audit_id))
    other = new_id()
    assert facts(db_rows, other, audit_id) == []
    assert answers(db_rows, other, audit_id) == []


def test_custom_field_answers_are_copied_one_row_per_value(in_tenant, db_rows, tenant):
    source, audit_id = Source(), new_id()
    setup = [
        {"fieldId": "5" * 32, "fieldName": "Rating", "fieldType": "number", "value": 4.0},
        {
            "fieldId": "6" * 32,
            "fieldName": "Areas",
            "fieldType": "multi_choice",
            "value": ["Kitchen", " Store ", "Kitchen"],
        },
        {"fieldId": "7" * 32, "fieldName": "Notes", "fieldType": "text", "value": "  "},
        {"fieldId": "8" * 32, "fieldName": "Region", "fieldType": "text", "value": None},
    ]
    source.put(audit_id, {hid(10): {"value": [hid(101)]}}, content(yes_no(10, 100)), setup=setup)
    run(in_tenant, make_handlers(source.read), simple("audit.submitted", tenant, audit_id))
    rows = db_rows(
        tenant,
        "SELECT field_id, field_name, value_text FROM analytics.audit_fields"
        " WHERE audit_id = %s ORDER BY field_id, value_text",
        (audit_id,),
    )
    assert [(r["field_name"], r["value_text"]) for r in rows] == [
        ("Rating", "4"),
        ("Areas", "Kitchen"),
        ("Areas", "Store"),
    ]
