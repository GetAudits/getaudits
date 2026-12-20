"""Consumer app for the workflows consumer function (009 T3; FR-009-03; plan A2, A4).

An SQS event source delivers, each applied once (the shared inbox) in the event's tenant
transaction:

- `audit.submitted`: start an approval when an audit workflow matches;
- `action.changed`: start one when an action is submitted for review and an action workflow
  matches; cancel a pending one when the action leaves review or is archived;
- `audit.reopened` and `audit.archived`: cancel a pending approval of that audit.

    uvicorn getaudits_workflows.consumer_app:app
        GETAUDITS_DATABASE_URL            the workflows_app connection
        GETAUDITS_PLATFORM_FUNCTION       the platform internal function (AWS), or
        GETAUDITS_PLATFORM_INVOKE_URL     its local app (127.0.0.1 only)
"""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI
from getaudits_shared.consumer import Handler, create_consumer_app
from getaudits_shared.events import Event
from psycopg import AsyncCursor
from pydantic_settings import BaseSettings, SettingsConfigDict

from getaudits_workflows import engine
from getaudits_workflows.internal import Platform, transport_for

LEFT_REVIEW = "The action left review"
REOPENED = "The audit was reopened"
ARCHIVED = "The record was archived"


class ConsumerSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="GETAUDITS_", extra="ignore")

    platform_function: str | None = None
    platform_invoke_url: str | None = None


def platform_from_env(settings: ConsumerSettings | None = None) -> Platform:
    s = settings or ConsumerSettings()
    return Platform(transport_for(s.platform_function, s.platform_invoke_url))


def make_handlers(platform: Platform) -> dict[str, Handler]:
    async def audit_submitted(cur: AsyncCursor, event: Event) -> None:
        subject = engine.audit_subject(event.data)
        await engine.start_for(cur, platform, event.tenant_id, subject, event.at)

    async def action_changed(cur: AsyncCursor, event: Event) -> None:
        data = event.data
        if data.get("change") == "submitted" and not data.get("archived"):
            subject = engine.action_subject(data)
            await engine.start_for(cur, platform, event.tenant_id, subject, event.at)
        elif data.get("status") != "submitted" or data.get("archived"):
            reason = ARCHIVED if data.get("archived") else LEFT_REVIEW
            await engine.cancel_for(
                cur, event.tenant_id, "action", data["action_id"], reason, event.at
            )

    async def audit_reopened(cur: AsyncCursor, event: Event) -> None:
        await engine.cancel_for(
            cur, event.tenant_id, "audit", event.data["audit_id"], REOPENED, event.at
        )

    async def audit_archived(cur: AsyncCursor, event: Event) -> None:
        if event.data.get("archived"):
            await engine.cancel_for(
                cur, event.tenant_id, "audit", event.data["audit_id"], ARCHIVED, event.at
            )

    return {
        "audit.submitted": audit_submitted,
        "action.changed": action_changed,
        "audit.reopened": audit_reopened,
        "audit.archived": audit_archived,
    }


def create_workflows_consumer_app(platform: Platform, **kwargs: Any) -> FastAPI:
    return create_consumer_app("workflows", make_handlers(platform), **kwargs)


app = create_workflows_consumer_app(platform_from_env())
