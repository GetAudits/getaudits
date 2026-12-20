"""Audits internal function: one submitted audit for its report (006 T4; FR-006-42; plan A4).

Only the reports and analytics functions and the schedules public API function may invoke it
(006 spec Q2, 007 plan A4, 011 T9); it is never part of the API. `submitted_ids` (`after`,
`limit` up to 500) lists submitted, not archived audit ids in id order for the analytics
backfill. The operation runs in the caller's tenant as `audits_app`, so row-level security
keeps it inside that tenant.

- `submitted_audit` (`audit_id`): the audit as `GET /audits/{id}` shows it, the content of the
  checklist version it was answered against, and its stored attachments with short-lived
  download links (`getaudits_shared.blobs.LINK_SECONDS`). Refused with `not_found`,
  `not_submitted` or `archived`.
- `checklists` (`ids`, up to 200): the published checklists among them, from this service's copy
  of the checklist events: id, name, department and tag ids, and whether audits can start on it
  (active and in use). Ids not found are left out (011 T9: public schedules check what a key
  names).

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

from getaudits_audits.app import API_PREFIX
from getaudits_audits.routes.audits import (
    ATTACHMENT_COLUMNS,
    AUDIT_COLUMNS,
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


def create_audits_internal_app(*, blob_store: BlobStore | None = None, **kwargs: Any) -> FastAPI:
    store = blob_store if blob_store is not None else _store_from_env()
    operations = {
        "submitted_audit": submitted_audit_op(store),
        "submitted_ids": submitted_ids,
        "checklists": checklists,
    }
    return create_internal_app("audits", operations, **kwargs)


app = create_audits_internal_app()
