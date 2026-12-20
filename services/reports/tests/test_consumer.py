"""Copies the reports service keeps of other services' events (006 T18; plan A2, A14;
BR-006-05)."""

from datetime import UTC, datetime, timedelta

from getaudits_reports.consumer_app import HANDLERS
from getaudits_shared.events import Event, kinds_for
from getaudits_shared.ids import new_id

AT = datetime(2027, 1, 6, 12, 0, tzinfo=UTC)


def event(kind: str, tenant: str, at: datetime, producer: str = "audits", **data) -> Event:
    return Event(id=new_id(), kind=kind, tenant_id=tenant, at=at, producer=producer, data=data)


def submitted(tenant: str, at: datetime = AT, audit_id: str | None = None, **over) -> Event:
    data = {
        "audit_id": audit_id or new_id(),
        "occurrence_id": None,
        "user_id": "1" * 32,
        "user_name": "Ada Lovelace",
        "report_no": "AUD-000001",
        "score": 3,
        "max_score": 4,
        "percentage": 75,
        "rating": "fair",
        "failed_count": 1,
        "failed_questions": [{"id": "q1", "text": "Is the fire door shut?"}],
        "checklist_id": "c" * 32,
        "checklist_name": "Fire safety",
        "version_id": "d" * 32,
        "version_number": 1,
        "department_ids": ["e" * 32],
        "company_id": "a" * 32,
        "company_name": "Company One",
        "location_id": "b" * 32,
        "location_name": "Site One",
        "time_zone": "Europe/London",
        "audit_date": "2027-01-06",
        "auditor_id": "1" * 32,
        "auditor_name": "Ada Lovelace",
        "submitted_at": at.isoformat(),
        **over,
    }
    return event("audit.submitted", tenant, at, **data)


def changed(tenant: str, action_id: str, at: datetime = AT, **over) -> Event:
    data = {
        "action_id": action_id,
        "number": "ACT-000001",
        "title": "Fix the door",
        "status": "open",
        "archived": False,
        "source": "automatic",
        "action_type": "Corrective",
        "priority": "High",
        "due_at": (at + timedelta(days=3)).isoformat(),
        "time_zone": "Europe/London",
        "company_id": "a" * 32,
        "company_name": "Company One",
        "location_id": "b" * 32,
        "location_name": "Site One",
        "checklist_id": "c" * 32,
        "checklist_name": "Fire safety",
        "audit_id": None,
        "report_no": None,
        "question_id": None,
        "raised_by": None,
        "raised_by_name": "Automatic",
        "repeat_of": None,
        "assignees": [],
        "change": "raised",
        "user_id": None,
        "user_name": "Automatic",
        **over,
    }
    return event("action.changed", tenant, at, producer="actions", **data)


def handle(in_tenant, e: Event) -> None:
    in_tenant(e.tenant_id, lambda cur: HANDLERS[e.kind](cur, e))


def result_of(db_rows, tenant: str, audit_id: str) -> dict:
    [row] = db_rows(tenant, "SELECT * FROM reports.audit_results WHERE audit_id = %s", (audit_id,))
    return row


def add_report(db_rows, tenant: str, audit_id: str) -> None:
    db_rows(
        tenant,
        "INSERT INTO reports.reports (tenant_id, id, audit_id, version, settings_version,"
        " storage_key, made_at) VALUES (%s, %s, %s, 1, 1, 'k', %s)",
        (tenant, new_id(), audit_id, AT),
    )


def test_handlers_cover_the_kinds_reports_consumes():
    assert set(HANDLERS) == set(kinds_for("reports"))
    assert set(kinds_for("reports")) == {
        "audit.submitted",
        "audit.reopened",
        "audit.archived",
        "action.changed",
        "report.settings_changed",
    }


def test_submitted_audit_is_copied_with_its_scores(in_tenant, db_rows, tenant):
    e = submitted(tenant)
    handle(in_tenant, e)
    row = result_of(db_rows, tenant, e.data["audit_id"])
    assert row["report_no"] == "AUD-000001"
    assert (row["checklist_id"], row["company_id"], row["location_id"]) == (
        "c" * 32,
        "a" * 32,
        "b" * 32,
    )
    assert float(row["percentage"]) == 75
    assert (row["rating"], row["failed_count"]) == ("fair", 1)
    assert row["audit_date"].isoformat() == "2027-01-06"
    assert row["auditor_id"] == "1" * 32
    assert row["department_ids"] == ["e" * 32]
    assert row["data"]["checklist_name"] == "Fire safety"
    assert row["withdrawn"] is False


