"""Audit events (004 T8; FR-004-18; BR-004-04; plan A11).

Feature 005's queue consumer calls `apply_audit_event` inside the event's tenant transaction.
Unknown and repeated events change nothing.
"""

from datetime import timedelta

from getaudits_schedules.events import AuditEvent, apply_audit_event

from .conftest import NOW
from .test_occurrence_actions import daily
from .test_schedules_api import ME, _mark, occurrences

AUDIT = "ab" * 16


def event(tenant, occurrence_id, kind, at=NOW, audit_id=AUDIT):
    return AuditEvent(
        tenant_id=tenant,
        occurrence_id=occurrence_id,
        audit_id=audit_id,
        kind=kind,
        user_id=ME,
        user_name="Ada Lovelace",
        at=at,
    )


def apply(in_tenant, tenant, ev):
    return in_tenant(tenant, lambda cur: apply_audit_event(cur, ev))


def row(db_rows, tenant, occurrence_id):
    return db_rows(tenant, "SELECT * FROM schedules.occurrences WHERE id = %s", (occurrence_id,))[0]


def test_started_submitted_reopened(api, tenant, db_rows, in_tenant):
    occ = occurrences(db_rows, tenant, daily(api, tenant)["id"])[0]
    assert apply(in_tenant, tenant, event(tenant, occ["id"], "started")) is True
    r = row(db_rows, tenant, occ["id"])
    assert (r["status"], r["audit_id"], r["started_by_name"]) == (2, AUDIT, "Ada Lovelace")
    assert r["started_at"] == NOW
    assert apply(in_tenant, tenant, event(tenant, occ["id"], "started")) is False, "repeat ignored"
    later = NOW + timedelta(hours=1)
    assert apply(in_tenant, tenant, event(tenant, occ["id"], "submitted", at=later)) is True
    r = row(db_rows, tenant, occ["id"])
    assert (r["status"], r["completed_at"]) == (3, later)
    assert apply(in_tenant, tenant, event(tenant, occ["id"], "submitted", at=later)) is False
    assert apply(in_tenant, tenant, event(tenant, occ["id"], "reopened")) is True
    r = row(db_rows, tenant, occ["id"])
    assert (r["status"], r["completed_at"]) == (2, None)
    log = db_rows(
        tenant,
        "SELECT action FROM schedules.activity_log WHERE entity_id = %s ORDER BY at, id",
        (occ["id"],),
    )
    assert [x["action"] for x in log] == ["audit_started", "audit_submitted", "audit_reopened"]


def test_unknown_wrong_audit_and_skipped_are_ignored(api, tenant, db_rows, in_tenant):
    rows = occurrences(db_rows, tenant, daily(api, tenant)["id"])
    assert apply(in_tenant, tenant, event(tenant, "9" * 32, "started")) is False
    assert apply(in_tenant, tenant, event(tenant, "9" * 32, "submitted")) is False
    _mark(db_rows, tenant, rows[0]["id"], status=4, skip_reason="Closed")
    assert apply(in_tenant, tenant, event(tenant, rows[0]["id"], "started")) is False, "BR-004-04"
    apply(in_tenant, tenant, event(tenant, rows[1]["id"], "started"))
    other_audit = event(tenant, rows[1]["id"], "submitted", audit_id="cd" * 16)
    assert apply(in_tenant, tenant, other_audit) is False
    assert row(db_rows, tenant, rows[1]["id"])["status"] == 2
    # Another tenant's event never reaches this tenant's rows.
    assert apply(in_tenant, "f" * 32, event("f" * 32, rows[2]["id"], "started")) is False


def test_locked_starts_only_inside_its_window(api, tenant, db_rows, in_tenant):
    """BR-004-04: a locked occurrence can only be started inside its window."""
    occ = occurrences(db_rows, tenant, daily(api, tenant)["id"])[0]
    _mark(db_rows, tenant, occ["id"], locked=True)
    early = occ["starts_at"] - timedelta(hours=1)
    assert apply(in_tenant, tenant, event(tenant, occ["id"], "started", at=early)) is False
    inside = occ["starts_at"] + timedelta(minutes=5)
    assert apply(in_tenant, tenant, event(tenant, occ["id"], "started", at=inside)) is True


def test_event_for_another_tenant_id_is_refused(api, tenant, db_rows, in_tenant):
    occ = occurrences(db_rows, tenant, daily(api, tenant)["id"])[0]
    mismatched = event("e" * 32, occ["id"], "started")
    assert apply(in_tenant, tenant, mismatched) is False
    assert row(db_rows, tenant, occ["id"])["status"] == 1
