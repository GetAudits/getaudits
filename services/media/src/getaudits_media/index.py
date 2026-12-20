"""The gallery index, kept from audits' and actions' media events (009 T8; plan A7; FR-009-13).

`media.added` writes the file's row with its facets; `media.removed` marks it removed. Each
event applies only when it is newer than what the row already holds (`event_at`), because
queued events can arrive out of order: a late addition never brings back a removed file, and a
restored record's files come back with newer additions. Texts are cut to the column limits and
a time zone this machine does not know is dropped, so one odd value never blocks the queue.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Annotated, Any, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from getaudits_shared.events import Event
from psycopg import AsyncCursor
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Hex = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{32}$")]
SOURCES = {"audit": "audits", "action": "actions"}


class Added(BaseModel):
    """The `media.added` payload (plan A7); unknown keys are ignored."""

    model_config = ConfigDict(extra="ignore")

    source: Literal["audit", "action"]
    owner: Literal["audits", "actions"]
    record_id: Hex
    file_id: Hex
    blob_key: str | None = None
    kind: Literal["photo", "video", "document"]
    content_type: str
    file_name: str
    size: int = Field(ge=0)
    captured_by: Hex | None = None
    captured_by_name: str | None = None
    captured_at: datetime
    question_id: Hex | None = None
    question_text: str | None = None
    answer: str | None = None
    comment: str | None = None
    failed: bool = False
    has_comment: bool = False
    record_title: str | None = None
    report_no: str | None = None
    percentage: float | None = Field(default=None, ge=0, le=100)
    action_status: Literal["open", "in_progress", "submitted", "rejected", "closed"] | None = None
    company_id: Hex | None = None
    company_name: str | None = None
    location_id: Hex | None = None
    location_name: str | None = None
    time_zone: str | None = None
    checklist_id: Hex | None = None
    checklist_name: str | None = None
    department_ids: list[Hex] = Field(default_factory=list, max_length=500)
    tag_ids: list[Hex] = Field(default_factory=list, max_length=500)
    audit_id: Hex | None = None
    audit_date: date | None = None
    auditor_id: Hex | None = None
    auditor_name: str | None = None
    submitted_at: datetime | None = None


class Removed(BaseModel):
    model_config = ConfigDict(extra="ignore")

    source: Literal["audit", "action"]
    owner: Literal["audits", "actions"]
    record_id: Hex
    file_id: Hex


def _cut(value: str | None, most: int) -> str | None:
    if value is None:
        return None
    value = value.strip()
    return value[:most] if value else None


def _zone(name: str | None) -> str | None:
    if not name or len(name) > 64:
        return None
    try:
        ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        return None
    return name


def row_of(data: Added) -> dict[str, Any]:
    """Column values for one added file."""
    captured_by_name = data.captured_by_name
    if captured_by_name is None and data.captured_by and data.captured_by == data.auditor_id:
        # Audits name the auditor, who captures the audit's own files.
        captured_by_name = data.auditor_name
    comment = _cut(data.comment, 4000)
    return {
        "source": data.source,
        "record_id": data.record_id,
        "blob_key": _cut(data.blob_key, 512),
        "kind": data.kind,
        "content_type": _cut(data.content_type, 200) or "application/octet-stream",
        "file_name": _cut(data.file_name, 300) or "file",
        "size": data.size,
        "captured_by": data.captured_by,
        "captured_by_name": _cut(captured_by_name, 200),
        "captured_at": data.captured_at,
        "question_id": data.question_id,
        "question_text": _cut(data.question_text, 2000),
        "answer": _cut(data.answer, 2000),
        "comment": comment,
        "failed": data.failed,
        "has_comment": data.has_comment or bool(comment),
        "record_title": _cut(data.record_title, 400),
        "report_no": _cut(data.report_no, 64),
        "percentage": data.percentage,
        "action_status": data.action_status,
        "company_id": data.company_id,
        "company_name": _cut(data.company_name, 200),
        "location_id": data.location_id,
        "location_name": _cut(data.location_name, 200),
        "time_zone": _zone(data.time_zone),
        "checklist_id": data.checklist_id,
        "checklist_name": _cut(data.checklist_name, 200),
        "department_ids": sorted(set(data.department_ids)),
        "tag_ids": sorted(set(data.tag_ids)),
        "audit_id": data.record_id if data.source == "audit" else data.audit_id,
        "audit_date": data.audit_date,
        "auditor_id": data.auditor_id,
        "auditor_name": _cut(data.auditor_name, 200),
        "submitted_at": data.submitted_at,
    }


def _check_owner(source: str, owner: str) -> None:
    if SOURCES[source] != owner:
        raise ValueError(f"a {source} file belongs to {SOURCES[source]}, not {owner}")


async def apply_added(cur: AsyncCursor, event: Event) -> None:
    data = Added.model_validate(event.data)
    _check_owner(data.source, data.owner)
    row = row_of(data)
    columns = list(row)
    names = ", ".join(columns)
    marks = ", ".join(f"%({c})s" for c in columns)
    updates = ", ".join(f"{c} = EXCLUDED.{c}" for c in columns)
    await cur.execute(
        f"INSERT INTO media.items (tenant_id, id, {names}, event_at, removed_at)"  # noqa: S608
        f" VALUES (%(tenant_id)s, %(id)s, {marks}, %(event_at)s, NULL)"
        f" ON CONFLICT (tenant_id, id) DO UPDATE SET {updates},"
        " event_at = EXCLUDED.event_at, removed_at = NULL"
        " WHERE media.items.event_at <= EXCLUDED.event_at",
        {**row, "tenant_id": event.tenant_id, "id": data.file_id, "event_at": event.at},
    )


async def apply_removed(cur: AsyncCursor, event: Event) -> None:
    data = Removed.model_validate(event.data)
    _check_owner(data.source, data.owner)
    await cur.execute(
        "INSERT INTO media.items (tenant_id, id, source, record_id, event_at, removed_at)"
        " VALUES (%s, %s, %s, %s, %s, %s)"
        " ON CONFLICT (tenant_id, id) DO UPDATE SET event_at = EXCLUDED.event_at,"
        " removed_at = EXCLUDED.removed_at"
        " WHERE media.items.event_at <= EXCLUDED.event_at",
        (event.tenant_id, data.file_id, data.source, data.record_id, event.at, event.at),
    )