def test_br_006_05_reopen_withdraws_the_copy_and_its_reports(in_tenant, db_rows, tenant):
    e = submitted(tenant)
    audit = e.data["audit_id"]
    handle(in_tenant, e)
    add_report(db_rows, tenant, audit)
    handle(in_tenant, event("audit.reopened", tenant, AT + timedelta(hours=1), audit_id=audit))
    assert result_of(db_rows, tenant, audit)["withdrawn"] is True
    [report] = db_rows(tenant, "SELECT withdrawn FROM reports.reports")
    assert report["withdrawn"] is True
    # Submitted again: the copy is current; the old report stays withdrawn (a new one is made).
    handle(
        in_tenant,
        submitted(tenant, AT + timedelta(hours=2), audit_id=audit, percentage=100, failed_count=0),
    )
    row = result_of(db_rows, tenant, audit)
    assert (row["withdrawn"], float(row["percentage"])) == (False, 100)
    [report] = db_rows(tenant, "SELECT withdrawn FROM reports.reports")
    assert report["withdrawn"] is True


def test_archive_withdraws_and_restore_puts_back(in_tenant, db_rows, tenant):
    e = submitted(tenant)
    audit = e.data["audit_id"]
    handle(in_tenant, e)
    handle(
        in_tenant,
        event("audit.archived", tenant, AT + timedelta(hours=1), audit_id=audit, archived=True),
    )
    assert result_of(db_rows, tenant, audit)["withdrawn"] is True
    handle(
        in_tenant,
        event("audit.archived", tenant, AT + timedelta(hours=2), audit_id=audit, archived=False),
    )
    row = result_of(db_rows, tenant, audit)
    assert (row["archived"], row["withdrawn"]) == (False, False)


def test_a_late_older_event_does_not_undo_a_newer_one(in_tenant, db_rows, tenant):
    e = submitted(tenant, AT + timedelta(hours=2))
    audit = e.data["audit_id"]
    handle(in_tenant, e)
    # A reopen from before this submission arrives late: the newer submission stands.
    handle(in_tenant, event("audit.reopened", tenant, AT, audit_id=audit))
    assert result_of(db_rows, tenant, audit)["withdrawn"] is False
    handle(in_tenant, submitted(tenant, AT, audit_id=audit, percentage=10))
    assert float(result_of(db_rows, tenant, audit)["percentage"]) == 75


def test_events_for_an_unknown_audit_change_nothing(in_tenant, db_rows, tenant):
    handle(in_tenant, event("audit.reopened", tenant, AT, audit_id=new_id()))
    handle(in_tenant, event("audit.archived", tenant, AT, audit_id=new_id(), archived=True))
    assert db_rows(tenant, "SELECT * FROM reports.audit_results") == []


def test_action_facts_keep_the_latest_change(in_tenant, db_rows, tenant):
    action = new_id()
    handle(in_tenant, changed(tenant, action))
    [fact] = db_rows(tenant, "SELECT * FROM reports.action_facts")
    assert (fact["number"], fact["status"], fact["priority"]) == ("ACT-000001", "open", "High")
    assert fact["closed_at"] is None
    closed_at = AT + timedelta(days=1)
    handle(in_tenant, changed(tenant, action, closed_at, status="closed", change="closed"))
    # An older change delivered late is ignored.
    handle(in_tenant, changed(tenant, action, AT + timedelta(hours=1), status="in_progress"))
    [fact] = db_rows(tenant, "SELECT * FROM reports.action_facts")
    assert (fact["status"], fact["closed_at"]) == ("closed", closed_at)
    assert fact["data"]["title"] == "Fix the door"


def test_reopened_action_clears_its_closed_time(in_tenant, db_rows, tenant):
    action = new_id()
    handle(in_tenant, changed(tenant, action, AT, status="closed"))
    handle(in_tenant, changed(tenant, action, AT + timedelta(hours=1), status="open"))
    [fact] = db_rows(tenant, "SELECT status, closed_at FROM reports.action_facts")
    assert (fact["status"], fact["closed_at"]) == ("open", None)


def test_copies_stay_in_their_tenant(in_tenant, db_rows, tenant):
    other = new_id()
    handle(in_tenant, submitted(tenant))
    handle(in_tenant, changed(tenant, new_id()))
    assert db_rows(other, "SELECT * FROM reports.audit_results") == []
    assert db_rows(other, "SELECT * FROM reports.action_facts") == []
