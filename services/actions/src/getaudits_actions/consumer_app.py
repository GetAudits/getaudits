"""Consumer app for the actions consumer function (006 T7; FR-006-03, 06; plan A2, A6, A8, A10).

An SQS event source delivers audit events from the audits service, each applied once (the shared
inbox) in the event's tenant transaction.

- `audit.submitted`: keep a copy of the submission (repeat detection by audits, and the details
  of an action raised by hand on a submitted audit), make the tenant's default configuration on
  its first event (A6), then raise one action per failed question whose applying configuration
  raises on failure (A8), following the duplicate and repeat rules.
- `audit.reopened`: the copy is withdrawn until the audit is submitted again; open actions of
  the audit get a note in their activity log.
- `audit.archived`: the copy is withdrawn (or put back, on restore); actions get a note.
- `approval.started` and `approval.decided` (009 T4; plan A3; FR-009-04, 06, 07): a submitted
  action is held pending approval (its reviewer cannot close or reject it), then approved (the
  reviewer closes it as usual), released when the approval was cancelled, or, on a rejection,
  sent back to its assignees with the approver's comment (`action.changed`, change
  `rejected`). Each step writes the action's activity log.

    uvicorn getaudits_actions.consumer_app:app     GETAUDITS_DATABASE_URL from the environment,
                                                   GETAUDITS_PLATFORM_FUNCTION or _INVOKE_URL
"""

from __future__ import annotations

from datetime import date
from typing import Any

from fastapi import FastAPI
from getaudits_shared.consumer import Handler, create_consumer_app
from getaudits_shared.events import Event
from getaudits_shared.ids import new_id
from psycopg import AsyncCursor
from psycopg.types.json import Jsonb

from getaudits_actions import matching
from getaudits_actions.platform import Platform, Transport, transport_from_env
from getaudits_actions.raising import (
    REJECTED,
    SUBMITTED,
    Actor,
    AuditRef,
    Draft,
    Place,
    raise_action,
    send_changed,
)
from getaudits_actions.routes.actions import assignees_of
from getaudits_actions.routes.configurations import ensure_default

AUTOMATIC = "Automatic"


async def _note(cur: AsyncCursor, event: Event, action: str, after: dict[str, Any]) -> None:
    """A note on every action of the audit, in each action's own activity log."""
    data = event.data
    await cur.execute("SELECT id FROM actions.actions WHERE audit_id = %s", (data["audit_id"],))
    for row in await cur.fetchall():
        await cur.execute(
            "INSERT INTO actions.activity_log (id, tenant_id, user_id, user_name, at, action,"
            " entity_type, entity_id, before, after) VALUES (%s, %s, %s, %s, %s, %s, 'action',"
            " %s, NULL, %s)",
            (
                new_id(),
                event.tenant_id,
                data.get("user_id"),
                data.get("user_name"),
                event.at,
                action,
                row["id"],
                Jsonb({"auditId": data["audit_id"], **after}),
            ),
        )


async def _log_action(
    cur: AsyncCursor,
    event: Event,
    action: str,
    action_id: str,
    after: dict[str, Any],
    before: dict[str, Any] | None = None,
) -> None:
    data = event.data
    await cur.execute(
        "INSERT INTO actions.activity_log (id, tenant_id, user_id, user_name, at, action,"
        " entity_type, entity_id, before, after) VALUES (%s, %s, %s, %s, %s, %s, 'action',"
        " %s, %s, %s)",
        (
            new_id(),
            event.tenant_id,
            data.get("user_id"),
            data.get("user_name"),
            event.at,
            action,
            action_id,
            Jsonb(before) if before is not None else None,
            Jsonb(after),
        ),
    )


