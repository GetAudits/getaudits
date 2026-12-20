"""Consumer app for the audits consumer function (005 T6; FR-005-29, FR-005-30; plan A4, A6,
A12).

An SQS event source delivers `checklist.changed` from forms, `occurrence.link_refused` from
schedules and `approval.started` and `approval.decided` from workflows (009 T4), each applied once
(the shared inbox) in the event's tenant transaction.

`checklist.changed` keeps every published version ever seen (a repeat of a version is stored
once) and the latest state of the checklist; a state older than the one stored is ignored, so
out-of-order delivery never brings back an old name or status. `occurrence.link_refused` clears
the audit's link to the occurrence and records why in the audit's activity log; the audit
carries on unlinked.

Approvals (009 plan A3; FR-009-04, 06, 07): `approval.started` marks a submitted audit pending
approval; `approval.decided` marks it approved, clears the hold when the approval was cancelled,
or, on a rejection, reopens the audit with the approver's comment as the reason (as the reopen
route does, `audit.reopened` included). Each step writes the audit's activity log. Events name
their approval, so a late event of an older approval changes nothing.

    uvicorn getaudits_audits.consumer_app:app     GETAUDITS_DATABASE_URL from the environment
"""

from __future__ import annotations

import base64
import gzip
import json

from getaudits_shared import outbox
from getaudits_shared.checklist import Content
from getaudits_shared.consumer import Handler, create_consumer_app
from getaudits_shared.events import Event
from getaudits_shared.ids import new_id
from psycopg import AsyncCursor
from psycopg.types.json import Jsonb


def unpack(content_gz: str) -> dict:
    """The version's content, checked against the shared checklist model."""
    raw = json.loads(gzip.decompress(base64.b64decode(content_gz)))
    Content.model_validate(raw)
    return raw


async def checklist_changed(cur: AsyncCursor, event: Event) -> None:
    data = event.data
    version = data["version"]
    await cur.execute(
        "INSERT INTO audits.checklist_versions (tenant_id, version_id, checklist_id,"
        " checklist_name, number, content, max_score, published_at)"
        " VALUES (%s, %s, %s, %s, %s, %s, %s, %s) ON CONFLICT DO NOTHING",
        (
            event.tenant_id,
            version["id"],
            data["checklist_id"],
            data["name"],
            version["number"],
            Jsonb(unpack(version["content_gz"])),
            version["max_score"],
            version["published_at"],
        ),
    )
    await cur.execute(
        "INSERT INTO audits.checklists (tenant_id, id, name, department_ids, tag_ids, status,"
        " in_use, version_id, event_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)"
        " ON CONFLICT (tenant_id, id) DO UPDATE SET name = excluded.name,"
        " department_ids = excluded.department_ids, tag_ids = excluded.tag_ids,"
        " status = excluded.status, in_use = excluded.in_use, version_id = excluded.version_id,"
        " event_at = excluded.event_at, received_at = now()"
        " WHERE audits.checklists.event_at <= excluded.event_at",
        (
            event.tenant_id,
            data["checklist_id"],
            data["name"],
            list(data.get("department_ids", [])),
            list(data.get("tag_ids", [])),
            data["status"],
            bool(data.get("in_use", True)),
            version["id"],
            event.at,
        ),
    )


async def link_refused(cur: AsyncCursor, event: Event) -> None:
    data = event.data
    await cur.execute(
        "UPDATE audits.audits SET occurrence_id = NULL, updated_at = now()"
        " WHERE id = %s AND occurrence_id = %s RETURNING id",
        (data["audit_id"], data["occurrence_id"]),
    )
    if await cur.fetchone() is None:
        return  # already cleared, linked elsewhere, or not an audit here
    await cur.execute(
        "INSERT INTO audits.activity_log (id, tenant_id, user_id, user_name, at, action,"
        " entity_type, entity_id, before, after) VALUES (%s, %s, NULL, NULL, %s,"
        " 'occurrence_link_refused', 'audit', %s, %s, %s)",
        (
            new_id(),
            event.tenant_id,
            event.at,
            data["audit_id"],
            Jsonb({"occurrenceId": data["occurrence_id"]}),
            Jsonb({"occurrenceId": None, "reason": data.get("reason", "")}),
        ),
    )


IN_PROGRESS, SUBMITTED = 1, 2


