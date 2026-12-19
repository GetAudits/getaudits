"""Activity log writer (constitution Article 5). Runs inside the caller's transaction.

Each service writes the `activity_log` table of its own schema (a service reads and writes only
its own schema); the platform is the default.
"""

import re
from typing import Any

from psycopg import AsyncCursor, sql
from psycopg.types.json import Jsonb

from getaudits_shared.ids import new_id
from getaudits_shared.timeutil import utc_now

_SCHEMA = re.compile(r"^[a-z][a-z_]{0,30}$")
_INSERT = (
    "INSERT INTO {}.activity_log "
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
    schema: str = "platform",
) -> str:
    """Insert one row and return its id. Carries ids and field values, never tokens."""
    if not _SCHEMA.fullmatch(schema):
        raise ValueError("schema must be a plain lowercase name")
    activity_id = new_id()
    await cur.execute(
        sql.SQL(_INSERT).format(sql.Identifier(schema)),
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
