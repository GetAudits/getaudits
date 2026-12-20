"""Consumer app for the schedules consumer function (005 T3; FR-005-28, 29; 005 plan A4, A12).

An SQS event source delivers `audit.started`, `audit.submitted` and `audit.reopened`; each is
applied to its occurrence with `apply_audit_event` in the event's tenant transaction. When a start
cannot link (the occurrence was skipped, taken by another audit, locked outside its window, or is
unknown), the consumer sends `occurrence.link_refused` back so the audit carries on unlinked.
When a submit completes the occurrence it sends `occurrence.changed` with reason `completed`
(006 T24), so notifications tells the occurrence's assignees.

    uvicorn getaudits_schedules.consumer_app:app     GETAUDITS_DATABASE_URL from the environment
"""

from __future__ import annotations

from datetime import datetime

from getaudits_shared import outbox
from getaudits_shared.consumer import Handler, create_consumer_app
from getaudits_shared.events import Event
from psycopg import AsyncCursor

from getaudits_schedules.events import AuditEvent, apply_audit_event
from getaudits_schedules.notices import send_completed
from getaudits_schedules.status import SKIPPED, TO_DO

PRODUCER = "schedules"


def link_refusal(row: dict | None, audit_id: str, at: datetime) -> str | None:
    """Why a start could not link to this occurrence, or None when it linked or was a repeat."""
    if row is None:
        return "not_found"
    if row["status"] == SKIPPED:
        return "skipped"
    if row["status"] != TO_DO:
        return None if row["audit_id"] == audit_id else "taken"
    if row["locked"] and not (row["starts_at"] <= at < row["ends_at"]):
        return "locked"
    return None


async def _apply(cur: AsyncCursor, event: Event) -> None:
    data = event.data
    occurrence_id = data.get("occurrence_id")
    if not occurrence_id:
        return
    audit_event = AuditEvent(
        tenant_id=event.tenant_id,
        occurrence_id=occurrence_id,
        audit_id=data["audit_id"],
        kind=event.kind.removeprefix("audit."),
        user_id=data["user_id"],
        user_name=data.get("user_name", ""),
        at=event.at,
    )
    if await apply_audit_event(cur, audit_event):
        if event.kind == "audit.submitted":
            await send_completed(
                cur,
                occurrence_id,
                audit_id=audit_event.audit_id,
                report_no=data.get("report_no"),
                by_user_id=audit_event.user_id,
            )
        return
    if event.kind != "audit.started":
        return
    await cur.execute(
        "SELECT status, audit_id, locked, starts_at, ends_at FROM schedules.occurrences"
        " WHERE id = %s",
        (occurrence_id,),
    )
    reason = link_refusal(await cur.fetchone(), audit_event.audit_id, event.at)
    if reason is not None:
        await outbox.enqueue(
            cur,
            "schedules",
            "occurrence.link_refused",
            {"audit_id": audit_event.audit_id, "occurrence_id": occurrence_id, "reason": reason},
            producer=PRODUCER,
        )


HANDLERS: dict[str, Handler] = {
    "audit.started": _apply,
    "audit.submitted": _apply,
    "audit.reopened": _apply,
}

app = create_consumer_app("schedules", HANDLERS)
