"""Action evidence for the media gallery (009 T7; plan A2, A7; FR-009-13).

A stored evidence file is sent as `media.added` with what the gallery filters and shows (the
action, its status, place, checklist and the question it was raised on). Every change of the
action sends its files again, so the status filter stays current; an archived action's files,
and a removed file, are sent as `media.removed`. Notes are not files and never go to the
gallery. The media service keeps an index of these events and asks the internal function for
short links (`media_link`); it never reads this service's bucket or tables.
"""

from __future__ import annotations

from typing import Any

from getaudits_shared import outbox
from psycopg import AsyncCursor

PRODUCER = "actions"
# Changes that leave an action's files and facets as they were: no need to send them again.
QUIET = frozenset({"reminder", "due_soon", "snapshot"})
# 1 open, 2 in progress, 3 submitted, 4 rejected, 5 closed (plan A7 of 006).
STATUS = {1: "open", 2: "in_progress", 3: "submitted", 4: "rejected", 5: "closed"}

_FILES = (
    "SELECT id, action_id, kind, content_type, size, file_name, storage_key, added_by,"
    " added_by_name, added_at FROM actions.evidence"
    " WHERE action_id = ANY(%s) AND state = 'stored' AND kind <> 'note' {only}"
    " ORDER BY added_at, id"
)


def media_kind(kind: str, content_type: str) -> str:
    """Photo, video or document, as the gallery's tabs split them."""
    if content_type.startswith("video/"):
        return "video"
    if kind == "photo" or content_type.startswith("image/"):
        return "photo"
    return "document"


def added_data(action: dict[str, Any], file: dict[str, Any]) -> dict[str, Any]:
    """One `media.added` payload (plan A7)."""
    raised_on_failure = action["source"] == "audit" and action["question_id"] is not None
    return {
        "source": "action",
        "owner": "actions",
        "record_id": action["id"],
        "file_id": file["id"],
        "blob_key": file["storage_key"],
        "kind": media_kind(file["kind"], file["content_type"]),
        "content_type": file["content_type"],
        "file_name": file["file_name"],
        "size": file["size"],
        "captured_by": file["added_by"],
        "captured_by_name": file["added_by_name"],
        "captured_at": file["added_at"].isoformat(),
        "question_id": action["question_id"],
        "question_text": action["question_text"] or "",
        "answer": None,
        "comment": None,
        "failed": raised_on_failure,
        "has_comment": False,
        "record_title": f"{action['number']} {action['title']}",
        "report_no": action["report_no"],
        "percentage": None,
        "action_status": STATUS[action["status"]],
        "company_id": action["company_id"],
        "company_name": action["company_name"],
        "location_id": action["location_id"],
        "location_name": action["location_name"],
        "time_zone": action["time_zone"],
        "checklist_id": action["checklist_id"],
        "checklist_name": action["checklist_name"],
        "department_ids": list(action["department_ids"]),
        "tag_ids": [],
        "audit_id": action["audit_id"],
        "audit_date": action["audit_date"].isoformat() if action["audit_date"] else None,
    }


async def _files(cur: AsyncCursor, action_ids: list[str], file_ids: list[str] | None = None):
    only = "AND id = ANY(%s)" if file_ids is not None else ""
    params: tuple[Any, ...] = (action_ids, file_ids) if file_ids is not None else (action_ids,)
    await cur.execute(_FILES.format(only=only), params)
    return await cur.fetchall()


async def _removed(cur: AsyncCursor, action_id: str, file_id: str) -> None:
    await outbox.enqueue(
        cur,
        "actions",
        "media.removed",
        {"source": "action", "owner": "actions", "record_id": action_id, "file_id": file_id},
        producer=PRODUCER,
    )


async def send_action(
    cur: AsyncCursor, action: dict[str, Any], file_ids: list[str] | None = None
) -> int:
    """The action's stored files (or only `file_ids`) as `media.added`, or as `media.removed`
    when it is archived; returns how many events were sent."""
    files = await _files(cur, [action["id"]], file_ids)
    for file in files:
        if action["archived"]:
            await _removed(cur, action["id"], file["id"])
        else:
            await outbox.enqueue(
                cur, "actions", "media.added", added_data(action, file), producer=PRODUCER
            )
    return len(files)


async def send_removed(cur: AsyncCursor, action_id: str, file_id: str) -> None:
    """One removed file leaves the gallery."""
    await _removed(cur, action_id, file_id)
