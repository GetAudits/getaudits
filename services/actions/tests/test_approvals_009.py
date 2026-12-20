"""Approval state on actions (009 T4; FR-009-04, 06, 07; plan A3)."""

from getaudits_actions.consumer_app import make_handlers
from getaudits_shared.events import Event
from getaudits_shared.ids import new_id

from .conftest import NOW
from .test_lifecycle import post, reviewer, submitted

APPROVER = "9" * 32


def started(tenant, action_id, approval, change="started", kind="action") -> Event:
    return Event(
        id=new_id(),
        kind="approval.started",
        tenant_id=tenant,
        at=NOW,
        producer="workflows",
        data={
            "approval_id": approval,
            "kind": kind,
            "record_id": action_id,
            "workflow_name": "High priority",
            "change": change,
            "level": 1,
            "levels": 1,
            "approver_ids": [APPROVER],
        },
    )


def decided(tenant, action_id, approval, outcome, comment=None) -> Event:
    return Event(
        id=new_id(),
        kind="approval.decided",
        tenant_id=tenant,
        at=NOW,
        producer="workflows",
        data={
            "approval_id": approval,
            "kind": "action",
            "record_id": action_id,
            "workflow_name": "High priority",
            "outcome": outcome,
            "comment": comment,
            "user_id": APPROVER,
            "user_name": "Ann Approver",
        },
    )


def handle(in_tenant, platform, event):
    handlers = make_handlers(platform)
    return in_tenant(event.tenant_id, lambda cur: handlers[event.kind](cur, event))


def test_pending_holds_review_until_the_approval_ends(api, tenant, platform, in_tenant):
    """FR-009-04: the normal reviewer cannot close while pending; approved, they can."""
    action, _ = submitted(api, tenant, platform)
    approval = new_id()
    handle(in_tenant, platform, started(tenant, action["id"], approval))
    rev = reviewer(api, tenant)
    got = api.client.get(f"/api/actions/actions/{action['id']}", headers=rev).json()
    assert got["approvalStatus"] == "pending"
    r = post(api, f"{action['id']}/close", rev)
    assert (r.status_code, r.json()["error"]["code"]) == (409, "approval_pending")
    abilities = api.client.get(f"/api/actions/actions/{action['id']}/abilities", headers=rev)
    assert abilities.json()["review"] is False
    handle(in_tenant, platform, decided(tenant, action["id"], approval, "approved"))
    r = post(api, f"{action['id']}/close", rev)
    assert r.status_code == 200, r.text
    assert (r.json()["status"], r.json()["approvalStatus"]) == ("closed", "approved")


def test_rejection_returns_the_action_with_the_comment(api, tenant, platform, in_tenant, db_rows):
    action, person = submitted(api, tenant, platform)
    approval = new_id()
    handle(in_tenant, platform, started(tenant, action["id"], approval))
    handle(in_tenant, platform, decided(tenant, action["id"], approval, "rejected", "No photo"))
    [row] = db_rows(tenant, "SELECT status, rejected_reason, approval_status FROM actions.actions")
    assert (row["status"], row["rejected_reason"], row["approval_status"]) == (
        4,
        "No photo",
        "rejected",
    )
    sent = db_rows(
        tenant,
        "SELECT data -> 'data' AS d FROM actions.outbox WHERE kind = 'action.changed'",
    )
    last = [s["d"] for s in sent if s["d"]["change"] == "rejected"]
    assert len(last) == 1
    assert (last[0]["reason"], last[0]["user_id"], last[0]["status"]) == (
        "No photo",
        APPROVER,
        "rejected",
    )
    log = db_rows(
        tenant,
        "SELECT action FROM actions.activity_log WHERE entity_id = %s"
        " AND action IN ('approval_level', 'approval_rejected', 'reject')",
        (action["id"],),
    )
    assert sorted(r["action"] for r in log) == ["approval_level", "approval_rejected", "reject"]
    # A new submission starts with no approval.
    from .test_lifecycle import worker

    r = post(api, f"{action['id']}/submit", worker(api, tenant, person))
    assert r.status_code == 200, r.text
    assert r.json()["approvalStatus"] == "none"


def test_cancelled_and_foreign_events_change_nothing_more(
    api, tenant, platform, in_tenant, db_rows
):
    action, _ = submitted(api, tenant, platform)
    approval = new_id()
    handle(in_tenant, platform, started(tenant, action["id"], approval, kind="audit"))
    assert (
        db_rows(tenant, "SELECT approval_status FROM actions.actions")[0]["approval_status"]
        == "none"
    )
    handle(in_tenant, platform, started(tenant, action["id"], approval))
    handle(in_tenant, platform, decided(tenant, action["id"], new_id(), "approved"))
    handle(in_tenant, platform, decided(tenant, action["id"], approval, "cancelled"))
    handle(in_tenant, platform, started(tenant, action["id"], approval, change="level"))
    [row] = db_rows(tenant, "SELECT status, approval_status FROM actions.actions")
    assert (row["status"], row["approval_status"]) == (3, "none")
