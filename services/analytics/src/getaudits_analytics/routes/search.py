"""Smart search over audits and dynamic search over answers (007 T13; FR-007-21, 22).

Smart search takes up to 20 conditions (field, condition, value) that combine with AND, on top
of the page's filters and the caller's scope. Audits in progress are included with their status
(the search is a finder, not a figure). Each field allows only the conditions that make sense
for it, and every value is checked and passed to SQL as a literal; text comparisons ignore case
and `contains` matches wildcards as plain text.

Dynamic search reads one checklist's answers: optionally some sections, a question, a value
(an option label or the whole answer, ignoring case) or text found in the answer or its comment.
"""

from __future__ import annotations

from datetime import date
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Query, Request
from getaudits_shared.errors import ApiError
from getaudits_shared.pagination import Page, PageParams
from psycopg import sql
from pydantic import BaseModel, Field

from getaudits_analytics.access import VIEW, Context
from getaudits_analytics.filters import FilterQuery
from getaudits_analytics.routes.common import Camel, any_status_where, rounded, scored_where

router = APIRouter(tags=["search"])

MAX_CONDITIONS = 20
MAX_TEXT = 200
STATUS_VALUES = ("submitted", "in_progress")

# Field: (column, kind). Kinds decide the conditions and how values are read.
FIELDS: dict[str, tuple[str, str]] = {
    "score": ("percentage", "number"),
    "failedAnswers": ("failed_count", "number"),
    "auditDate": ("audit_date", "date"),
    "rating": ("rating", "text"),
    "checklist": ("checklist_name", "text"),
    "location": ("location_name", "text"),
    "auditor": ("auditor_name", "text"),
    "reportNo": ("report_no", "text"),
    "status": ("status", "status"),
}
CONDITIONS = {
    "number": ("eq", "ne", "gt", "lt", "between", "empty"),
    "date": ("eq", "ne", "gt", "lt", "between", "empty"),
    "text": ("eq", "ne", "contains", "empty"),
    "status": ("eq", "ne"),
}
_COMPARE = {"eq": "=", "ne": "<>", "gt": ">", "lt": "<"}

Scalar = str | int | float | None


class Condition(BaseModel):
    field: str = Field(max_length=32)
    op: Literal["eq", "ne", "gt", "lt", "between", "contains", "empty"]
    value: Scalar = None
    value2: Scalar = None


class SearchBody(BaseModel):
    conditions: list[Condition] = Field(default_factory=list)


class AuditHit(Camel):
    audit_id: str
    report_no: str
    checklist_name: str | None
    location_name: str | None
    audit_date: date
    auditor_name: str | None
    score: float | None
    status: str


class QuestionPick(Camel):
    id: str
    text: str | None


class SectionPick(Camel):
    id: str | None
    title: str | None
    questions: list[QuestionPick]


class QuestionPicks(Camel):
    sections: list[SectionPick]


class AnswerHit(Camel):
    audit_id: str
    question_id: str | None = None
    report_no: str
    location_name: str | None
    audit_date: date
    section_title: str | None
    question_text: str | None
    answer: str | None
    comment: str | None


def _refuse(message: str) -> ApiError:
    return ApiError(422, "invalid_condition", message)


def _escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _value(kind: str, value: Scalar, field: str) -> Any:
    if value is None or (isinstance(value, str) and not value.strip()):
        raise _refuse(f"{field} needs a value.")
    if kind == "number":
        if isinstance(value, bool):
            raise _refuse(f"{field} takes a number.")
        try:
            return float(value)
        except (TypeError, ValueError):
            raise _refuse(f"{field} takes a number.") from None
    if kind == "date":
        try:
            return date.fromisoformat(str(value))
        except ValueError:
            raise _refuse(f"{field} takes a date as YYYY-MM-DD.") from None
    text = str(value).strip()
    if len(text) > MAX_TEXT:
        raise _refuse(f"{field} takes at most {MAX_TEXT} characters.")
    if kind == "status" and text not in STATUS_VALUES:
        raise _refuse(f"status is one of: {', '.join(STATUS_VALUES)}.")
    return text


