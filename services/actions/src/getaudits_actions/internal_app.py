"""Actions internal function: `snapshot` for the analytics backfill (007 T4; plan A15, A16).

Only the analytics backfill may invoke it; it is never part of the API. The operation runs in the
caller's tenant as `actions_app`, so row-level security keeps it inside that tenant.

- `snapshot` (`after`: id or null, `limit` 1 to 500): sends `action.changed` with change
  `snapshot` through the outbox for one page of actions in id order, archived ones included, and
  answers `{"count", "next"}`; `next` is the last id when the page was full, else null.

    uvicorn getaudits_actions.internal_app:app     GETAUDITS_DATABASE_URL from the environment
"""

from __future__ import annotations

import re
from typing import Any

from fastapi import FastAPI
from getaudits_shared.internal import InternalRefusal, create_internal_app
from psycopg import AsyncCursor

from getaudits_actions.raising import Actor, send_changed
from getaudits_actions.routes.actions import assignees_of

_ID = re.compile(r"^[0-9a-f]{32}$")
MAX_PAGE = 500
SYSTEM = Actor(user_id=None, name="GetAudits")


async def snapshot(cur: AsyncCursor, args: dict[str, Any]) -> dict[str, Any]:
    after = args.get("after")
    limit = args.get("limit", MAX_PAGE)
    if after is not None and (not isinstance(after, str) or not _ID.match(after)):
        raise InternalRefusal("invalid_request", "after must be a 32 character id or null.")
    if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= MAX_PAGE:
        raise InternalRefusal("invalid_request", f"limit must be 1 to {MAX_PAGE}.")
    await cur.execute(
        "SELECT a.* FROM actions.actions a WHERE a.id > %s ORDER BY a.id LIMIT %s",
        (after or "", limit),
    )
    rows = await cur.fetchall()
    people = await assignees_of(cur, [r["id"] for r in rows])
    for row in rows:
        await send_changed(cur, row, people[row["id"]], "snapshot", SYSTEM)
    return {"count": len(rows), "next": rows[-1]["id"] if len(rows) == limit else None}


def create_actions_internal_app(**kwargs: Any) -> FastAPI:
    return create_internal_app("actions", {"snapshot": snapshot}, **kwargs)


app = create_actions_internal_app()
