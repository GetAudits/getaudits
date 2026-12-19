"""Applying answer changes and scoring an audit (005 T7; FR-005-09 to 11, 16; BR-005-04, 05;
plan A9).

Answers are stored per question id as `{value, note, answeredAt, answeredBy}`. Every change is
checked against the audit's own checklist version with the shared rules (BR-005-05), so the
browser and the server agree; scoring uses the shared `score` (003 BR-003-04): hidden and N/A
questions count for neither score nor maximum, and answers to hidden questions are kept.
"""

from __future__ import annotations

import math
from datetime import datetime
from typing import Any

from getaudits_shared.checklist import (
    AnswerError,
    Content,
    failed_questions,
    score,
    validate_answer,
    walk,
)
from getaudits_shared.errors import ApiError

from getaudits_audits.schemas import AnswerChange


def values_of(answers: dict[str, Any]) -> dict[str, Any]:
    """Question id to answer value, as the shared scoring takes them."""
    return {qid: entry.get("value") for qid, entry in answers.items() if isinstance(entry, dict)}


def percentage(total: float, maximum: float) -> float | None:
    """One decimal, half up (BR-003-04), computed as `Math.round(total * 1000 / max) / 10` is in
    `@getaudits/checklist`, so the browser and the service agree on every value."""
    return math.floor(total * 1000 / maximum + 0.5) / 10 if maximum > 0 else None


def result(content: Content, answers: dict[str, Any]) -> dict[str, Any]:
    """Score, maximum, percentage and failed answers count for the stored answers."""
    values = values_of(answers)
    total, maximum = score(content, values)
    return {
        "score": total,
        "max_score": maximum,
        "percentage": percentage(total, maximum),
        "failed_count": len(failed_questions(content, values)),
    }


def apply_changes(
    content: Content,
    answers: dict[str, Any],
    changes: list[AnswerChange],
    *,
    user_id: str,
    at: datetime,
) -> dict[str, Any]:
    """New answers after the changes; refuses the first change that does not fit (422)."""
    questions = {p.question.id: p.question for p in walk(content)}
    out = {qid: dict(entry) for qid, entry in answers.items()}
    for change in changes:
        question = questions.get(change.question_id)
        if question is None:
            raise ApiError(
                422,
                "unknown_question",
                "This question is not part of the audit's checklist",
                {"questionId": change.question_id},
            )
        entry = out.get(change.question_id, {"value": None, "note": None})
        if change.clear:
            entry["value"] = None
        elif "value" in change.model_fields_set:
            try:
                validate_answer(question, change.value)
            except AnswerError as exc:
                raise ApiError(
                    422,
                    "invalid_answer",
                    f"The answer does not fit the question: {exc.message}",
                    {"questionId": change.question_id, "reason": exc.code},
                ) from exc
            entry["value"] = change.value
        if change.note is not None:
            entry["note"] = change.note or None
        entry["answeredAt"] = at.isoformat()
        entry["answeredBy"] = user_id
        out[change.question_id] = entry
    return out


def rating(value: float | None) -> str:
    """Band from the percentage (FR-005-25, spec Q6)."""
    if value is None:
        return "not_scored"
    if value >= 90:
        return "good"
    if value >= 70:
        return "needs_improvement"
    return "poor"