def condition_sql(c: Condition) -> sql.Composable:
    """One condition over `audit_facts` as `a`, or 422 `invalid_condition`."""
    if c.field not in FIELDS:
        raise _refuse(f"field must be one of: {', '.join(FIELDS)}.")
    column, kind = FIELDS[c.field]
    if c.op not in CONDITIONS[kind]:
        raise _refuse(f"{c.field} allows: {', '.join(CONDITIONS[kind])}.")
    col = sql.SQL("a.{}").format(sql.Identifier(column))
    if c.op == "empty":
        if kind == "text":
            return sql.SQL("coalesce(btrim({}), '') = ''").format(col)
        return sql.SQL("{} IS NULL").format(col)
    first = _value(kind, c.value, c.field)
    if c.op == "between":
        second = _value(kind, c.value2, c.field)
        low, high = sorted((first, second))
        return sql.SQL("{} BETWEEN {} AND {}").format(col, sql.Literal(low), sql.Literal(high))
    if c.op == "contains":
        return sql.SQL("{} ILIKE {} ESCAPE '\\'").format(
            col, sql.Literal(f"%{_escape_like(first)}%")
        )
    operator = sql.SQL(_COMPARE[c.op])
    if kind == "text":
        return sql.SQL("lower({}) {} lower({})").format(col, operator, sql.Literal(first))
    return sql.SQL("{} {} {}").format(col, operator, sql.Literal(first))


@router.post(
    "/search/audits",
    response_model=Page[AuditHit],
    response_model_by_alias=True,
    summary="Audits matching every condition, newest first (FR-007-21)",
)
async def search_audits(
    ctx: Context,
    filters: FilterQuery,
    request: Request,
    body: SearchBody,
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 25,
) -> Page[AuditHit]:
    capsules = ctx.require(VIEW)
    if len(body.conditions) > MAX_CONDITIONS:
        raise _refuse(f"At most {MAX_CONDITIONS} conditions.")
    parts = [condition_sql(c) for c in body.conditions]
    where = sql.SQL(" AND ").join([await any_status_where(ctx, request, capsules, filters), *parts])
    params = PageParams(page=page, size=size)
    await ctx.cur.execute(
        sql.SQL("SELECT count(*) AS n FROM analytics.audit_facts a WHERE {}").format(where)
    )
    total = (await ctx.cur.fetchone())["n"]
    await ctx.cur.execute(
        sql.SQL(
            "SELECT a.audit_id, a.report_no, a.checklist_name, a.location_name, a.audit_date,"
            " a.auditor_name, a.percentage AS score, a.status FROM analytics.audit_facts a"
            " WHERE {} ORDER BY a.audit_date DESC, a.report_no DESC, a.audit_id"
            " LIMIT {} OFFSET {}"
        ).format(where, sql.Literal(params.size), sql.Literal(params.offset))
    )
    items = [AuditHit(**{**r, "score": rounded(r["score"])}) for r in await ctx.cur.fetchall()]
    return Page[AuditHit].build(items, total, params)


ChecklistQuery = Annotated[str, Query(alias="checklistId", pattern=r"^[0-9a-f]{32}$")]
_FROM = sql.SQL(
    "analytics.answer_facts f JOIN analytics.audit_facts a"
    " ON a.tenant_id = f.tenant_id AND a.audit_id = f.audit_id"
)


