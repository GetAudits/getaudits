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
from getaudits_actions.raising import Actor, AuditRef, Draft, Place, raise_action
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
        if configuration is None or configuration["apply_mode"] != "on_failure":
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

    return {"audit.submitted": submitted, "audit.reopened": reopened, "audit.archived": archived}


def create_actions_consumer_app(transport: Transport | None = None, **kwargs: Any) -> FastAPI:
    return create_consumer_app("actions", make_handlers(transport), **kwargs)


HANDLERS = make_handlers(None)
app = create_actions_consumer_app(transport_from_env())