async def approval_started(cur: AsyncCursor, event: Event) -> None:
    data = event.data
    if data.get("kind") != "action":
        return
    approval, started = data["approval_id"], data.get("started_at")
    # Only the approval of the latest submission: one that started before it is an older
    # approval's late event, and must not take over (CodeAnt on #405). Submit clears approval_id,
    # so a different id still stored is an older approval too.
    await cur.execute(
        "UPDATE actions.actions SET approval_status = 'pending', approval_id = %s"
        " WHERE id = %s AND status = %s AND NOT archived"
        " AND (approval_id IS NULL OR (approval_id = %s AND approval_status = 'pending'))"
        " AND (%s::timestamptz IS NULL OR submitted_at <= %s::timestamptz)"
        " RETURNING id",
        (approval, data["record_id"], SUBMITTED, approval, started, started),
    )
    if await cur.fetchone() is None or data.get("change") == "overdue":
        return
    await _log_action(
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
    if data.get("kind") != "action":
        return
    outcome, approval, action_id = data["outcome"], data["approval_id"], data["record_id"]
    status = {"approved": "approved", "rejected": "rejected", "cancelled": "none"}[outcome]
    started = data.get("started_at")
    # Not an older approval's late outcome: the action was submitted again after it started
    # (CodeAnt on #405).
    await cur.execute(
        "UPDATE actions.actions SET approval_status = %s, approval_id = %s"
        " WHERE id = %s AND (approval_id IS NULL OR approval_id = %s)"
        " AND approval_status IN ('none', 'pending')"
        " AND (%s::timestamptz IS NULL OR submitted_at IS NULL OR submitted_at <= %s::timestamptz)"
        " RETURNING status, archived",
        (status, approval, action_id, approval, started, started),
    )
    row = await cur.fetchone()
    if row is None:
        return
    after: dict[str, Any] = {"approvalStatus": status, "workflowName": data.get("workflow_name")}
    if data.get("comment"):
        after["comment"] = data["comment"]
    await _log_action(cur, event, f"approval_{outcome}", action_id, after)
    if outcome != "rejected" or row["status"] != SUBMITTED or row["archived"]:
        return
    # FR-009-06: a rejection sends the action back with the comment (006 reject).
    reason = data.get("comment") or "Rejected in approval"
    await cur.execute(
        "UPDATE actions.actions SET status = %s, rejected_reason = %s, revision = revision + 1,"
        " updated_at = %s WHERE id = %s RETURNING *",
        (REJECTED, reason, event.at, action_id),
    )
    new = await cur.fetchone()
    await _log_action(
        cur,
        event,
        "reject",
        action_id,
        {"status": "rejected", "reason": reason},
        {"status": "submitted"},
    )
    assignees = (await assignees_of(cur, [action_id]))[action_id]
    actor = Actor(user_id=data.get("user_id"), name=data.get("user_name") or "Approval")
    await send_changed(cur, new, assignees, "rejected", actor, {"reason": reason})


def make_handlers(transport: Transport | None) -> dict[str, Handler]:
    platform = Platform(transport)

    async def submitted(cur: AsyncCursor, event: Event) -> None:
        data = event.data
        await cur.execute(
            "INSERT INTO actions.audit_results (tenant_id, audit_id, checklist_id, location_id,"
            " report_no, submitted_at, data) VALUES (%s, %s, %s, %s, %s, %s, %s)"
            " ON CONFLICT (tenant_id, audit_id) DO UPDATE SET checklist_id = excluded.checklist_id,"
            " location_id = excluded.location_id, report_no = excluded.report_no,"
            " submitted_at = excluded.submitted_at, data = excluded.data, withdrawn = false,"
            " received_at = now()",
            (
                event.tenant_id,
                data["audit_id"],
                data["checklist_id"],
                data["location_id"],
                data["report_no"],
                data["submitted_at"],
                Jsonb(data),
            ),
        )
        await ensure_default(
            cur, event.tenant_id, user_id=None, user_name=AUTOMATIC, request_id=None
        )
        failed = data.get("failed_questions") or []
        if not failed:
            return
        configuration = await matching.applying_configuration(
            cur, data["checklist_id"], list(data.get("department_ids", []))
        )
        if configuration is None:
            return
        if configuration["apply_mode"] != "on_failure":
            # 019 FR-019-06: a question marked action required raises even when the
            # configuration raises by hand; the configuration still routes it (plan A5).
            failed = [q for q in failed if q.get("action_required")]
            if not failed:
                return
        place = Place(
            company_id=data["company_id"],
            company_name=data["company_name"],
            location_id=data["location_id"],
            location_name=data["location_name"],
            time_zone=data["time_zone"],
        )
        for question in failed:
            audit = AuditRef(
                audit_id=data["audit_id"],
                question_id=question["id"],
                question_text=question.get("text") or question["id"],
                checklist_id=data["checklist_id"],
                checklist_name=data.get("checklist_name"),
                version_id=data.get("version_id"),
                department_ids=list(data.get("department_ids", [])),
                report_no=data.get("report_no"),
                audit_date=date.fromisoformat(data["audit_date"])
                if data.get("audit_date")
                else None,
            )
            await raise_action(
                cur,
                platform,
                tenant_id=event.tenant_id,
                now=event.at,
                configuration=configuration,
                place=place,
                audit=audit,
                draft=Draft(source="automatic", title=audit.question_text),
                actor=Actor(None, AUTOMATIC),
                strict=False,
            )

    async def reopened(cur: AsyncCursor, event: Event) -> None:
        await cur.execute(
            "UPDATE actions.audit_results SET withdrawn = true WHERE audit_id = %s",
            (event.data["audit_id"],),
        )
        await _note(cur, event, "audit_reopened", {"reason": event.data.get("reason", "")})

    async def archived(cur: AsyncCursor, event: Event) -> None:
        data = event.data
        gone = bool(data.get("archived", True))
        await cur.execute(
            "UPDATE actions.audit_results SET withdrawn = %s,"
            " data = jsonb_set(data, '{archived}', to_jsonb(%s::boolean)) WHERE audit_id = %s",
            (gone, gone, data["audit_id"]),
        )
        await _note(
            cur,
            event,
            "audit_archived" if gone else "audit_restored",
            {"reason": data.get("reason", "")},
        )

    return {
        "audit.submitted": submitted,
        "audit.reopened": reopened,
        "audit.archived": archived,
        "approval.started": approval_started,
        "approval.decided": approval_decided,
    }


def create_actions_consumer_app(transport: Transport | None = None, **kwargs: Any) -> FastAPI:
    return create_consumer_app("actions", make_handlers(transport), **kwargs)


HANDLERS = make_handlers(None)
app = create_actions_consumer_app(transport_from_env())
