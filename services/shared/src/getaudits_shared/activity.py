"""Activity log writer (constitution Article 5). Runs inside the caller's transaction."""

from typing import Any

from psycopg import AsyncCursor
from psycopg.types.json import Jsonb

from getaudits_shared.ids import new_id
from getaudits_shared.timeutil import utc_now

_INSERT = (
    "INSERT INTO platform.activity_log "
    "(id, tenant_id, user_id, at, action, entity_type, entity_id, before, after, request_id) "
    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)"
)


async def write_activity(
    cur: AsyncCursor,
    *,
    tenant_id: str,
    user_id: str | None,
    action: str,
    entity_type: str,
    entity_id: str,
    before: dict[str, Any] | None,
    after: dict[str, Any] | None,
    request_id: str | None,
) -> str:
    """Insert one row and return its id. Carries ids and field values, never tokens."""
    activity_id = new_id()
    await cur.execute(
        _INSERT,
        (
            activity_id,
            tenant_id,
            user_id,
            utc_now(),
            action,
            entity_type,
            entity_id,
            Jsonb(before) if before is not None else None,
            Jsonb(after) if after is not None else None,
            request_id,
        ),
    )
    return activity_id
