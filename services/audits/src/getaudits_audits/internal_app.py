"""Audits internal function: one submitted audit for its report (006 T4; FR-006-42; plan A4).

Only the reports, analytics and media functions and the schedules public API function may
invoke it (006 spec Q2, 007 plan A4, 011 T9, 009 T7); it is never part of the API.
`submitted_ids` (`after`, `limit` up to 500) lists submitted, not archived audit ids in id
order for the analytics backfill. The operation runs in the caller's tenant as `audits_app`, so
row-level security keeps it inside that tenant.

- `submitted_audit` (`audit_id`): the audit as `GET /audits/{id}` shows it, the content of the
  checklist version it was answered against, and its stored attachments with short-lived
  download links (`getaudits_shared.blobs.LINK_SECONDS`). Refused with `not_found`,
  `not_submitted` or `archived`.
- `checklists` (`ids`, up to 200): the published checklists among them, from this service's copy
  of the checklist events: id, name, department and tag ids, and whether audits can start on it
  (active and in use). Ids not found are left out (011 T9: public schedules check what a key
  names).
- `media_link` (`file_id`): a short-lived link to a stored file of a submitted, not archived
  audit, for the media gallery (009 T7; plan A7). Refused with `not_found` otherwise.
- `media_snapshot` (`after`: audit id or null, `limit` 1 to 100 audits): sends `media.added`
  for the stored files of one page of submitted, not archived audits in id order (the media
  backfill) and answers `{"count", "next"}`: files sent, and the last audit id when the page
  was full, else null.
- `my_drafts` (`user_id`, `limit` 1 to 50): the user's in-progress, not archived audits, newest
  change first, and their count, for the analytics Brief (015 T1).

    uvicorn getaudits_audits.internal_app:app     GETAUDITS_DATABASE_URL from the environment
"""

from __future__ import annotations

import re
from typing import Any

from fastapi import FastAPI
from getaudits_shared.blobs import BlobStore, LocalBlobStore, S3BlobStore
from getaudits_shared.internal import InternalRefusal, create_internal_app
from psycopg import AsyncCursor, sql
from pydantic_settings import BaseSettings, SettingsConfigDict

from getaudits_audits import media
from getaudits_audits.app import API_PREFIX
from getaudits_audits.routes.audits import (
    ATTACHMENT_COLUMNS,
    AUDIT_COLUMNS,
    IN_PROGRESS,
    SUBMITTED,
    attachment_out,
    to_out,
)

_ID = re.compile(r"^[0-9a-f]{32}$")


class InternalSettings(BaseSettings):
    """Only where the files are: the internal function needs no sign-in settings."""

    model_config = SettingsConfigDict(env_prefix="GETAUDITS_", extra="ignore")

    audit_files_bucket: str | None = None
    local_blobs_dir: str | None = None
    local_blobs_secret: str | None = None


def _store_from_env() -> BlobStore | None:
    settings = InternalSettings()
    if settings.audit_files_bucket:
        return S3BlobStore(settings.audit_files_bucket)
    if settings.local_blobs_dir and settings.local_blobs_secret:
        return LocalBlobStore(
            settings.local_blobs_dir, settings.local_blobs_secret.encode(), prefix=API_PREFIX
        )
    return None


def submitted_audit_op(store: BlobStore | None):
    async def submitted_audit(cur: AsyncCursor, args: dict[str, Any]) -> dict[str, Any]:
        audit_id = args.get("audit_id")
        if not isinstance(audit_id, str) or not _ID.match(audit_id):
            raise InternalRefusal("invalid_request", "audit_id must be a 32 character id.")
        await cur.execute(
            sql.SQL(
                "SELECT {columns}, v.content FROM audits.audits a"
                " JOIN audits.checklist_versions v"
                " ON v.tenant_id = a.tenant_id AND v.version_id = a.version_id"
                " WHERE a.id = %s"
            ).format(columns=sql.SQL(AUDIT_COLUMNS)),
            (audit_id,),
        )
        row = await cur.fetchone()
        if row is None:
            raise InternalRefusal("not_found", "No such audit.")
        if row["status"] != SUBMITTED:
            raise InternalRefusal("not_submitted", "The audit is not submitted.")
        if row["archived"]:
            raise InternalRefusal("archived", "The audit is archived.")
        await cur.execute(
            sql.SQL(
                "SELECT {columns}, storage_key FROM audits.attachments"
                " WHERE audit_id = %s AND state = 'stored' ORDER BY added_at, id"
            ).format(columns=sql.SQL(ATTACHMENT_COLUMNS)),
            (audit_id,),
        )
        files = []
        for r in await cur.fetchall():
            out = attachment_out(r).model_dump(by_alias=True, mode="json")
            out["url"] = (
                store.link(r["storage_key"], r["file_name"], r["content_type"]) if store else None
            )
            files.append(out)
        return {
            "audit": to_out(row).model_dump(by_alias=True, mode="json"),
            # 007 plan A7: analytics scopes by the checklist's tags at the time of the audit.
            "tag_ids": list(row["tag_ids"]),
            "content": row["content"],
            "attachments": files,
        }

    return submitted_audit


MAX_IDS = 500


async def submitted_ids(cur: AsyncCursor, args: dict[str, Any]) -> dict[str, Any]:
    """007 plan A4: submitted, not archived audit ids in id order, for the analytics backfill."""
    after = args.get("after")
    limit = args.get("limit", MAX_IDS)
    if after is not None and (not isinstance(after, str) or not _ID.match(after)):
        raise InternalRefusal("invalid_request", "after must be a 32 character id or null.")
    if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= MAX_IDS:
        raise InternalRefusal("invalid_request", f"limit must be 1 to {MAX_IDS}.")
    await cur.execute(
        "SELECT id FROM audits.audits WHERE status = %s AND NOT archived AND id > %s"
        " ORDER BY id LIMIT %s",
        (SUBMITTED, after or "", limit),
    )
    return {"ids": [r["id"] for r in await cur.fetchall()]}


