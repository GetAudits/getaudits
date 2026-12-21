"""Actions internal function: `snapshot` for the analytics backfill (007 T4; plan A15, A16) and
the media gallery's reads (009 T7; plan A7).

Only the analytics and media functions may invoke it; it is never part of the API. The operation
runs in the caller's tenant as `actions_app`, so row-level security keeps it inside that tenant.

- `snapshot` (`after`: id or null, `limit` 1 to 500): sends `action.changed` with change
  `snapshot` through the outbox for one page of actions in id order, archived ones included, and
  answers `{"count", "next"}`; `next` is the last id when the page was full, else null.
- `media_link` (`file_id`): a short-lived link to a stored evidence file of an action that is
  not archived. Refused with `not_found` otherwise.
- `media_snapshot` (`after`: action id or null, `limit` 1 to 100 actions): sends `media.added`
  for the stored files of one page of actions that are not archived, in id order (the media
  backfill), and answers `{"count", "next"}`: files sent, and the last action id when the page
  was full, else null.
- `assignee_gaps` (`location_ids`, up to 5,000; 009 T12, plan A9): the given locations no active
  assignee rule reaches: none when an active default rule exists, else those in no active
  `location` or `checklist_location` rule. Answers `{"locationIds"}` in the order given.
- `configuration_gaps` (`checklists`: up to 5,000 `{id, departmentIds}`): the checklists no
  active action configuration applies to (scoped to the checklist, to one of its departments,
  or the default), as `{"checklistIds"}` in the order given.

    uvicorn getaudits_actions.internal_app:app     GETAUDITS_DATABASE_URL from the environment
"""

from __future__ import annotations

import re
from typing import Any

from fastapi import FastAPI
from getaudits_shared.blobs import BlobStore, LocalBlobStore, S3BlobStore
from getaudits_shared.internal import InternalRefusal, create_internal_app
from psycopg import AsyncCursor
from pydantic_settings import BaseSettings, SettingsConfigDict

from getaudits_actions import media
from getaudits_actions.app import API_PREFIX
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


class InternalSettings(BaseSettings):
    """Only where the files are: the internal function needs no sign-in settings."""

    model_config = SettingsConfigDict(env_prefix="GETAUDITS_", extra="ignore")

    action_files_bucket: str | None = None
    local_blobs_dir: str | None = None
    local_blobs_secret: str | None = None


def _store_from_env() -> BlobStore | None:
    settings = InternalSettings()
    if settings.action_files_bucket:
        return S3BlobStore(settings.action_files_bucket)
    if settings.local_blobs_dir and settings.local_blobs_secret:
        return LocalBlobStore(
            settings.local_blobs_dir, settings.local_blobs_secret.encode(), prefix=API_PREFIX
        )
    return None


def media_link_op(store: BlobStore | None):
    async def media_link(cur: AsyncCursor, args: dict[str, Any]) -> dict[str, Any]:
        file_id = args.get("file_id")
        if not isinstance(file_id, str) or not _ID.match(file_id):
            raise InternalRefusal("invalid_request", "file_id must be a 32 character id.")
        await cur.execute(
            "SELECT e.storage_key, e.file_name, e.content_type FROM actions.evidence e"
            " JOIN actions.actions a ON a.tenant_id = e.tenant_id AND a.id = e.action_id"
            " WHERE e.id = %s AND e.state = 'stored' AND e.kind <> 'note' AND NOT a.archived",
            (file_id,),
        )
        row = await cur.fetchone()
        if row is None:
            raise InternalRefusal("not_found", "No such file in the gallery.")
        if store is None:
            raise InternalRefusal("files_unavailable", "File storage is not configured.")
        return {"url": store.link(row["storage_key"], row["file_name"], row["content_type"])}

    return media_link


MAX_MEDIA_ACTIONS = 100


