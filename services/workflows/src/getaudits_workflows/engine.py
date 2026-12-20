"""Approvals: matching, levels, decisions and their events (009 T3; FR-009-03, 05 to 07;
BR-009-01, 02; plan A2 to A4, A6).

A submitted audit (`audit.submitted`) or an action submitted for review (`action.changed` with
the change `submitted`) is matched against the tenant's active workflows of that kind. A workflow
matches when the record is inside its scope (an empty list means any) and every condition it
sets holds. The most specific match wins: checklist and location, then checklist, then location,
then the rest; ties go to the most recently updated (FR-009-03).

An approval keeps a copy of the workflow's chain (BR-009-02). Each level's approvers are resolved
when the level starts (plan A4), without the submitter (BR-009-01): a level left with nobody is
skipped and the log says why; with no level left, the approval is approved.

Events (plan A2): `approval.started` each time a level starts (`change` `started` for the first,
`level` for the next ones, `overdue` once when a level passes its due time) and
`approval.decided` when the approval ends (`outcome` approved, rejected or cancelled). Audits and
actions hold the record while it is pending and apply the outcome (plan A3); notifications tell
the approvers and the submitter.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from getaudits_shared import outbox
from getaudits_shared.activity import write_activity
from getaudits_shared.ids import new_id
from psycopg import AsyncCursor
from psycopg.types.json import Jsonb

from getaudits_workflows.internal import Platform, Submitter

PRODUCER = "workflows"
SCHEMA = "workflows"
PENDING, APPROVED, REJECTED, CANCELLED = "pending", "approved", "rejected", "cancelled"
NOBODY_ELSE = "No approver other than the submitter"
NOBODY = "No active approver"


@dataclass(frozen=True)
class Subject:
    """What a workflow is matched against: one submitted audit or action."""

    kind: str
    record_id: str
    reference: str
    company_id: str | None
    location_id: str | None
    checklist_id: str | None
    department_ids: tuple[str, ...]
    submitted_by: str | None
    submitted_by_name: str | None
    percentage: float | None = None
    failed_count: int = 0
    priority: str | None = None
    action_type: str | None = None
    checklist_tag_ids: tuple[str, ...] = ()


def _text(value: Any, most: int) -> str:
    return str(value or "")[:most]


def audit_subject(data: dict[str, Any]) -> Subject:
    pct = data.get("percentage")
    return Subject(
        kind="audit",
        record_id=data["audit_id"],
        reference=_text(data.get("report_no"), 64),
        company_id=data.get("company_id"),
        location_id=data.get("location_id"),
        checklist_id=data.get("checklist_id"),
        department_ids=tuple(data.get("department_ids") or ()),
        submitted_by=data.get("user_id") or data.get("auditor_id"),
        submitted_by_name=_text(data.get("user_name") or data.get("auditor_name"), 200) or None,
        percentage=float(pct) if pct is not None else None,
        failed_count=int(data.get("failed_count") or 0),
        checklist_tag_ids=tuple(data.get("tag_ids") or ()),
    )


def action_subject(data: dict[str, Any]) -> Subject:
    return Subject(
        kind="action",
        record_id=data["action_id"],
        reference=_text(data.get("number"), 64),
        company_id=data.get("company_id"),
        location_id=data.get("location_id"),
        checklist_id=data.get("checklist_id"),
        department_ids=(),
        submitted_by=data.get("user_id"),
        submitted_by_name=_text(data.get("user_name"), 200) or None,
        priority=data.get("priority"),
        action_type=data.get("action_type"),
    )


def _in(ids: list[str], value: str | None) -> bool:
    return not ids or (value is not None and value in ids)


def _label_in(labels: list[str], value: str | None) -> bool:
    folded = {label.casefold() for label in labels}
    return not labels or (value is not None and value.casefold() in folded)


def matches(row: dict[str, Any], subject: Subject, role_ids: tuple[str, ...]) -> bool:
    """The record is inside the workflow's scope and every condition the workflow sets holds."""
    if row["kind"] != subject.kind:
        return False
    if not (
        _in(row["company_ids"], subject.company_id)
        and _in(row["location_ids"], subject.location_id)
        and _in(row["checklist_ids"], subject.checklist_id)
    ):
        return False
    if row["department_ids"] and not set(row["department_ids"]) & set(subject.department_ids):
        return False
    if row["submitter_role_ids"] and not set(row["submitter_role_ids"]) & set(role_ids):
        return False
    below = row["score_below"]
    if below is not None and (subject.percentage is None or subject.percentage >= float(below)):
        return False
    if row["any_failed"] and subject.failed_count <= 0:
        return False
    return _label_in(row["priorities"], subject.priority) and _label_in(
        row["action_types"], subject.action_type
    )


def specificity(row: dict[str, Any]) -> int:
    """FR-009-03: checklist and location, then checklist, then location, then all."""
    checklist, location = bool(row["checklist_ids"]), bool(row["location_ids"])
    if checklist and location:
        return 3
    if checklist:
        return 2
    return 1 if location else 0


