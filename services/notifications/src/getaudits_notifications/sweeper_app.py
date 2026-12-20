"""Notifications sweeper (006 T25; plan A13; FR-006-35, 36).

An EventBridge rule invokes the sweeper function every 15 minutes; the Lambda Web Adapter posts
the event to /events. Each run removes in-app items older than 90 days and sends the overdue and
escalation notifications that are due (`sweep.py`). It is never part of the API.

    uvicorn getaudits_notifications.sweeper_app:app
        GETAUDITS_DATABASE_URL and the consumer's settings (platform, public origin, email)
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi import FastAPI
from getaudits_shared.sweeper import create_sweeper_app
from psycopg import AsyncCursor

from getaudits_notifications.consumer_app import notifier_from_env
from getaudits_notifications.notices import Notifier
from getaudits_notifications.sweep import sweep_tenant, tenants_with_work


def create_notifications_sweeper_app(notifier: Notifier, **kwargs: Any) -> FastAPI:
    async def sweep(cur: AsyncCursor, now: datetime) -> int:
        return await sweep_tenant(notifier, cur, now)

    return create_sweeper_app("notifications", tenants_with_work, sweep, **kwargs)


app = create_notifications_sweeper_app(notifier_from_env())