async def media_snapshot(cur: AsyncCursor, args: dict[str, Any]) -> dict[str, Any]:
    """009 T7: the media backfill, one page of actions at a time."""
    after = args.get("after")
    limit = args.get("limit", MAX_MEDIA_ACTIONS)
    if after is not None and (not isinstance(after, str) or not _ID.match(after)):
        raise InternalRefusal("invalid_request", "after must be a 32 character id or null.")
    if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= MAX_MEDIA_ACTIONS:
        raise InternalRefusal("invalid_request", f"limit must be 1 to {MAX_MEDIA_ACTIONS}.")
    await cur.execute(
        "SELECT a.* FROM actions.actions a WHERE NOT a.archived AND a.id > %s"
        " AND EXISTS (SELECT 1 FROM actions.evidence e WHERE e.tenant_id = a.tenant_id"
        " AND e.action_id = a.id AND e.state = 'stored' AND e.kind <> 'note')"
        " ORDER BY a.id LIMIT %s",
        (after or "", limit),
    )
    rows = await cur.fetchall()
    count = 0
    for row in rows:
        count += await media.send_action(cur, row)
    return {"count": count, "next": rows[-1]["id"] if len(rows) == limit else None}


MAX_GAPS = 5000


def _id_list(value: Any, key: str) -> list[str]:
    if (
        not isinstance(value, list)
        or len(value) > MAX_GAPS
        or not all(isinstance(v, str) and _ID.match(v) for v in value)
    ):
        raise InternalRefusal("invalid_request", f"{key} must be up to {MAX_GAPS} ids.")
    return value


async def assignee_gaps(cur: AsyncCursor, args: dict[str, Any]) -> dict[str, Any]:
    locations = _id_list(args.get("location_ids"), "location_ids")
    await cur.execute(
        "SELECT bool_or(is_default) AS has_default,"
        " coalesce(array_agg(DISTINCT l) FILTER (WHERE l IS NOT NULL), '{}') AS covered"
        " FROM actions.assignee_rules r"
        " LEFT JOIN LATERAL unnest(CASE WHEN r.rule_type IN ('location', 'checklist_location')"
        " THEN r.location_ids ELSE '{}'::text[] END) AS l ON true"
        " WHERE r.status = 1"
    )
    row = await cur.fetchone()
    if row and row["has_default"]:
        return {"locationIds": []}
    covered = set(row["covered"] if row else [])
    return {"locationIds": [loc for loc in locations if loc not in covered]}


async def configuration_gaps(cur: AsyncCursor, args: dict[str, Any]) -> dict[str, Any]:
    checklists = args.get("checklists")
    if not isinstance(checklists, list) or len(checklists) > MAX_GAPS:
        raise InternalRefusal("invalid_request", f"checklists must be up to {MAX_GAPS} items.")
    wanted: list[tuple[str, list[str]]] = []
    for item in checklists:
        if not isinstance(item, dict):
            raise InternalRefusal("invalid_request", "each checklist is {id, departmentIds}.")
        [checklist] = _id_list([item.get("id")], "checklists id")
        wanted.append((checklist, _id_list(item.get("departmentIds") or [], "departmentIds")))
    await cur.execute(
        "SELECT bool_or(is_default) AS has_default,"
        " coalesce(array_agg(DISTINCT k) FILTER (WHERE k IS NOT NULL), '{}') AS checklists,"
        " coalesce(array_agg(DISTINCT d) FILTER (WHERE d IS NOT NULL), '{}') AS departments"
        " FROM actions.configurations c"
        " LEFT JOIN LATERAL unnest(c.scope_checklist_ids) AS k ON true"
        " LEFT JOIN LATERAL unnest(c.scope_department_ids) AS d ON true"
        " WHERE c.status = 1"
    )
    row = await cur.fetchone()
    if row and row["has_default"]:
        return {"checklistIds": []}
    scoped = set(row["checklists"] if row else [])
    departments = set(row["departments"] if row else [])
    return {
        "checklistIds": [
            cid for cid, deps in wanted if cid not in scoped and not departments.intersection(deps)
        ]
    }


def create_actions_internal_app(*, blob_store: BlobStore | None = None, **kwargs: Any) -> FastAPI:
    store = blob_store if blob_store is not None else _store_from_env()
    operations = {
        "snapshot": snapshot,
        "media_link": media_link_op(store),
        "media_snapshot": media_snapshot,
        "assignee_gaps": assignee_gaps,
        "configuration_gaps": configuration_gaps,
    }
    return create_internal_app("actions", operations, **kwargs)


app = create_actions_internal_app()
