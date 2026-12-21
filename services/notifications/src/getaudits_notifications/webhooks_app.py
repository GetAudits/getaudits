"""Webhook sweeper (009 T25; FR-009-31; plan A15).

An EventBridge rule invokes the webhook function every minute; the Lambda Web Adapter posts the
event to /events. Each run tries the deliveries that are due, in each tenant's own transaction,
and tells a webhook's owner when 20 failed tries in a row pause it. It is never part of the API.

    uvicorn getaudits_notifications.webhooks_app:app
        GETAUDITS_DATABASE_URL     the notifications_app connection
        GETAUDITS_WEBHOOK_KEY      the 32-byte secret key as 64 hex characters (Secrets Manager)
        and the consumer's settings (platform, public origin, email) for the owner's notice
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi import FastAPI
from getaudits_shared.ids import new_id
from getaudits_shared.sweeper import create_sweeper_app
from psycopg import AsyncCursor

from getaudits_notifications.consumer_app import notifier_from_env
from getaudits_notifications.notices import ALL_CHANNELS, Notifier, absolute, message
from getaudits_notifications.send import ItemText, Notice
from getaudits_notifications.webhooks import (
    PAUSE_AFTER_FAILURES,
    Deliverer,
    HttpsTransport,
    Transport,
    Vault,
    tenants_with_webhook_work,
)

LINK = "/notifications/webhooks"


def owner_notice(notifier: Notifier):
    """Tells the owner a webhook was paused after failing again and again."""

    async def notify(cur: AsyncCursor, webhook: dict[str, Any], now: datetime) -> None:
        people = await notifier.platform.people(webhook["tenant_id"], users=[webhook["owner_id"]])
        title = f"Webhook {webhook['name']} is paused"
        lines = [
            f"It failed {PAUSE_AFTER_FAILURES} times in a row, so GetAudits stopped sending to it.",
            "Check the address and its delivery log, then resume it.",
        ]
        notice = Notice(
            event_id=new_id(),  # each pause is told once
            key=f"webhook_paused:{webhook['id']}",
            feature="webhooks",
            name="Webhook paused",
            channels=ALL_CHANNELS,
            item=ItemText(title=title, body=lines[0], link=LINK),
            email=message(title, lines, absolute(notifier.origin, LINK)),
        )
        await notifier.sender.deliver(cur, webhook["tenant_id"], notice, people, now)

    return notify


def create_webhooks_app(
    notifier: Notifier, vault: Vault | None, transport: Transport, **kwargs: Any
) -> FastAPI:
    deliverer = Deliverer(vault, transport, owner_notice(notifier))
    return create_sweeper_app("webhooks", tenants_with_webhook_work, deliverer.sweep, **kwargs)


app = create_webhooks_app(notifier_from_env(), Vault.from_env(), HttpsTransport())
