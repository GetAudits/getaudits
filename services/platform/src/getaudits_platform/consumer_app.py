"""Consumer app for the platform consumer function (009 T16; FR-009-21; AC-009-07; plan A11).

An SQS event source delivers `activity.recorded` from every module service's outbox; each is
applied once (the shared inbox, `platform.inbox`) in the event's tenant transaction and stored in
`platform.audit_trail`. A row already stored (the same module and log row) is left as it is.

It also keeps the tenant's AI switch from copilot's `ai.setting_changed` (010 T9; FR-010-02):
the latest change by the time it was made wins, so a late delivery never turns AI back.

    uvicorn getaudits_platform.consumer_app:app
        GETAUDITS_DATABASE_URL            the platform_app connection
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi import FastAPI
from getaudits_shared.ai import SETTING_CHANGED
from getaudits_shared.consumer import create_consumer_app
from getaudits_shared.events import Event
from getaudits_shared.trail import KIND, TRAIL_COLUMNS
from psycopg import AsyncCursor
from psycopg.types.json import Jsonb


def _text(data: dict[str, Any], key: str, limit: int) -> str | None:
    value = data.get(key)
    return None if value is None else str(value)[:limit]


def _at(value: Any, fallback: datetime) -> datetime:
    """The log row's time; the event's when it is missing or has no zone."""
    try:
        at = datetime.fromisoformat(str(value)) if value else fallback
    except ValueError:
        return fallback
    return at if at.tzinfo is not None else fallback


async def apply_recorded(cur: AsyncCursor, event: Event) -> None:
    data = event.data
    summary = data.get("summary")
    await cur.execute(
        f"INSERT INTO platform.audit_trail ({TRAIL_COLUMNS})"  # noqa: S608
        " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) ON CONFLICT DO NOTHING",
        (
            event.tenant_id,
            event.producer,
            str(data["activity_id"]),
            _at(data.get("at"), event.at),
            data.get("user_id"),
            _text(data, "user_name", 200),
            _text(data, "record_type", 100),
            _text(data, "record_id", 64),
            _text(data, "reference", 200),
            _text(data, "action", 100),
            Jsonb([str(k) for k in summary][:30] if isinstance(summary, list) else []),
        ),
    )


async def apply_ai_setting(cur: AsyncCursor, event: Event) -> None:
    data = event.data
    enabled = data.get("enabled") is True
    version = _text(data, "notice_version", 20) if enabled else None
    if enabled and not version:
        raise ValueError("an AI switch turned on names the notice accepted")
    await cur.execute(
        "INSERT INTO platform.ai_switch (tenant_id, enabled, notice_version, changed_at)"
        " VALUES (%s, %s, %s, %s) ON CONFLICT (tenant_id) DO UPDATE SET"
        " enabled = EXCLUDED.enabled, notice_version = EXCLUDED.notice_version,"
        " changed_at = EXCLUDED.changed_at"
        " WHERE platform.ai_switch.changed_at <= EXCLUDED.changed_at",
        (event.tenant_id, enabled, version, _at(data.get("changed_at"), event.at)),
    )


def create_platform_consumer_app(**kwargs: Any) -> FastAPI:
    return create_consumer_app(
        "platform", {KIND: apply_recorded, SETTING_CHANGED: apply_ai_setting}, **kwargs
    )


app = create_platform_consumer_app()
