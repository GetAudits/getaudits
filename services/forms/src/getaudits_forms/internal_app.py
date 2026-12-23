"""Forms internal function for analytics configuration health (009 T12; FR-009-17; plan A9).

Only the analytics function may invoke it; it is never part of the API. Operations run in the
caller's tenant as `forms_app`, so row-level security keeps them inside that tenant.

- `published_checklists`: the active checklists with a published version, each as
  `{id, name, departmentIds, failingChoices}` in id order, 5,000 a page (`after`, `next`);
  `failingChoices` says whether the published version has an answer marked as failed (so an
  action may be raised from it).
- `picture_link` (019 plan A4, for audits): `{key}` of a question picture under the caller
  tenant's prefix gives `{url}`, a read link valid for minutes; any other key is refused.

    uvicorn getaudits_forms.internal_app:app     GETAUDITS_DATABASE_URL from the environment
"""

from __future__ import annotations

import os
import re
from typing import Any

from fastapi import FastAPI
from getaudits_shared.blobs import BlobStore, LocalBlobStore, S3BlobStore
from getaudits_shared.internal import InternalRefusal, create_internal_app
from psycopg import AsyncCursor

from getaudits_forms.app import API_PREFIX
from getaudits_forms.routes.pictures import own_picture
from getaudits_forms.routes.pictures import picture_link as read_link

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


def blob_store_from_env() -> BlobStore | None:
    """The forms bucket in AWS; the local folder the API uses on this machine; or none."""
    bucket = os.environ.get("GETAUDITS_TEMPLATE_REQUESTS_BUCKET")
    if bucket:
        return S3BlobStore(bucket)
    folder = os.environ.get("GETAUDITS_LOCAL_BLOBS_DIR")
    secret = os.environ.get("GETAUDITS_LOCAL_BLOBS_SECRET")
    if folder and secret:
        return LocalBlobStore(folder, secret.encode(), prefix=API_PREFIX)
    return None


def picture_link_op(store: BlobStore | None):
    async def picture_link(cur: AsyncCursor, args: dict[str, Any]) -> dict[str, Any]:
        # The caller's tenant, as the invoke set it for this transaction.
        await cur.execute("SELECT current_setting('app.tenant_id') AS tenant_id")
        tenant_id = (await cur.fetchone())["tenant_id"]
        key = args.get("key")
        if not own_picture(tenant_id, key):
            raise InternalRefusal("invalid_request", "key is not a question picture.")
        if store is None:
            raise InternalRefusal("unavailable", "Pictures are not available.")
        url = read_link(store, key)
        if url is None:
            raise InternalRefusal("not_found", "Picture not found.")
        return {"url": url}

    return picture_link


def create_forms_internal_app(*, blob_store: BlobStore | None = None, **kwargs: Any) -> FastAPI:
    store = blob_store if blob_store is not None else blob_store_from_env()
    ops = {"published_checklists": published_checklists, "picture_link": picture_link_op(store)}
    return create_internal_app("forms", ops, **kwargs)


app = create_forms_internal_app()
