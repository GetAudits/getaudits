"""Audit files for the media gallery (009 T7; plan A2, A7; FR-009-13).

The gallery shows the files of submitted audits: a submission sends `media.added` for each
stored file, with what the gallery filters and shows (the question, its answer and comment,
whether it failed, the audit's place, checklist, report number and score). A file removed while
the audit is reopened, or every file of an archived audit, is sent as `media.removed`;
restoring a submitted audit adds its files again. The media service keeps an index of these
events and asks the internal function for short links (`media_link`); it never reads this
service's bucket or tables.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from getaudits_shared import outbox
from getaudits_shared.checklist import Content, failed_questions, walk
from psycopg import AsyncCursor

from getaudits_audits.answers import values_of
from getaudits_audits.routes.audits import SUBMITTED

PRODUCER = "audits"

_AUDIT = (
    "SELECT a.id, a.status, a.archived, a.report_no, a.company_id, a.company_name,"
    " a.location_id, a.location_name, a.time_zone, a.checklist_id, a.checklist_name,"
    " a.department_ids, a.tag_ids, a.percentage, a.audit_date, a.auditor_id, a.auditor_name,"
    " a.submitted_at, a.answers, v.content FROM audits.audits a"
    " JOIN audits.checklist_versions v ON v.tenant_id = a.tenant_id AND v.version_id = a.version_id"
    " WHERE a.id = ANY(%s)"
)
_FILES = (
    "SELECT id, audit_id, question_id, kind, content_type, size, file_name, storage_key,"
    " added_by, added_at FROM audits.attachments"
    " WHERE audit_id = ANY(%s) AND state = 'stored' ORDER BY added_at, id"
)


def media_kind(kind: str, content_type: str) -> str:
    """Photo, video or document, as the gallery's tabs split them."""
    if content_type.startswith("video/"):
        return "video"
    if kind == "photo" or content_type.startswith("image/"):
        return "photo"
    return "document"


def answer_text(question: Any, value: Any) -> str:
    """An answer as people read it: option labels for choices, else the value itself."""
    if value is None:
        return ""
    labels = {o.id: o.label for o in getattr(question, "options", [])}
    if isinstance(value, list):
        return ", ".join(labels.get(v, str(v)) for v in value)
    return labels.get(value, str(value)) if isinstance(value, str) else str(value)


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def added_data(audit: dict[str, Any], file: dict[str, Any]) -> dict[str, Any]:
    """One `media.added` payload (plan A7)."""
    content = Content.model_validate(audit["content"])
    questions = {placed.question.id: placed.question for placed in walk(content)}
    question = questions.get(file["question_id"])
    entry = (audit["answers"] or {}).get(file["question_id"]) or {}
    failed = file["question_id"] in failed_questions(content, values_of(audit["answers"] or {}))
    comment = (entry.get("note") or "").strip() if isinstance(entry, dict) else ""
    pct = audit["percentage"]
    return {
        "source": "audit",
        "owner": "audits",
        "record_id": audit["id"],
        "file_id": file["id"],
        "blob_key": file["storage_key"],
        "kind": media_kind(file["kind"], file["content_type"]),
        "content_type": file["content_type"],
        "file_name": file["file_name"],
        "size": file["size"],
        "captured_by": file["added_by"],
        "captured_at": file["added_at"].isoformat(),
        "question_id": file["question_id"],
        "question_text": question.text if question else "",
        "answer": answer_text(question, entry.get("value")) if isinstance(entry, dict) else "",
        "comment": comment or None,
        "failed": failed,
        "has_comment": bool(comment),
        "record_title": audit["checklist_name"],
        "report_no": audit["report_no"],
        "percentage": None if pct is None else float(pct),
        "action_status": None,
        "company_id": audit["company_id"],
        "company_name": audit["company_name"],
        "location_id": audit["location_id"],
        "location_name": audit["location_name"],
        "time_zone": audit["time_zone"],
        "checklist_id": audit["checklist_id"],
        "checklist_name": audit["checklist_name"],
        "department_ids": list(audit["department_ids"]),
        "tag_ids": list(audit["tag_ids"]),
        "audit_date": audit["audit_date"].isoformat(),
        "auditor_id": audit["auditor_id"],
        "auditor_name": audit["auditor_name"],
        "submitted_at": _iso(audit["submitted_at"]),
    }


async def send_added(cur: AsyncCursor, audit_ids: list[str]) -> int:
    """`media.added` for every stored file of these audits that are submitted and not archived;
    returns how many were sent."""
    if not audit_ids:
        return 0
    await cur.execute(_AUDIT, (audit_ids,))
    audits = {
        a["id"]: a for a in await cur.fetchall() if a["status"] == SUBMITTED and not a["archived"]
    }
    if not audits:
        return 0
    await cur.execute(_FILES, (list(audits),))
    files = await cur.fetchall()
    for file in files:
        await outbox.enqueue(
            cur,
            "audits",
            "media.added",
            added_data(audits[file["audit_id"]], file),
            producer=PRODUCER,
        )
    return len(files)


async def send_removed(cur: AsyncCursor, audit_id: str, file_ids: list[str] | None = None) -> None:
    """`media.removed` for the named files, or for every stored file of the audit."""
    if file_ids is None:
        await cur.execute(_FILES, ([audit_id],))
        file_ids = [f["id"] for f in await cur.fetchall()]
    for file_id in file_ids:
        await outbox.enqueue(
            cur,
            "audits",
            "media.removed",
            {"source": "audit", "owner": "audits", "record_id": audit_id, "file_id": file_id},
            producer=PRODUCER,
        )
