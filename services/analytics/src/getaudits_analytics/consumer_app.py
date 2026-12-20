"""Consumer app for the analytics consumer function (007 T8; FR-007-30; plan A2, A8).

An SQS event source delivers audit and action events, each applied once (the shared inbox) in
the event's tenant transaction; `facts` keeps the copies.

    uvicorn getaudits_analytics.consumer_app:app   GETAUDITS_DATABASE_URL from the environment,
                                                  GETAUDITS_AUDITS_FUNCTION or _INVOKE_URL
"""

from __future__ import annotations

import os
from typing import Any

from fastapi import FastAPI
from getaudits_shared.consumer import Handler, create_consumer_app
from getaudits_shared.events import Event
from psycopg import AsyncCursor

from getaudits_analytics import facts
from getaudits_analytics.internal import InternalRefusal, Transport, call, transport_for

GONE = ("not_found", "not_submitted", "archived")


def reader(transport: Transport | None) -> facts.ReadAudit:
    """The submitted audit from the audits internal function, or None when it is gone."""

    async def read(tenant_id: str, audit_id: str) -> dict[str, Any] | None:
        try:
            return await call(transport, "audits", "submitted_audit", tenant_id, audit_id=audit_id)
        except InternalRefusal as refusal:
            if refusal.code in GONE:
                return None
            raise

    return read


def make_handlers(read: facts.ReadAudit) -> dict[str, Handler]:
    async def submitted(cur: AsyncCursor, event: Event) -> None:
        await facts.apply_submitted(cur, event, read)

    async def reopened(cur: AsyncCursor, event: Event) -> None:
        await facts.remove_audit(cur, event.data["audit_id"], event.at)

    async def archived(cur: AsyncCursor, event: Event) -> None:
        if event.data.get("archived", True):
            await facts.remove_audit(cur, event.data["audit_id"], event.at)
        else:
            await facts.apply_submitted(cur, event, read)

    return {
        "audit.started": facts.apply_started,
        "audit.submitted": submitted,
        "audit.reopened": reopened,
        "audit.archived": archived,
        "action.changed": facts.apply_action,
        # 009 T4: audits pending approval stay out of scores (FR-009-04).
        "approval.started": facts.apply_approval,
        "approval.decided": facts.apply_approval,
    }


def create_analytics_consumer_app(transport: Transport | None, **kwargs: Any) -> FastAPI:
    return create_consumer_app("analytics", make_handlers(reader(transport)), **kwargs)


app = create_analytics_consumer_app(
    transport_for(
        os.environ.get("GETAUDITS_AUDITS_FUNCTION"), os.environ.get("GETAUDITS_AUDITS_INVOKE_URL")
    )
)