@router.get(
    "/search/answers/questions",
    response_model=QuestionPicks,
    response_model_by_alias=True,
    summary="Sections and questions of a checklist that have answers, for the pickers (FR-007-22)",
)
async def answer_questions(
    ctx: Context, filters: FilterQuery, request: Request, checklist_id: ChecklistQuery
) -> QuestionPicks:
    capsules = ctx.require(VIEW)
    where = sql.SQL("{} AND f.checklist_id = {}").format(
        await scored_where(ctx, request, capsules, filters), sql.Literal(checklist_id)
    )
    await ctx.cur.execute(
        sql.SQL(
            "SELECT f.section_id, f.question_id,"
            " (array_agg(f.section_title ORDER BY a.audit_date DESC, a.audit_id))[1] AS title,"
            " (array_agg(f.question_text ORDER BY a.audit_date DESC, a.audit_id))[1] AS text"
            " FROM {} WHERE {} GROUP BY f.section_id, f.question_id"
            " ORDER BY f.section_id NULLS LAST, f.question_id LIMIT 5000"
        ).format(_FROM, where)
    )
    sections: dict[str | None, SectionPick] = {}
    for r in await ctx.cur.fetchall():
        section = sections.setdefault(
            r["section_id"], SectionPick(id=r["section_id"], title=r["title"], questions=[])
        )
        section.questions.append(QuestionPick(id=r["question_id"], text=r["text"]))
    return QuestionPicks(sections=list(sections.values()))


@router.get(
    "/search/answers",
    response_model=Page[AnswerHit],
    response_model_by_alias=True,
    summary="Answers of a checklist matching a question, value or text (FR-007-22)",
)
async def search_answers(
    ctx: Context,
    filters: FilterQuery,
    request: Request,
    checklist_id: ChecklistQuery,
    section: Annotated[list[str] | None, Query(max_length=50)] = None,
    question_id: Annotated[str | None, Query(alias="questionId", max_length=64)] = None,
    value: Annotated[str | None, Query(max_length=MAX_TEXT)] = None,
    text: Annotated[str | None, Query(max_length=MAX_TEXT)] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 25,
) -> Page[AnswerHit]:
    capsules = ctx.require(VIEW)
    parts = [
        await scored_where(ctx, request, capsules, filters),
        sql.SQL("f.checklist_id = {}").format(sql.Literal(checklist_id)),
    ]
    sections = [s for s in section or [] if s]
    if len(sections) > 50 or any(len(s) > 64 for s in sections):
        raise ApiError(422, "invalid_filter", "section takes up to 50 ids.")
    if sections:
        parts.append(sql.SQL("f.section_id = ANY({}::text[])").format(sql.Literal(sections)))
    if question_id:
        parts.append(sql.SQL("f.question_id = {}").format(sql.Literal(question_id)))
    if value and value.strip():
        wanted = value.strip().lower()
        parts.append(
            sql.SQL(
                "({v} = ANY(SELECT lower(x) FROM unnest(f.option_labels) AS x)"
                " OR lower(f.value_text) = {v} OR f.value_number::text = {v})"
            ).format(v=sql.Literal(wanted))
        )
    if text and text.strip():
        pattern = sql.Literal(f"%{_escape_like(text.strip())}%")
        parts.append(
            sql.SQL(
                "(f.value_text ILIKE {p} ESCAPE '\\' OR f.comment ILIKE {p} ESCAPE '\\')"
            ).format(p=pattern)
        )
    where = sql.SQL(" AND ").join(parts)
    params = PageParams(page=page, size=size)
    await ctx.cur.execute(sql.SQL("SELECT count(*) AS n FROM {} WHERE {}").format(_FROM, where))
    total = (await ctx.cur.fetchone())["n"]
    await ctx.cur.execute(
        sql.SQL(
            "SELECT a.audit_id, f.question_id, a.report_no, a.location_name, a.audit_date,"
            " f.section_title,"
            " f.question_text, coalesce(nullif(array_to_string(f.option_labels, '; '), ''),"
            " f.value_text, f.value_number::text) AS answer, f.comment FROM {} WHERE {}"
            " ORDER BY a.audit_date DESC, a.report_no DESC, f.question_id LIMIT {} OFFSET {}"
        ).format(_FROM, where, sql.Literal(params.size), sql.Literal(params.offset))
    )
    items = [AnswerHit(**r) for r in await ctx.cur.fetchall()]
    return Page[AnswerHit].build(items, total, params)
