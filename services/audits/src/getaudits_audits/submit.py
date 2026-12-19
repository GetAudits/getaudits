"""What stops an audit from being submitted (005 T8; FR-005-17; AC-005-03, 04; plan A10).

Only visible questions count (FR-005-10). For each, in reading order: a required question with
no answer (`required`); a chosen option that asks for a comment with no note (`comment_required`)
or for a photo with no stored photo on the question (`photo_required`); and attachments on it
still waiting to finish uploading (`uploads_pending`).
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from getaudits_shared.checklist import Content, visible_questions
from getaudits_shared.field_types import CHOICE_TYPES

from getaudits_audits.answers import values_of


def _empty(value: Any) -> bool:
    return value is None or value == "" or value == []


def problems(
    content: Content,
    answers: dict[str, Any],
    photos: Mapping[str, int],
    pending: Mapping[str, int],
) -> list[dict[str, str]]:
    """Each problem as `{questionId, code}`; `photos` and `pending` count attachments per
    question (stored photos, and attachments not yet stored)."""
    values = values_of(answers)
    out: list[dict[str, str]] = []
    for q in visible_questions(content, values):
        value = values.get(q.id)
        if q.required and _empty(value):
            out.append({"questionId": q.id, "code": "required"})
        if q.type in CHOICE_TYPES and isinstance(value, list):
            picked = [o for o in q.options if o.id in value]  # type: ignore[union-attr]
            note = (answers.get(q.id) or {}).get("note")
            if any(o.require_comment for o in picked) and not note:
                out.append({"questionId": q.id, "code": "comment_required"})
            if any(o.require_photo for o in picked) and not photos.get(q.id):
                out.append({"questionId": q.id, "code": "photo_required"})
        if pending.get(q.id):
            out.append({"questionId": q.id, "code": "uploads_pending"})
    return out
