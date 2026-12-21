"""Approval state on audits (009 T4; FR-009-04, 06, 07; AC-009-01, 03; plan A3)."""

from datetime import timedelta

from getaudits_shared.events import Event
from getaudits_shared.ids import new_id

from .test_consumer import AT, _audit, handle

APPROVER = "9" * 32


def _submit(in_tenant, tenant, audit) -> None:
    async def run(cur):
        await cur.execute(
            "UPDATE audits.audits SET status = 2, submitted_at = %s, submitted_by = %s,"
            " percentage = 70 WHERE id = %s",
            (AT, "1" * 32, audit),
        )

    in_tenant(tenant, run)


def started(tenant, audit, approval, change="started", kind="audit", started_at=None) -> Event:
    return Event(
        id=new_id(),
        kind="approval.started",
        tenant_id=tenant,
        at=AT,
        producer="workflows",
        data={
            "approval_id": approval,
            **({"started_at": started_at.isoformat()} if started_at else {}),
            "kind": kind,
            "record_id": audit,
            "workflow_name": "Low scores",
            "change": change,
            "level": 1,
            "levels": 2,
            "approver_ids": [APPROVER],
        },
    )


def decided(tenant, audit, approval, outcome, comment=None, started_at=None) -> Event:
    return Event(
        id=new_id(),
        kind="approval.decided",
        tenant_id=tenant,
        at=AT,
        producer="workflows",
        data={
            "approval_id": approval,
            **({"started_at": started_at.isoformat()} if started_at else {}),
            "kind": "audit",
            "record_id": audit,
            "workflow_name": "Low scores",
            "outcome": outcome,
            "comment": comment,
            "user_id": APPROVER,
            "user_name": "Ann Approver",
        },
    )


def _state(db_rows, tenant):
    [row] = db_rows(
        tenant,
        "SELECT status, approval_status, approval_id, reopened_count FROM audits.audits",
    )
    return row


def test_started_holds_a_submitted_audit_and_approval_releases_it(tenant, in_tenant, db_rows):
    audit = _audit(in_tenant, tenant, None)
    approval = new_id()
    handle(in_tenant, started(tenant, audit, approval))
    assert _state(db_rows, tenant)["approval_status"] == "none"  # not submitted yet
    _submit(in_tenant, tenant, audit)
    handle(in_tenant, started(tenant, audit, approval))
    handle(in_tenant, started(tenant, audit, approval, change="level"))
    handle(in_tenant, started(tenant, audit, approval, change="overdue"))
    assert _state(db_rows, tenant)["approval_status"] == "pending"
    handle(in_tenant, decided(tenant, audit, approval, "approved"))
    state = _state(db_rows, tenant)
    assert (state["status"], state["approval_status"], state["approval_id"]) == (
        2,
        "approved",
        approval,
    )
    # A late level event of the ended approval changes nothing.
    handle(in_tenant, started(tenant, audit, approval, change="level"))
    assert _state(db_rows, tenant)["approval_status"] == "approved"
    log = db_rows(tenant, "SELECT action, user_id FROM audits.activity_log ORDER BY at, action")
    assert sorted(r["action"] for r in log) == [
        "approval_approved",
        "approval_level",
        "approval_level",
    ]


def test_rejection_reopens_with_the_comment_and_sends_audit_reopened(tenant, in_tenant, db_rows):
    """AC-009-03: the audit is reopened with that reason; the auditor is told by notifications."""
    audit = _audit(in_tenant, tenant, None)
    _submit(in_tenant, tenant, audit)
    approval = new_id()
    handle(in_tenant, started(tenant, audit, approval))
    handle(in_tenant, decided(tenant, audit, approval, "rejected", "Photos missing"))
    state = _state(db_rows, tenant)
    assert (state["status"], state["approval_status"], state["reopened_count"]) == (
        1,
        "rejected",
        1,
    )
    [reopen] = db_rows(
        tenant, "SELECT user_id, after FROM audits.activity_log WHERE action = 'reopen'"
    )
    assert (reopen["user_id"], reopen["after"]) == (APPROVER, {"reason": "Photos missing"})
    [sent] = db_rows(
        tenant, "SELECT kind, data FROM audits.outbox WHERE kind <> 'activity.recorded'"
    )
    assert sent["kind"] == "audit.reopened"
    assert (sent["data"]["data"]["audit_id"], sent["data"]["data"]["user_id"]) == (
        audit,
        APPROVER,
    )
    # Applied once: a redelivery of the decision changes nothing more.
    handle(in_tenant, decided(tenant, audit, approval, "rejected", "Photos missing"))
    assert _state(db_rows, tenant)["reopened_count"] == 1


def test_cancelled_clears_the_hold_and_other_kinds_or_approvals_are_ignored(
    tenant, in_tenant, db_rows
):
    audit = _audit(in_tenant, tenant, None)
    _submit(in_tenant, tenant, audit)
    approval = new_id()
    handle(in_tenant, started(tenant, audit, approval, kind="action"))
    assert _state(db_rows, tenant)["approval_status"] == "none"
    handle(in_tenant, started(tenant, audit, approval))
    handle(in_tenant, decided(tenant, audit, new_id(), "approved"))  # another approval
    assert _state(db_rows, tenant)["approval_status"] == "pending"
    handle(in_tenant, decided(tenant, audit, approval, "cancelled", "The audit was reopened"))
    assert _state(db_rows, tenant)["approval_status"] == "none"
    handle(in_tenant, started(tenant, audit, approval, change="level"))
    assert _state(db_rows, tenant)["approval_status"] == "none"


def test_late_events_of_an_older_approval_never_take_over(tenant, in_tenant, db_rows):
    """CodeAnt on #405: an approval that started before the latest submission is stale."""
    audit = _audit(in_tenant, tenant, None)
    _submit(in_tenant, tenant, audit)
    older, newer = new_id(), new_id()
    before = AT - timedelta(hours=1)
    # The older approval's start arrives first, while nothing holds the audit: refused.
    handle(in_tenant, started(tenant, audit, older, started_at=before))
    assert _state(db_rows, tenant)["approval_status"] == "none"
    handle(in_tenant, started(tenant, audit, newer, started_at=AT))
    # Late level and outcome events of the older approval change nothing.
    handle(in_tenant, started(tenant, audit, older, change="level", started_at=before))
    handle(in_tenant, decided(tenant, audit, older, "rejected", "Old", started_at=before))
    state = _state(db_rows, tenant)
    assert (state["status"], state["approval_status"], state["approval_id"]) == (
        2,
        "pending",
        newer,
    )
    handle(in_tenant, decided(tenant, audit, newer, "approved", started_at=AT))
    assert _state(db_rows, tenant)["approval_status"] == "approved"