def best_match(
    rows: list[dict[str, Any]], subject: Subject, role_ids: tuple[str, ...]
) -> dict[str, Any] | None:
    found = [r for r in rows if matches(r, subject, role_ids)]
    if not found:
        return None
    # Ties go to the most recently updated; the id keeps the choice stable.
    found.sort(key=lambda r: (specificity(r), r["updated_at"], r["id"]), reverse=True)
    return found[0]


async def _workflows_of(cur: AsyncCursor, kind: str) -> list[dict[str, Any]]:
    await cur.execute(
        "SELECT * FROM workflows.workflows WHERE kind = %s AND status = 1 ORDER BY id", (kind,)
    )
    return list(await cur.fetchall())


async def write_log(
    cur: AsyncCursor,
    tenant_id: str,
    action: str,
    approval_id: str,
    after: dict[str, Any],
    *,
    user_id: str | None = None,
    user_name: str | None = None,
    request_id: str | None = None,
) -> None:
    await write_activity(
        cur,
        tenant_id=tenant_id,
        user_id=user_id,
        action=action,
        entity_type="approval",
        entity_id=approval_id,
        before=None,
        after=after,
        request_id=request_id,
        schema=SCHEMA,
        user_name=user_name,
    )


def _base(row: dict[str, Any]) -> dict[str, Any]:
    """What every approval event carries: the approval, its record and where it sits."""
    return {
        "approval_id": row["id"],
        "kind": row["kind"],
        "record_id": row["record_id"],
        "reference": row["reference"],
        "workflow_id": row["workflow_id"],
        "workflow_name": row["workflow_name"],
        "company_id": row["company_id"],
        "location_id": row["location_id"],
        "checklist_id": row["checklist_id"],
        "submitted_by": row["submitted_by"],
        "submitted_by_name": row["submitted_by_name"],
        "levels": len(row["chain"]),
        # The record's consumers drop events of an approval that started before the record's
        # latest submission: a late event of an older approval (CodeAnt on #405).
        "started_at": row["started_at"].isoformat(),
    }


async def level_event(cur: AsyncCursor, row: dict[str, Any], change: str, at: datetime) -> None:
    await outbox.enqueue(
        cur,
        SCHEMA,
        "approval.started",
        {
            **_base(row),
            "change": change,
            "level": row["current_level"],
            "approver_ids": list(row["approver_ids"]),
            "level_started_at": row["level_started_at"].isoformat(),
            "due_at": row["level_due_at"].isoformat(),
        },
        producer=PRODUCER,
        at=at,
    )


async def decided_event(
    cur: AsyncCursor,
    row: dict[str, Any],
    outcome: str,
    at: datetime,
    *,
    comment: str | None = None,
    user_id: str | None = None,
    user_name: str | None = None,
) -> None:
    await outbox.enqueue(
        cur,
        SCHEMA,
        "approval.decided",
        {
            **_base(row),
            "outcome": outcome,
            "level": row["current_level"],
            "comment": comment,
            "user_id": user_id,
            "user_name": user_name,
            "decided_at": at.isoformat(),
        },
        producer=PRODUCER,
        at=at,
    )


async def _approvers(
    platform: Platform,
    tenant_id: str,
    level: dict[str, Any],
    submitter: Submitter | None,
    submitted_by: str | None,
) -> tuple[list[str], bool]:
    """The level's active approvers without the submitter, and whether the submitter was one."""
    users = list(level["approver_user_ids"])
    if level["submitter_manager"] and submitter is not None and submitter.manager_id:
        users.append(submitter.manager_id)
    people = await platform.people(
        tenant_id, users=sorted(set(users)), roles=list(level["approver_role_ids"])
    )
    ids = sorted({p.user_id for p in people})
    if submitted_by and submitted_by in ids:
        ids.remove(submitted_by)
        return ids, True
    return ids, False


async def _reload(cur: AsyncCursor, approval_id: str) -> dict[str, Any]:
    await cur.execute("SELECT * FROM workflows.approvals WHERE id = %s", (approval_id,))
    return await cur.fetchone()


