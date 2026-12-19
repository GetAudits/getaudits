"""Platform internal function: people for notifications and reports (006 T2; plan A4, A20).

Only the reports and notifications functions may invoke it (spec Q2); it is never part of the
API. Operations run in the caller's tenant as `platform_app`, so row-level security keeps every
lookup inside that tenant.

- `recipients`: `users`, `roles`, and `location_id` with `hierarchy_level` (a hierarchy type id:
  the people placed on the location's node, or on its ancestor, of that type). Returns active
  people with a current licence, each once, as `{id, name, email}` in name order.
- `user`: one person, `{id, name, email, active}`; refused with `not_found` when not in the tenant.

    uvicorn getaudits_platform.internal_app:app     GETAUDITS_DATABASE_URL from the environment
"""

from __future__ import annotations

import re
from typing import Any

from fastapi import FastAPI
from getaudits_shared.internal import InternalRefusal, create_internal_app
from psycopg import AsyncCursor

_ID = re.compile(r"^[0-9a-f]{32}$")
MAX_IDS = 500


def _ids(args: dict[str, Any], key: str) -> list[str]:
    value = args.get(key) or []
    if not isinstance(value, list) or len(value) > MAX_IDS:
        raise InternalRefusal("invalid_request", f"{key} must be a list of at most {MAX_IDS} ids.")
    if not all(isinstance(v, str) and _ID.match(v) for v in value):
        raise InternalRefusal("invalid_request", f"{key} must hold 32 character ids.")
    return sorted(set(value))


def _one_id(args: dict[str, Any], key: str, *, required: bool) -> str | None:
    value = args.get(key)
    if value is None and not required:
        return None
    if not isinstance(value, str) or not _ID.match(value):
        raise InternalRefusal("invalid_request", f"{key} must be a 32 character id.")
    return value


async def recipients(cur: AsyncCursor, args: dict[str, Any]) -> list[dict[str, Any]]:
    users, roles = _ids(args, "users"), _ids(args, "roles")
    location = _one_id(args, "location_id", required=False)
    level = _one_id(args, "hierarchy_level", required=False)
    if level is not None and location is None:
        raise InternalRefusal("invalid_request", "hierarchy_level needs a location_id.")
    await cur.execute(
        "SELECT DISTINCT u.id, u.name, u.email FROM platform.users u"
        " WHERE u.status = 1"
        " AND (u.licence_expires_at IS NULL OR u.licence_expires_at > now()) AND ("
        "   u.id = ANY(%(users)s)"
        "   OR EXISTS (SELECT 1 FROM platform.user_roles ur"
        "     JOIN platform.roles r ON r.id = ur.role_id AND r.status = 1"
        "     WHERE ur.user_id = u.id AND ur.role_id = ANY(%(roles)s))"
        "   OR (%(level)s::char(32) IS NOT NULL AND u.hierarchy_node_id IN ("
        "     SELECT a.id FROM platform.locations l"
        "     JOIN platform.hierarchy_nodes n ON n.id = l.hierarchy_node_id"
        "     JOIN platform.hierarchy_nodes a"
        "       ON position('/' || a.id || '/' IN n.path) > 0"
        "      AND a.hierarchy_type_id = %(level)s AND a.status = 1"
        "     WHERE l.id = %(location)s)))"
        " ORDER BY u.name, u.id",
        {"users": users, "roles": roles, "level": level, "location": location},
    )
    return [{"id": r["id"], "name": r["name"], "email": r["email"]} for r in await cur.fetchall()]


async def user(cur: AsyncCursor, args: dict[str, Any]) -> dict[str, Any]:
    user_id = _one_id(args, "user_id", required=True)
    await cur.execute(
        "SELECT u.id, u.name, u.email, (u.status = 1 AND (u.licence_expires_at IS NULL"
        " OR u.licence_expires_at > now())) AS active FROM platform.users u"
        " WHERE u.id = %s",
        (user_id,),
    )
    row = await cur.fetchone()
    if row is None:
        raise InternalRefusal("not_found", "No such user.")
    return {"id": row["id"], "name": row["name"], "email": row["email"], "active": row["active"]}


OPS = {"recipients": recipients, "user": user}


def create_platform_internal_app(**kwargs: Any) -> FastAPI:
    return create_internal_app("platform", OPS, **kwargs)


app = create_platform_internal_app()