MAX_CHECKLISTS = 200


async def checklists(cur: AsyncCursor, args: dict[str, Any]) -> list[dict[str, Any]]:
    """011 T9: published checklists by id, for the schedules public API."""
    ids = args.get("ids")
    if (
        not isinstance(ids, list)
        or not 1 <= len(ids) <= MAX_CHECKLISTS
        or not all(isinstance(i, str) and _ID.match(i) for i in ids)
    ):
        raise InternalRefusal(
            "invalid_request", f"ids must be 1 to {MAX_CHECKLISTS} checklist ids."
        )
    await cur.execute(
        "SELECT id, name, department_ids, tag_ids, (status = 'active' AND in_use) AS active"
        " FROM audits.checklists WHERE id = ANY(%s) ORDER BY id",
        (ids,),
    )
    return [
        {
            "id": r["id"],
            "name": r["name"],
            "department_ids": list(r["department_ids"]),
            "tag_ids": list(r["tag_ids"]),
            "active": r["active"],
        }
        for r in await cur.fetchall()
    ]


def media_link_op(store: BlobStore | None):
    async def media_link(cur: AsyncCursor, args: dict[str, Any]) -> dict[str, Any]:
        file_id = args.get("file_id")
        if not isinstance(file_id, str) or not _ID.match(file_id):
            raise InternalRefusal("invalid_request", "file_id must be a 32 character id.")
        await cur.execute(
            "SELECT f.storage_key, f.file_name, f.content_type FROM audits.attachments f"
            " JOIN audits.audits a ON a.tenant_id = f.tenant_id AND a.id = f.audit_id"
            " WHERE f.id = %s AND f.state = 'stored' AND a.status = %s AND NOT a.archived",
            (file_id, SUBMITTED),
        )
        row = await cur.fetchone()
        if row is None:
            raise InternalRefusal("not_found", "No such file in the gallery.")
        if store is None:
            raise InternalRefusal("files_unavailable", "File storage is not configured.")
        return {"url": store.link(row["storage_key"], row["file_name"], row["content_type"])}

    return media_link


MAX_MEDIA_AUDITS = 100


async def media_snapshot(cur: AsyncCursor, args: dict[str, Any]) -> dict[str, Any]:
    """009 T7: the media backfill, one page of audits at a time."""
    after = args.get("after")
    limit = args.get("limit", MAX_MEDIA_AUDITS)
    if after is not None and (not isinstance(after, str) or not _ID.match(after)):
        raise InternalRefusal("invalid_request", "after must be a 32 character id or null.")
    if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= MAX_MEDIA_AUDITS:
        raise InternalRefusal("invalid_request", f"limit must be 1 to {MAX_MEDIA_AUDITS}.")
    await cur.execute(
        "SELECT a.id FROM audits.audits a WHERE a.status = %s AND NOT a.archived AND a.id > %s"
        " AND EXISTS (SELECT 1 FROM audits.attachments f"
        " WHERE f.tenant_id = a.tenant_id AND f.audit_id = a.id AND f.state = 'stored')"
        " ORDER BY a.id LIMIT %s",
        (SUBMITTED, after or "", limit),
    )
    ids = [r["id"] for r in await cur.fetchall()]
    count = await media.send_added(cur, ids)
    return {"count": count, "next": ids[-1] if len(ids) == limit else None}


MAX_DRAFTS = 50


async def my_drafts(cur: AsyncCursor, args: dict[str, Any]) -> dict[str, Any]:
    """015 T1 (FR-015-07): the user's in-progress, not archived audits for the Brief, newest
    change first, with their full count. Reopened audits are in progress again, so they show."""
    user_id = args.get("user_id")
    limit = args.get("limit", MAX_DRAFTS)
    if not isinstance(user_id, str) or not _ID.match(user_id):
        raise InternalRefusal("invalid_request", "user_id must be a 32 character id.")
    if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= MAX_DRAFTS:
        raise InternalRefusal("invalid_request", f"limit must be 1 to {MAX_DRAFTS}.")
    await cur.execute(
        "SELECT id, report_no, location_name, checklist_name, time_zone, started_at, updated_at,"
        " reopened_count, count(*) OVER () AS total FROM audits.audits"
        " WHERE auditor_id = %s AND status = %s AND NOT archived"
        " ORDER BY updated_at DESC, id LIMIT %s",
        (user_id, IN_PROGRESS, limit),
    )
    rows = await cur.fetchall()
    return {
        "items": [
            {
                "audit_id": r["id"],
                "report_no": r["report_no"],
                "location_name": r["location_name"],
                "checklist_name": r["checklist_name"],
                "time_zone": r["time_zone"],
                "started_at": r["started_at"].isoformat(),
                "updated_at": r["updated_at"].isoformat(),
                "reopened": r["reopened_count"] > 0,
            }
            for r in rows
        ],
        "total": rows[0]["total"] if rows else 0,
    }


def create_audits_internal_app(*, blob_store: BlobStore | None = None, **kwargs: Any) -> FastAPI:
    store = blob_store if blob_store is not None else _store_from_env()
    operations = {
        "submitted_audit": submitted_audit_op(store),
        "submitted_ids": submitted_ids,
        "checklists": checklists,
        "media_link": media_link_op(store),
        "media_snapshot": media_snapshot,
        "my_drafts": my_drafts,
    }
    return create_internal_app("audits", operations, **kwargs)


app = create_audits_internal_app()
