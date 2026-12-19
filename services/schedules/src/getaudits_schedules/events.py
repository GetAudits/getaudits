"""Audit events from feature 005 (004 plan A11; FR-004-18; BR-004-04).

The queue consumer added in 005 opens the event's tenant transaction and calls
`apply_audit_event`. The handler is idempotent: an unknown occurrence, an event for another
tenant or audit, or a step already taken changes nothing and returns False. A skipped occurrence
never starts, and a locked one starts only inside its window.
"""

from datetime import datetime
from typing import Annotated, Literal

from getaudits_shared.activity import write_activity
from psycopg import AsyncCursor
from pydantic import BaseModel, StringConstraints

from getaudits_schedules.status import COMPLETED, IN_PROGRESS, TO_DO

Hex = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{32}$")]


class AuditEvent(BaseModel):
    tenant_id: Hex
    occurrence_id: Hex
    audit_id: Hex
    kind: Literal["started", "submitted", "reopened"]
    user_id: Hex
    user_name: Annotated[str, StringConstraints(max_length=200)] = ""
    at: datetime


async def apply_audit_event(cur: AsyncCursor, event: AuditEvent) -> bool:
    """Apply one event in the current tenant transaction; True when it changed the occurrence."""
    await cur.execute("SELECT current_setting('app.tenant_id', true) AS tenant")
    if (await cur.fetchone())["tenant"] != event.tenant_id:
        return False
    await cur.execute(
        "SELECT id, status, audit_id, locked, starts_at, ends_at FROM schedules.occurrences"
        " WHERE id = %s FOR UPDATE",
        (event.occurrence_id,),
    )
    row = await cur.fetchone()
    if row is None:
        return False
    change = _change(row, event)
    if change is None:
        return False
    sets = ", ".join(f"{k} = %s" for k in change)
    await cur.execute(
        f"UPDATE schedules.occurrences SET {sets}, updated_at = now() WHERE id = %s",  # noqa: S608  (keys fixed in _change)
        (*change.values(), event.occurrence_id),
    )
    await write_activity(
        cur,
        tenant_id=event.tenant_id,
        user_id=event.user_id,
        action=f"audit_{event.kind}",
        entity_type="occurrence",
        entity_id=event.occurrence_id,
        before={"status": row["status"], "auditId": row["audit_id"]},
        after={"status": change.get("status", row["status"]), "auditId": event.audit_id},
        request_id=None,
        schema="schedules",
    )
    return True


def _change(row: dict, event: AuditEvent) -> dict | None:
    status = row["status"]
    if event.kind == "started":
        if status != TO_DO:
            return None
        if row["locked"] and not (row["starts_at"] <= event.at < row["ends_at"]):
            return None
        return {
            "status": IN_PROGRESS,
            "audit_id": event.audit_id,
            "started_by": event.user_id,
            "started_by_name": event.user_name,
            "started_at": event.at,
        }
    if row["audit_id"] != event.audit_id:
        return None
    if event.kind == "submitted" and status == IN_PROGRESS:
        return {"status": COMPLETED, "completed_at": event.at}
    if event.kind == "reopened" and status == COMPLETED:
        return {"status": IN_PROGRESS, "completed_at": None}
    return None
