"""Analytics dashboard: the question table and one question's detail (007 T11; FR-007-09, 10;
AC-007-02).

Counts come from the answer copies of submitted audits in the caller's scope and the page's
filters. An answer marked not applicable is never counted as answered, so it never lowers or
raises a failure rate. A question is the pair (checklist, question id); its text, section and
checklist name are taken from its newest audit, so a renamed question shows its current wording.
"""

from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Path, Query, Request
from getaudits_shared.errors import ApiError
from getaudits_shared.pagination import Page, PageParams
from psycopg import sql

from getaudits_analytics.access import VIEW, Context
from getaudits_analytics.filters import FilterQuery
from getaudits_analytics.routes.common import Camel, order_by, rate, rounded, scored_where

router = APIRouter(tags=["dashboard"])

COMMENTS_PAGE = 20

# Sort keys (camelCase, as the screen names them) and their result columns.
SORTS = {
    "questionText": "question_text",
    "sectionTitle": "section_title",
    "checklistName": "checklist_name",
    "answered": "answered",
    "failed": "failed",
    "failureRate": "failure_rate",
    "averageScore": "average_score",
    "comments": "comments",
}

QuestionId = Annotated[str, Path(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")]
ChecklistId = Annotated[str, Path(pattern=r"^[0-9a-f]{32}$")]


class QuestionRow(Camel):
    checklist_id: str
    checklist_name: str | None
    question_id: str
    question_text: str | None
    section_title: str | None
    answered: int
    failed: int
    failure_rate: float
    average_score: float | None
    comments: int


class Choice(Camel):
    label: str
    count: int
    share: float


class QuestionComment(Camel):
    audit_id: str
    report_no: str
    location_name: str | None
    audit_date: date
    comment: str


class QuestionDetail(Camel):
    checklist_id: str
    checklist_name: str | None
    question_id: str
    question_text: str | None
    section_title: str | None
    answered: int
    failed: int
    not_applicable: int
    failure_rate: float
    average_score: float | None
    distribution: list[Choice]
    comments: Page[QuestionComment]


# One row per question in scope: counts over answered (not "not applicable") answers.
_QUESTIONS = """
SELECT f.checklist_id, f.question_id,
  (array_agg(a.checklist_name ORDER BY a.audit_date DESC, a.audit_id))[1] AS checklist_name,
  (array_agg(f.question_text ORDER BY a.audit_date DESC, a.audit_id))[1] AS question_text,
  (array_agg(f.section_title ORDER BY a.audit_date DESC, a.audit_id))[1] AS section_title,
  count(*) FILTER (WHERE NOT f.not_applicable) AS answered,
  count(*) FILTER (WHERE f.failed AND NOT f.not_applicable) AS failed,
  count(*) FILTER (WHERE f.not_applicable) AS not_applicable,
  CASE WHEN count(*) FILTER (WHERE NOT f.not_applicable) = 0 THEN 0
    ELSE round(100.0 * count(*) FILTER (WHERE f.failed AND NOT f.not_applicable)
      / count(*) FILTER (WHERE NOT f.not_applicable), 2) END AS failure_rate,
  avg(100.0 * f.score / f.max_score) FILTER (WHERE f.max_score > 0 AND NOT f.not_applicable)
    AS average_score,
  count(*) FILTER (WHERE coalesce(btrim(f.comment), '') <> '') AS comments
FROM analytics.answer_facts f
JOIN analytics.audit_facts a ON a.tenant_id = f.tenant_id AND a.audit_id = f.audit_id
WHERE {where}
GROUP BY f.checklist_id, f.question_id
"""


@router.get(
    "/dashboard/questions",
    response_model=Page[QuestionRow],
    response_model_by_alias=True,
    summary="Questions for the filter with answered, failed and failure rate (FR-007-09)",
)
async def questions(
    ctx: Context,
    filters: FilterQuery,
    request: Request,
    sort: Annotated[str | None, Query(max_length=32)] = None,
    order: Annotated[str | None, Query(max_length=4)] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 25,
) -> Page[QuestionRow]:
    capsules = ctx.require(VIEW)
    ordering = order_by(sort, order, SORTS, "failureRate", "desc")
    params = PageParams(page=page, size=size)
    where = await scored_where(ctx, request, capsules, filters)
    query = sql.SQL(_QUESTIONS).format(where=where)
    await ctx.cur.execute(sql.SQL("SELECT count(*) AS n FROM ({}) q").format(query))
    total = (await ctx.cur.fetchone())["n"]
    await ctx.cur.execute(
        sql.SQL(
            "SELECT * FROM ({query}) q ORDER BY {ordering}, checklist_id, question_id"
            " LIMIT {limit} OFFSET {offset}"
        ).format(
            query=query,
            ordering=ordering,
            limit=sql.Literal(params.size),
            offset=sql.Literal(params.offset),
        )
    )
    items = [
        QuestionRow(
            checklist_id=r["checklist_id"],
            checklist_name=r["checklist_name"],
            question_id=r["question_id"],
            question_text=r["question_text"],
            section_title=r["section_title"],
            answered=r["answered"],
            failed=r["failed"],
            failure_rate=float(r["failure_rate"]),
            average_score=rounded(r["average_score"]),
            comments=r["comments"],
        )
        for r in await ctx.cur.fetchall()
    ]
    return Page[QuestionRow].build(items, total, params)


@router.get(
    "/dashboard/questions/{checklist_id}/{question_id}",
    response_model=QuestionDetail,
    response_model_by_alias=True,
    summary="One question: answer distribution and comments, newest first (FR-007-10)",
)
async def question(
    ctx: Context,
    filters: FilterQuery,
    request: Request,
    checklist_id: ChecklistId,
    question_id: QuestionId,
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = COMMENTS_PAGE,
) -> QuestionDetail:
    capsules = ctx.require(VIEW)
    base = await scored_where(ctx, request, capsules, filters)
    where = sql.SQL("{} AND f.checklist_id = {} AND f.question_id = {}").format(
        base, sql.Literal(checklist_id), sql.Literal(question_id)
    )
    await ctx.cur.execute(sql.SQL(_QUESTIONS).format(where=where))
    row = await ctx.cur.fetchone()
    if row is None:
        # Not in the caller's scope and filters, or never answered: the same answer either way.
        raise ApiError(404, "not_found", "No answers to this question for the filter.")

    # Each choice picked in an answered answer; share of the answered answers (a multiple
    # choice answer can pick several, so shares can add up to more than 100).
    await ctx.cur.execute(
        sql.SQL(
            "SELECT c.label, count(*) AS n FROM analytics.answer_facts f"
            " JOIN analytics.audit_facts a ON a.tenant_id = f.tenant_id"
            " AND a.audit_id = f.audit_id"
            " CROSS JOIN LATERAL unnest(f.option_labels) AS c(label)"
            " WHERE {} AND NOT f.not_applicable GROUP BY c.label ORDER BY n DESC, c.label"
        ).format(where)
    )
    distribution = [
        Choice(label=r["label"], count=r["n"], share=rate(r["n"], row["answered"]))
        for r in await ctx.cur.fetchall()
    ]

    params = PageParams(page=page, size=size)
    commented = sql.SQL("{} AND coalesce(btrim(f.comment), '') <> ''").format(where)
    await ctx.cur.execute(
        sql.SQL(
            "SELECT count(*) AS n FROM analytics.answer_facts f JOIN analytics.audit_facts a"
            " ON a.tenant_id = f.tenant_id AND a.audit_id = f.audit_id WHERE {}"
        ).format(commented)
    )
    total = (await ctx.cur.fetchone())["n"]
    await ctx.cur.execute(
        sql.SQL(
            "SELECT a.audit_id, a.report_no, a.location_name, a.audit_date, f.comment"
            " FROM analytics.answer_facts f JOIN analytics.audit_facts a"
            " ON a.tenant_id = f.tenant_id AND a.audit_id = f.audit_id WHERE {where}"
            " ORDER BY a.audit_date DESC, a.submitted_at DESC, a.audit_id"
            " LIMIT {limit} OFFSET {offset}"
        ).format(where=commented, limit=sql.Literal(params.size), offset=sql.Literal(params.offset))
    )
    comments = [QuestionComment(**r) for r in await ctx.cur.fetchall()]

    return QuestionDetail(
        checklist_id=row["checklist_id"],
        checklist_name=row["checklist_name"],
        question_id=row["question_id"],
        question_text=row["question_text"],
        section_title=row["section_title"],
        answered=row["answered"],
        failed=row["failed"],
        not_applicable=row["not_applicable"],
        failure_rate=float(row["failure_rate"]),
        average_score=rounded(row["average_score"]),
        distribution=distribution,
        comments=Page[QuestionComment].build(comments, total, params),
    )