async def _activity(
    cur: AsyncCursor,
    event: Event,
    action: str,
    audit_id: str,
    after: dict,
    before: dict | None = None,
) -> None:
    data = event.data
    await cur.execute(
        "INSERT INTO audits.activity_log (id, tenant_id, user_id, user_name, at, action,"
        " entity_type, entity_id, before, after) VALUES (%s, %s, %s, %s, %s, %s, 'audit', %s,"
        " %s, %s)",
        (
            new_id(),
            event.tenant_id,
            data.get("user_id"),
            data.get("user_name"),
            event.at,
            action,
            audit_id,
            Jsonb(before) if before is not None else None,
            Jsonb(after),
        ),
    )


async def approval_started(cur: AsyncCursor, event: Event) -> None:
    data = event.data
    if data.get("kind") != "audit":
        return
    approval, started = data["approval_id"], data.get("started_at")
    # A submitted audit only, and never back to pending once this approval has ended.
    # Only the approval of the latest submission: one that started before it is an older
    # approval's late event, and must not take over (CodeAnt on #405). Submit clears approval_id,
    # so a different id still stored is an older approval too.
    await cur.execute(
        "UPDATE audits.audits SET approval_status = 'pending', approval_id = %s"
        " WHERE id = %s AND status = %s AND NOT archived"
        " AND (approval_id IS NULL OR (approval_id = %s AND approval_status = 'pending'))"
        " AND (%s::timestamptz IS NULL OR submitted_at <= %s::timestamptz)"
        " RETURNING id",
        (approval, data["record_id"], SUBMITTED, approval, started, started),
    )
    if await cur.fetchone() is None or data.get("change") == "overdue":
        return
    await _activity(
        cur,
        event,
        "approval_level",
        data["record_id"],
        {
            "approvalStatus": "pending",
            "workflowName": data.get("workflow_name"),
            "level": data.get("level"),
            "levels": data.get("levels"),
        },
    )


async def approval_decided(cur: AsyncCursor, event: Event) -> None:
    data = event.data
    if data.get("kind") != "audit":
        return
    outcome, approval, audit_id = data["outcome"], data["approval_id"], data["record_id"]
    status = {"approved": "approved", "rejected": "rejected", "cancelled": "none"}[outcome]
    started = data.get("started_at")
    # Not an older approval's late outcome: the audit was submitted again after it started
    # (CodeAnt on #405). A reopened audit has no submission, and takes its own approval's end.
    await cur.execute(
        "UPDATE audits.audits SET approval_status = %s, approval_id = %s"
        " WHERE id = %s AND (approval_id IS NULL OR approval_id = %s)"
        " AND approval_status IN ('none', 'pending')"
        " AND (%s::timestamptz IS NULL OR submitted_at IS NULL OR submitted_at <= %s::timestamptz)"
        " RETURNING id, status, archived, occurrence_id, submitted_at, percentage",
        (status, approval, audit_id, approval, started, started),
    )
    row = await cur.fetchone()
    if row is None:
        return
    after = {"approvalStatus": status, "workflowName": data.get("workflow_name")}
    if data.get("comment"):
        after["comment"] = data["comment"]
    await _activity(cur, event, f"approval_{outcome}", audit_id, after)
    if outcome != "rejected" or row["status"] != SUBMITTED or row["archived"]:
        return
    # FR-009-06: a rejection reopens the audit with the comment as the reason (005 reopen).
    await cur.execute(
        "UPDATE audits.audits SET status = %s, submitted_at = NULL, submitted_by = NULL,"
        " submitted_by_name = NULL, reopened_count = reopened_count + 1,"
        " revision = revision + 1, updated_at = %s WHERE id = %s",
        (IN_PROGRESS, event.at, audit_id),
    )
    percentage = None if row["percentage"] is None else float(row["percentage"])
    await _activity(
        cur,
        event,
        "reopen",
        audit_id,
        {"reason": data.get("comment") or "Rejected in approval"},
        {"submittedAt": row["submitted_at"].isoformat(), "percentage": percentage},
    )
    await outbox.enqueue(
        cur,
        "audits",
        "audit.reopened",
        {
            "audit_id": audit_id,
            "occurrence_id": row["occurrence_id"],
            "user_id": data.get("user_id"),
            "user_name": data.get("user_name"),
        },
        producer="audits",
        at=event.at,
    )


HANDLERS: dict[str, Handler] = {
    "checklist.changed": checklist_changed,
    "occurrence.link_refused": link_refused,
    "approval.started": approval_started,
    "approval.decided": approval_decided,
}

app = create_consumer_app("audits", HANDLERS)
