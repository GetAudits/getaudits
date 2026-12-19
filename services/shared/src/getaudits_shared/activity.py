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
# With the actor's name, for logs that show who changed what (004 T12); the schema's
# activity_log must have a nullable `user_name` column.
_INSERT_NAMED = (
    "INSERT INTO {}.activity_log "
    "(id, tenant_id, user_id, at, action, entity_type, entity_id, before, after, request_id,"
    " user_name) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)"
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
    user_name: str | None = None,
) -> str:
    """Insert one row and return its id. Carries ids and field values, never tokens."""
    if not _SCHEMA.fullmatch(schema):
        raise ValueError("schema must be a plain lowercase name")
    activity_id = new_id()
    values = [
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
    ]
    statement = _INSERT
    if user_name is not None:
        statement = _INSERT_NAMED
        values.append(user_name)
    await cur.execute(sql.SQL(statement).format(sql.Identifier(schema)), tuple(values))
    return activity_id
