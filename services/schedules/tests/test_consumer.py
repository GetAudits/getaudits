"""Audit events from the queue, and refused links sent back (005 T3; FR-005-28, 29; plan A12)."""

from datetime import timedelta

from getaudits_schedules.consumer_app import HANDLERS, link_refusal
from getaudits_shared.events import Event
from getaudits_shared.ids import new_id

from .conftest import NOW
from .test_occurrence_actions import daily
from .test_schedules_api import ME, _mark, occurrences

AUDIT, OTHER_AUDIT = "ab" * 16, "cd" * 16


def audit_event(tenant, kind, occurrence_id, audit_id=AUDIT, at=NOW) -> Event:
    return Event(
        id=new_id(),
        kind=kind,
        tenant_id=tenant,
        at=at,
        producer="audits",
        data={
            "audit_id": audit_id,
            "occurrence_id": occurrence_id,
            "user_id": ME,
            "user_name": "Ada Lovelace",
        },
    )


def handle(in_tenant, ev: Event):
    return in_tenant(ev.tenant_id, lambda cur: HANDLERS[ev.kind](cur, ev))


def outbox(db_rows, tenant) -> list[dict]:
    rows = db_rows(
        tenant,
        "SELECT data FROM schedules.outbox WHERE kind <> 'activity.recorded'"
        " ORDER BY created_at, id",
    )
    return [r["data"] for r in rows]


def status(db_rows, tenant, occurrence_id) -> int:
    rows = db_rows(
        tenant, "SELECT status FROM schedules.occurrences WHERE id = %s", (occurrence_id,)
    )
    return rows[0]["status"]


def test_handlers_cover_the_audit_kinds():
    assert set(HANDLERS) == {"audit.started", "audit.submitted", "audit.reopened"}


def test_started_submitted_and_reopened_move_the_occurrence(api, tenant, db_rows, in_tenant):
    occ = occurrences(db_rows, tenant, daily(api, tenant)["id"])[0]
    handle(in_tenant, audit_event(tenant, "audit.started", occ["id"]))
    assert status(db_rows, tenant, occ["id"]) == 2
    later = NOW + timedelta(hours=1)
    handle(in_tenant, audit_event(tenant, "audit.submitted", occ["id"], at=later))
    assert status(db_rows, tenant, occ["id"]) == 3
    handle(in_tenant, audit_event(tenant, "audit.reopened", occ["id"]))
    assert status(db_rows, tenant, occ["id"]) == 2
    # Nothing refused; only the completion told notifications (006 T24).
    assert [e["data"]["reason"] for e in outbox(db_rows, tenant)] == ["completed"]


def test_a_completed_occurrence_tells_notifications_once(api, tenant, db_rows, in_tenant):
    occ = occurrences(db_rows, tenant, daily(api, tenant)["id"])[0]
    handle(in_tenant, audit_event(tenant, "audit.started", occ["id"]))
    submitted = audit_event(tenant, "audit.submitted", occ["id"], at=NOW + timedelta(hours=1))
    submitted.data["report_no"] = "AUD-000003"
    handle(in_tenant, submitted)
    # A repeat changes nothing, so nothing more is sent.
    handle(in_tenant, submitted)
    sent = outbox(db_rows, tenant)
    assert len(sent) == 1
    event = sent[0]
    assert event["kind"] == "occurrence.changed" and event["producer"] == "schedules"
    data = event["data"]
    assert data["reason"] == "completed" and data["occurrence_id"] == occ["id"]
    assert data["audit_id"] == AUDIT and data["report_no"] == "AUD-000003"
    assert data["by_user_id"] == ME
    assert data["assignee_ids"] == list(occ["assignee_ids"] or [])
    assert data["schedule_title"] and data["time_zone"]


def test_a_repeated_start_for_the_same_audit_is_not_a_refusal(api, tenant, db_rows, in_tenant):
    occ = occurrences(db_rows, tenant, daily(api, tenant)["id"])[0]
    handle(in_tenant, audit_event(tenant, "audit.started", occ["id"]))
    handle(in_tenant, audit_event(tenant, "audit.started", occ["id"]))
    assert outbox(db_rows, tenant) == []


def test_refused_starts_send_the_reason_back(api, tenant, db_rows, in_tenant):
    rows = occurrences(db_rows, tenant, daily(api, tenant)["id"])
    skipped, taken, locked = rows[0]["id"], rows[1]["id"], rows[2]["id"]
    _mark(db_rows, tenant, skipped, status=4, skip_reason="Closed")
    handle(in_tenant, audit_event(tenant, "audit.started", taken, audit_id=OTHER_AUDIT))
    _mark(db_rows, tenant, locked, locked=True)
    early = rows[2]["starts_at"] - timedelta(hours=2)
    missing = "9" * 32
    handle(in_tenant, audit_event(tenant, "audit.started", skipped))
    handle(in_tenant, audit_event(tenant, "audit.started", taken))
    handle(in_tenant, audit_event(tenant, "audit.started", locked, at=early))
    handle(in_tenant, audit_event(tenant, "audit.started", missing))
    sent = outbox(db_rows, tenant)
    assert [(e["kind"], e["data"]["occurrence_id"], e["data"]["reason"]) for e in sent] == [
        ("occurrence.link_refused", skipped, "skipped"),
        ("occurrence.link_refused", taken, "taken"),
        ("occurrence.link_refused", locked, "locked"),
        ("occurrence.link_refused", missing, "not_found"),
    ]
    assert all(e["data"]["audit_id"] == AUDIT for e in sent)
    assert all(e["producer"] == "schedules" for e in sent)


def test_events_without_an_occurrence_are_ignored(tenant, db_rows, in_tenant):
    ev = audit_event(tenant, "audit.started", None)
    handle(in_tenant, ev)
    assert outbox(db_rows, tenant) == []


def test_link_refusal_reasons():
    window = {"starts_at": NOW, "ends_at": NOW + timedelta(hours=2)}
    assert link_refusal(None, AUDIT, NOW) == "not_found"
    assert link_refusal({**window, "status": 4, "audit_id": None, "locked": False}, AUDIT, NOW) == (
        "skipped"
    )
    assert (
        link_refusal({**window, "status": 2, "audit_id": OTHER_AUDIT, "locked": False}, AUDIT, NOW)
        == "taken"
    )
    assert (
        link_refusal({**window, "status": 2, "audit_id": AUDIT, "locked": False}, AUDIT, NOW)
        is None
    )
    late = NOW + timedelta(hours=3)
    assert link_refusal({**window, "status": 1, "audit_id": None, "locked": True}, AUDIT, late) == (
        "locked"
    )