async def start_level(
    cur: AsyncCursor,
    platform: Platform,
    tenant_id: str,
    row: dict[str, Any],
    level_no: int,
    now: datetime,
    *,
    submitter: Submitter | None = None,
    first: bool = False,
    user_id: str | None = None,
    user_name: str | None = None,
) -> dict[str, Any]:
    """Start `level_no`, skipping levels nobody but the submitter could decide (BR-009-01);
    approve the approval when no level is left. Returns the approval as it now stands."""
    chain = row["chain"]
    if submitter is None and any(level["submitter_manager"] for level in chain[level_no - 1 :]):
        submitter = await platform.submitter(tenant_id, row["submitted_by"])
    for number in range(level_no, len(chain) + 1):
        level = chain[number - 1]
        ids, had_submitter = await _approvers(
            platform, tenant_id, level, submitter, row["submitted_by"]
        )
        if ids:
            await cur.execute(
                "UPDATE workflows.approvals SET current_level = %s, approver_ids = %s,"
                " level_started_at = %s, level_due_at = %s, notified_overdue_at = NULL,"
                " updated_at = %s WHERE id = %s",
                (number, ids, now, now + timedelta(hours=level["due_hours"]), now, row["id"]),
            )
            row = await _reload(cur, row["id"])
            await write_log(
                cur, tenant_id, "level", row["id"], {"level": number, "approverIds": ids}
            )
            await level_event(cur, row, "started" if first and number == 1 else "level", now)
            return row
        reason = NOBODY_ELSE if had_submitter else NOBODY
        await cur.execute(
            "INSERT INTO workflows.approval_steps (tenant_id, id, approval_id, level,"
            " decision, comment, decided_at) VALUES (%s, %s, %s, %s, 'skipped', %s, %s)",
            (tenant_id, new_id(), row["id"], number, reason, now),
        )
        await cur.execute(
            "UPDATE workflows.approvals SET current_level = %s, approver_ids = '{}',"
            " updated_at = %s WHERE id = %s",
            (number, now, row["id"]),
        )
        await write_log(cur, tenant_id, "skip", row["id"], {"level": number, "reason": reason})
    await cur.execute(
        "UPDATE workflows.approvals SET status = 'approved', approver_ids = '{}',"
        " decided_at = %s, updated_at = %s WHERE id = %s",
        (now, now, row["id"]),
    )
    row = await _reload(cur, row["id"])
    await write_log(
        cur,
        tenant_id,
        "approve",
        row["id"],
        {"status": APPROVED},
        user_id=user_id,
        user_name=user_name,
    )
    await decided_event(cur, row, APPROVED, now, user_id=user_id, user_name=user_name)
    return row


async def start_for(
    cur: AsyncCursor, platform: Platform, tenant_id: str, subject: Subject, now: datetime
) -> dict[str, Any] | None:
    """Start an approval when an active workflow matches; None when none does or the record
    already has a pending approval (a redelivered or repeated submission)."""
    rows = await _workflows_of(cur, subject.kind)
    if not rows:
        return None
    await cur.execute(
        "SELECT 1 FROM workflows.approvals WHERE kind = %s AND record_id = %s"
        " AND status = 'pending'",
        (subject.kind, subject.record_id),
    )
    if await cur.fetchone():
        return None
    needs_submitter = any(r["submitter_role_ids"] for r in rows) or any(
        level["submitter_manager"] for r in rows for level in r["levels"]
    )
    submitter = (
        await platform.submitter(tenant_id, subject.submitted_by) if needs_submitter else None
    )
    workflow = best_match(rows, subject, submitter.role_ids if submitter else ())
    if workflow is None:
        return None
    approval_id = new_id()
    await cur.execute(
        "INSERT INTO workflows.approvals (tenant_id, id, workflow_id, workflow_name, kind,"
        " record_id, reference, company_id, location_id, checklist_id, department_ids,"
        " checklist_tag_ids, submitted_by, submitted_by_name, chain, current_level,"
        " level_started_at, level_due_at, started_at, updated_at)"
        " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 1, %s, %s, %s, %s)",
        (
            tenant_id,
            approval_id,
            workflow["id"],
            workflow["name"],
            subject.kind,
            subject.record_id,
            subject.reference,
            subject.company_id,
            subject.location_id,
            subject.checklist_id,
            list(subject.department_ids),
            list(subject.checklist_tag_ids),
            subject.submitted_by,
            subject.submitted_by_name,
            Jsonb(workflow["levels"]),
            now,
            now,
            now,
            now,
        ),
    )
    row = await _reload(cur, approval_id)
    await write_log(
        cur,
        tenant_id,
        "start",
        approval_id,
        {
            "workflowId": workflow["id"],
            "workflowVersion": workflow["version"],
            "kind": subject.kind,
            "recordId": subject.record_id,
        },
        user_id=subject.submitted_by,
        user_name=subject.submitted_by_name,
    )
    return await start_level(cur, platform, tenant_id, row, 1, now, submitter=submitter, first=True)


async def cancel_for(
    cur: AsyncCursor, tenant_id: str, kind: str, record_id: str, reason: str, now: datetime
) -> bool:
    """End a pending approval because its record moved on without it (reopened, archived, or an
    action no longer submitted)."""
    await cur.execute(
        "SELECT * FROM workflows.approvals WHERE kind = %s AND record_id = %s"
        " AND status = 'pending' FOR UPDATE",
        (kind, record_id),
    )
    row = await cur.fetchone()
    if row is None:
        return False
    await cur.execute(
        "UPDATE workflows.approvals SET status = 'cancelled', decided_at = %s, updated_at = %s"
        " WHERE id = %s",
        (now, now, row["id"]),
    )
    row = await _reload(cur, row["id"])
    await write_log(cur, tenant_id, "cancel", row["id"], {"reason": reason})
    await decided_event(cur, row, CANCELLED, now, comment=reason)
    return True
