"""Consumer app for the notifications consumer function (006 T24; plan A2, A19, A20).

An SQS event source delivers, each applied once (the shared inbox) in the event's tenant
transaction:

- `report.ready`: distribution rules send the report (FR-006-31, 33);
- `action.changed`: the action system notifications (FR-006-34), and the action's copy that the
  sweeper reads for overdue days and escalations (T25);
- `occurrence.changed`: schedule missed, skipped, and audit submitted for an occurrence's
  assignees (FR-006-34);
- `audit.submitted`: custom notifications on score and failed answers (FR-006-35);
- `approval.started` and `approval.decided` (009 T4; FR-009-07): approvers hear an approval waits
  (and once more when overdue); the submitter hears the outcome;
- `ai.allowance_warning` (010 T3; FR-010-04): the administrator who turned AI on hears that 80
  percent of the month's AI allowance is used.

Each of these events also becomes one delivery for every active webhook that takes it (009 T25;
FR-009-31); the webhook sweeper (`webhooks_app.py`) sends them.

    uvicorn getaudits_notifications.consumer_app:app
        GETAUDITS_DATABASE_URL            the notifications_app connection
        GETAUDITS_PLATFORM_FUNCTION       the platform internal function (AWS), or
        GETAUDITS_PLATFORM_INVOKE_URL     its local app (127.0.0.1 only)
        GETAUDITS_PUBLIC_ORIGIN           the product's address, for links in emails
        GETAUDITS_SES_SENDER and GETAUDITS_SES_CONFIGURATION_SET (AWS) or GETAUDITS_MAIL_FILE
"""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI
from getaudits_shared.consumer import Handler, create_consumer_app
from getaudits_shared.events import Event
from getaudits_shared.mail import transport_from_env
from psycopg import AsyncCursor
from pydantic_settings import BaseSettings, SettingsConfigDict

from getaudits_notifications.internal import Platform, transport_for
from getaudits_notifications.notices import Notifier
from getaudits_notifications.send import Sender
from getaudits_notifications.sweep import keep_action
from getaudits_notifications.webhooks import queue as queue_webhooks


class ConsumerSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="GETAUDITS_", extra="ignore")

    platform_function: str | None = None
    platform_invoke_url: str | None = None
    # The product's address (`https://...`): report and page links in emails start with it.
    public_origin: str | None = None


def notifier_from_env(settings: ConsumerSettings | None = None) -> Notifier:
    s = settings or ConsumerSettings()
    return Notifier(
        Platform(transport_for(s.platform_function, s.platform_invoke_url)),
        Sender(transport_from_env()),
        s.public_origin,
    )


def make_handlers(notifier: Notifier) -> dict[str, Handler]:
    async def report_ready(cur: AsyncCursor, event: Event) -> None:
        await notifier.report_ready(cur, event.tenant_id, event.id, event.data, event.at)

    async def action_changed(cur: AsyncCursor, event: Event) -> None:
        # The sweeper's copy for overdue days and escalations (T25), then the system notice.
        await keep_action(cur, event.tenant_id, event.data, event.at)
        await notifier.action_changed(cur, event.tenant_id, event.id, event.data, event.at)

    async def occurrence_changed(cur: AsyncCursor, event: Event) -> None:
        await notifier.occurrence_changed(cur, event.tenant_id, event.id, event.data, event.at)

    async def audit_submitted(cur: AsyncCursor, event: Event) -> None:
        await notifier.audit_submitted(cur, event.tenant_id, event.id, event.data, event.at)

    async def approval_started(cur: AsyncCursor, event: Event) -> None:
        await notifier.approval_started(cur, event.tenant_id, event.id, event.data, event.at)

    async def approval_decided(cur: AsyncCursor, event: Event) -> None:
        await notifier.approval_decided(cur, event.tenant_id, event.id, event.data, event.at)

    async def ai_allowance(cur: AsyncCursor, event: Event) -> None:
        await notifier.ai_allowance(cur, event.tenant_id, event.id, event.data, event.at)

    handlers: dict[str, Handler] = {
        "approval.started": approval_started,
        "approval.decided": approval_decided,
        "ai.allowance_warning": ai_allowance,  # 010 T3
        "report.ready": report_ready,
        "action.changed": action_changed,
        "occurrence.changed": occurrence_changed,
        "audit.submitted": audit_submitted,
    }
    return {kind: _with_webhooks(handler) for kind, handler in handlers.items()}


def _with_webhooks(handler: Handler) -> Handler:
    """The handler, then the event's webhook deliveries, in the same transaction."""

    async def handle(cur: AsyncCursor, event: Event) -> None:
        await handler(cur, event)
        await queue_webhooks(cur, event.tenant_id, event.id, event.kind, event.at, event.data)

    return handle


def create_notifications_consumer_app(notifier: Notifier, **kwargs: Any) -> FastAPI:
    return create_consumer_app("notifications", make_handlers(notifier), **kwargs)


app = create_notifications_consumer_app(notifier_from_env())
