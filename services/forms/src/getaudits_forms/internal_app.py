"""Forms internal function for analytics configuration health (009 T12; FR-009-17; plan A9).

Only the analytics function may invoke it; it is never part of the API. Operations run in the
caller's tenant as `forms_app`, so row-level security keeps them inside that tenant.

- `published_checklists`: the active checklists with a published version, each as
  `{id, name, departmentIds, failingChoices}` in id order, 5,000 a page (`after`, `next`);
  `failingChoices` says whether the published version has an answer marked as failed (so an
  action may be raised from it).

    uvicorn getaudits_forms.internal_app:app     GETAUDITS_DATABASE_URL from the environment
"""

from __future__ import annotations

import re
from typing import Any

from fastapi import FastAPI
from getaudits_shared.internal import InternalRefusal, create_internal_app
from psycopg import AsyncCursor

MAX_CHECKLISTS = 5000
_ID = re.compile(r"^[0-9a-f]{32}$")


async def published_checklists(cur: AsyncCursor, args: dict[str, Any]) -> dict[str, Any]:
    """Active published checklists by id, a page at a time: `after` the last id seen; `next` is
    the id to pass for the following page, or None on the last one."""
    after = args.get("after") or ""
    if not isinstance(after, str) or (after and not _ID.match(after)):
        raise InternalRefusal("invalid_request", "after must be a checklist id.")
    await cur.execute(
        "SELECT c.id, c.name, c.department_ids,"
        " jsonb_path_exists(v.content, 'lax $.**.failed ? (@ == true)') AS failing"
        " FROM forms.checklists c JOIN forms.checklist_versions v"
        " ON v.tenant_id = c.tenant_id AND v.id = c.published_version_id"
        " WHERE c.status = 1 AND c.id > %s ORDER BY c.id LIMIT %s",
        (after, MAX_CHECKLISTS),
    )
    rows = await cur.fetchall()
    return {
        "next": rows[-1]["id"] if len(rows) == MAX_CHECKLISTS else None,
        "checklists": [
            {
                "id": r["id"],
                "name": r["name"],
                "departmentIds": list(r["department_ids"]),
                "failingChoices": bool(r["failing"]),
            }
            for r in rows
        ],
    }


def create_forms_internal_app(**kwargs: Any) -> FastAPI:
    return create_internal_app("forms", {"published_checklists": published_checklists}, **kwargs)


app = create_forms_internal_app()
