"""The report of one submitted audit (006 T19; FR-006-25; plan A15; BR-006-05, 06).

One function builds a `ReportModel` from the audits internal read (answers, checklist version,
files), the platform's place (address), the copies this service keeps (history of results at
the location, actions) and the report settings. The screen gets it as JSON; the PDF (T20) draws
the same model, so the two always show the same parts in the same order.

Texts are plain values: the screen and the PDF escape them when they draw (BR-006-06), and no
text here claims compliance or certification.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from getaudits_shared.checklist import (
    Content,
    Question,
    marks,
    percentage,
    section_scores,
    visible_questions,
    walk,
)
from getaudits_shared.field_types import CHOICE_TYPES
from psycopg import AsyncCursor
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from pydantic.alias_generators import to_camel

Part = Literal[
    "header",
    "history",
    "summary",
    "sections",
    "failed",
    "answers",
    "actions",
    "setup",
    "confidentiality",
]
# FR-006-25's parts in their default order; report settings may drop or reorder them (FR-006-27).
DEFAULT_PARTS: tuple[Part, ...] = (
    "header",
    "history",
    "summary",
    "sections",
    "failed",
    "answers",
    "actions",
    "setup",
    "confidentiality",
)
HISTORY_SIZE = 4
DEFAULT_TITLE = "Audit report"
RATING_LABELS = {
    "good": "Good",
    "needs_improvement": "Needs improvement",
    "poor": "Poor",
    "not_scored": "Not scored",
}
NOT_ANSWERED = "Not answered"


class _Camel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


# Settings as stored (T21 writes and checks them); read leniently so an older row still works.
class _Text(_Camel):
    enabled: bool = False
    text: str = ""


class Logo(_Camel):
    logo_id: str
    placement: Literal["left", "centre", "right"] = "left"


class _Logos(_Camel):
    primary: Logo | None = None
    secondary: Logo | None = None


class ReportSettings(_Camel):
    title: str = DEFAULT_TITLE
    parts: list[Part] = Field(default_factory=lambda: list(DEFAULT_PARTS))
    description: _Text = Field(default_factory=_Text)
    confidentiality: _Text = Field(default_factory=_Text)
    logos: _Logos = Field(default_factory=_Logos)


class Address(_Camel):
    street: str | None = None
    city: str | None = None
    state: str | None = None
    postcode: str | None = None
    country: str | None = None


class Header(_Camel):
    checklist_name: str
    version_number: int
    company_name: str
    location_name: str
    location_code: str
    address: Address | None
    time_zone: str
    audit_date: date
    submitted_at: datetime
    # The submission time in the location's time zone, with its offset (constitution).
    submitted_local: datetime
    auditor_name: str
    submitted_by_name: str | None
    # 009 T21 (FR-009-26, 28): the person seen and the group audit, when the audit has them.
    person_seen_name: str | None = None
    group_name: str | None = None


class ScoreOut(_Camel):
    score: float
    max_score: float
    percentage: float | None
    rating: str
    rating_label: str
    failed_count: int


class HistoryPoint(_Camel):
    audit_id: str
    report_no: str
    audit_date: date
    percentage: float | None
    rating: str | None
    current: bool


class SectionOut(_Camel):
    section_id: str
    title: str
    score: float
    max_score: float
    percentage: float | None


class FileOut(_Camel):
    id: str
    kind: Literal["photo", "file"]
    file_name: str
    content_type: str
    # A short-lived link (5 minutes) from the audits service; None when files are not stored.
    url: str | None


class AnswerItem(_Camel):
    question_id: str
    text: str
    type: str
    answer: str
    answered: bool
    note: str | None
    failed: bool
    files: list[FileOut]


class AnswerGroup(_Camel):
    page_title: str
    section_id: str
    section_title: str
    items: list[AnswerItem]


class ActionOut(_Camel):
    action_id: str
    number: str
    title: str
    status: str
    priority: str | None
    due_at: datetime | None
    question_id: str | None
    assignees: list[str]


class SetupOut(_Camel):
    name: str
    value: str


class LogosOut(_Camel):
    primary: Logo | None
    secondary: Logo | None


class ReportModel(_Camel):
    audit_id: str
    report_no: str
    settings_version: int
    title: str
    description: str | None
    confidentiality: str | None
    logos: LogosOut
    parts: list[Part]
    header: Header
    score: ScoreOut
    # 023 (FR-023-05): one letter per question shown, "." between sections. It has a default so
    # the API gains an optional field, which older clients may ignore.
    marks: str = ""
    history: list[HistoryPoint]
    summary: str
    sections: list[SectionOut]
    failed: list[AnswerItem]
    answers: list[AnswerGroup]
    actions: list[ActionOut]
    setup: list[SetupOut]


async def effective_settings(cur: AsyncCursor, checklist_id: str) -> tuple[int, ReportSettings]:
    """The checklist's own settings if it has them, else the tenant's, else the defaults.

    Returns (version, settings); the defaults are version 1 so every report has a version."""
    await cur.execute(
        "SELECT version, payload FROM reports.settings"
        " WHERE (checklist_id = %s OR checklist_id IS NULL) AND NOT archived"
        " ORDER BY checklist_id IS NULL LIMIT 1",
        (checklist_id,),
    )
    row = await cur.fetchone()
    if row is None:
        return 1, ReportSettings()
    try:
        return row["version"], ReportSettings.model_validate(row["payload"])
    except ValidationError:
        return row["version"], ReportSettings()


def _zone(name: str) -> ZoneInfo:
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo("UTC")


def _number(value: float) -> str:
    return f"{value:g}"


def display(question: Question, value: Any) -> tuple[str, bool]:
    """The answer as text, and whether there is one."""
    if value is None or value == "" or value == []:
        return NOT_ANSWERED, False
    if question.type in CHOICE_TYPES:
        chosen = value if isinstance(value, list) else [value]
        labels = [o.label or "Option" for o in question.options if o.id in chosen]  # type: ignore[union-attr]
        return (", ".join(labels), True) if labels else (NOT_ANSWERED, False)
    if question.type == "rating" and isinstance(value, int | float):
        return f"{_number(value)} of {question.scale}", True  # type: ignore[union-attr]
    if question.type in ("number", "slider") and isinstance(value, int | float):
        unit = getattr(question, "unit", "")
        if getattr(question, "format", "") == "percentage":
            return f"{_number(value)}%", True
        return (f"{_number(value)} {unit}".strip(), True)
    return str(value), True


def _setup_value(value: Any) -> str:
    if value is None or value == "" or value == []:
        return NOT_ANSWERED
    if isinstance(value, list):
        return ", ".join(str(v) for v in value)
    if isinstance(value, float):
        return _number(value)
    return str(value)


def summary_sentence(header: Header, score: ScoreOut) -> str:
    when = f"{header.audit_date.day} {header.audit_date:%B %Y}"
    failed = f"{score.failed_count} failed answer{'' if score.failed_count == 1 else 's'}"
    where = f"{header.checklist_name} at {header.location_name} on {when}"
    if score.percentage is None:
        return f"{where} was not scored, with {failed}."
    return f"{where} scored {score.percentage:g}% ({score.rating_label}), with {failed}."


async def _history(cur: AsyncCursor, copy: dict[str, Any]) -> list[HistoryPoint]:
    """The last results of this checklist at this location up to this one, oldest first."""
    await cur.execute(
        "SELECT audit_id, report_no, audit_date, percentage, rating FROM reports.audit_results"
        " WHERE checklist_id = %s AND location_id = %s AND NOT withdrawn AND submitted_at <= %s"
        " ORDER BY submitted_at DESC, audit_id DESC LIMIT %s",
        (copy["checklist_id"], copy["location_id"], copy["submitted_at"], HISTORY_SIZE),
    )
    rows = list(reversed(await cur.fetchall()))
    return [
        HistoryPoint(
            audit_id=r["audit_id"],
            report_no=r["report_no"],
            audit_date=r["audit_date"],
            percentage=float(r["percentage"]) if r["percentage"] is not None else None,
            rating=r["rating"],
            current=r["audit_id"] == copy["audit_id"],
        )
        for r in rows
    ]


async def _actions(cur: AsyncCursor, audit_id: str) -> list[ActionOut]:
    await cur.execute(
        "SELECT action_id, number, status, priority, due_at, data FROM reports.action_facts"
        " WHERE audit_id = %s AND NOT archived ORDER BY number",
        (audit_id,),
    )
    return [
        ActionOut(
            action_id=r["action_id"],
            number=r["number"],
            title=r["data"].get("title") or r["number"],
            status=r["status"],
            priority=r["priority"],
            due_at=r["due_at"],
            question_id=r["data"].get("question_id"),
            assignees=[a.get("name") or "" for a in r["data"].get("assignees") or []],
        )
        for r in await cur.fetchall()
    ]


def _answers(
    content: Content, answers: dict[str, Any], files: list[dict[str, Any]]
) -> tuple[list[AnswerGroup], list[AnswerItem]]:
    values = {qid: (a or {}).get("value") for qid, a in answers.items()}
    shown = {q.id for q in visible_questions(content, values)}
    by_question: dict[str, list[FileOut]] = {}
    for f in files:
        by_question.setdefault(f["questionId"], []).append(
            FileOut(
                id=f["id"],
                kind=f["kind"],
                file_name=f["fileName"],
                content_type=f["contentType"],
                url=f.get("url"),
            )
        )
    groups: list[AnswerGroup] = []
    failed: list[AnswerItem] = []
    for placed in walk(content):
        q = placed.question
        if q.id not in shown:
            continue
        entry = answers.get(q.id) or {}
        text, answered = display(q, entry.get("value"))
        chosen = entry.get("value")
        is_failed = (
            q.type in CHOICE_TYPES
            and isinstance(chosen, list)
            and any(o.failed and o.id in chosen for o in q.options)  # type: ignore[union-attr]
        )
        item = AnswerItem(
            question_id=q.id,
            text=q.text or "Question",
            type=q.type,
            answer=text,
            answered=answered,
            note=entry.get("note") or None,
            failed=is_failed,
            files=by_question.get(q.id, []),
        )
        if is_failed:
            failed.append(item)
        if not groups or groups[-1].section_id != placed.section.id:
            groups.append(
                AnswerGroup(
                    page_title=placed.page.title,
                    section_id=placed.section.id,
                    section_title=placed.section.title,
                    items=[],
                )
            )
        groups[-1].items.append(item)
    return groups, failed


async def build_report(
    cur: AsyncCursor,
    copy: dict[str, Any],
    read: dict[str, Any],
    place: dict[str, Any] | None,
    *,
    settings: tuple[int, ReportSettings] | None = None,
    history: list[HistoryPoint] | None = None,
    actions: list[ActionOut] | None = None,
) -> ReportModel:
    """The report for one current copy (`reports.audit_results` row), the audits read of the
    same audit and the platform's place of its location (None when the location is gone).

    The preview (T21) passes its own settings, history and actions and no cursor."""
    audit = read["audit"]
    content = Content.model_validate(read["content"])
    version, settings_ = settings or await effective_settings(cur, copy["checklist_id"])
    location = audit["location"]
    zone = location.get("timeZone") or "UTC"
    submitted_at = datetime.fromisoformat(audit["submittedAt"]).astimezone(UTC)
    address = place.get("address") if place else None
    header = Header(
        checklist_name=audit["checklistName"],
        version_number=audit["versionNumber"],
        company_name=audit["companyName"],
        location_name=location["name"],
        location_code=location.get("code") or "",
        address=Address.model_validate(address) if address else None,
        time_zone=zone,
        audit_date=date.fromisoformat(audit["auditDate"]),
        submitted_at=submitted_at,
        submitted_local=submitted_at.astimezone(_zone(zone)),
        auditor_name=audit["auditorName"],
        submitted_by_name=audit.get("submittedByName"),
        person_seen_name=audit.get("personSeenName"),
        group_name=audit.get("groupName"),
    )
    rating = audit["rating"]
    score = ScoreOut(
        score=audit["score"],
        max_score=audit["maxScore"],
        percentage=audit["percentage"],
        rating=rating,
        rating_label=RATING_LABELS.get(rating, rating),
        failed_count=audit["failedCount"],
    )
    groups, failed = _answers(content, audit.get("answers") or {}, read.get("attachments") or [])
    values = {qid: (a or {}).get("value") for qid, a in (audit.get("answers") or {}).items()}
    parts = list(dict.fromkeys(settings_.parts))
    return ReportModel(
        audit_id=audit["id"],
        report_no=audit["reportNo"],
        settings_version=version,
        title=settings_.title or DEFAULT_TITLE,
        description=settings_.description.text if settings_.description.enabled else None,
        confidentiality=(
            settings_.confidentiality.text if settings_.confidentiality.enabled else None
        ),
        logos=LogosOut(primary=settings_.logos.primary, secondary=settings_.logos.secondary),
        parts=parts,
        header=header,
        score=score,
        marks=marks(content, values),
        history=history if history is not None else await _history(cur, copy),
        summary=summary_sentence(header, score),
        sections=[
            SectionOut(
                section_id=s.section_id,
                title=s.title,
                score=s.score,
                max_score=s.max_score,
                percentage=percentage(s.score, s.max_score),
            )
            for s in section_scores(content, values)
        ],
        failed=failed,
        answers=groups,
        actions=actions if actions is not None else await _actions(cur, audit["id"]),
        setup=[
            SetupOut(name=s["fieldName"], value=_setup_value(s.get("value")))
            for s in audit.get("setup") or []
        ],
    )
