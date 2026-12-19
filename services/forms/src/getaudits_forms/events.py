"""Checklist state events for the audits service (005 T2; FR-005-30; 005 plan A6).

After every change to what audits needs (publish, unpublish, edit, archive, restore, department
changes) the route calls `checklist_changed` in the same transaction. The event carries the
checklist's whole current state, so the consumer only ever keeps the latest one, and the content
of its published version, gzip-compressed and base64-encoded because an SNS message stops at
256 KB. A checklist that has never been published sends nothing: audits cannot use it.
"""

from __future__ import annotations

import base64
import gzip
import json

from getaudits_shared import outbox
from getaudits_shared.errors import ApiError
from psycopg import AsyncCursor

from getaudits_forms.repo import checklists as repo

ARCHIVED = 2
PRODUCER = "forms"
MAX_EVENT_BYTES = 240_000  # below the SNS limit of 256 KB, with room for the envelope


def pack(content: dict) -> str:
    raw = json.dumps(content, separators=(",", ":"), sort_keys=True).encode()
    return base64.b64encode(gzip.compress(raw, mtime=0)).decode()


async def state_of(cur: AsyncCursor, checklist_id: str) -> dict | None:
    """The event data for a checklist, or None when it has never been published."""
    row = await repo.get_checklist(cur, checklist_id)
    if row is None or row["published_version_id"] is None:
        return None
    version = await repo.get_version(cur, row["published_version_id"])
    return {
        "checklist_id": row["id"],
        "name": row["name"],
        "department_ids": list(row["department_ids"]),
        "tag_ids": list(row["tag_ids"]),
        "status": "archived" if row["status"] == ARCHIVED else "active",
        "in_use": bool(row["in_use"]),
        "version": {
            "id": version["id"],
            "number": version["number"],
            "max_score": float(version["max_score"]),
            "published_at": version["published_at"].isoformat(),
            "content_gz": pack(version["content"]),
        },
    }


async def checklist_changed(cur: AsyncCursor, checklist_id: str) -> str | None:
    """Enqueue the checklist's current state; returns the event id (None when unpublished)."""
    data = await state_of(cur, checklist_id)
    if data is None:
        return None
    if len(json.dumps(data)) > MAX_EVENT_BYTES:
        raise ApiError(422, "checklist_too_large", "This checklist is too large to use in audits")
    return await outbox.enqueue(cur, "forms", "checklist.changed", data, producer=PRODUCER)
