"""Summary: submitted audits grouped by company, location or checklist, with a total row and a
CSV export (007 T11; FR-007-11).

Scores are averages of audit percentages (BR-007-03); the total row is computed over the audits
themselves, never as an average of the rows. Rating bands: 90 and above, 70 to 89, below 70
(the same bands as the home page). The export needs the export permission.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query, Request
from fastapi.responses import StreamingResponse
from getaudits_shared.csvexport import MAX_ROWS, TooManyRows, csv_text
from getaudits_shared.errors import ApiError
from psycopg import sql
from pydantic import Field

from getaudits_analytics.access import EXPORT, VIEW, AnalyticsContext, Context
from getaudits_analytics.filters import FilterQuery, Filters
from getaudits_analytics.routes.common import (
    Camel,
    any_status_where,
    one_of,
    rounded,
    scored_where,
)
from getaudits_analytics.scope import include_in_progress

router = APIRouter(tags=["summary"])

GROUPS = {
    "location": ("location_id", "location_name", "Location"),
    "company": ("company_id", "company_name", "Company"),
    "checklist": ("checklist_id", "checklist_name", "Checklist"),
}
MAX_GROUPS = MAX_ROWS

GroupBy = Annotated[str | None, Query(alias="groupBy", max_length=16)]


class SummaryFigures(Camel):
    completed: int
    average_score: float | None
    lowest_score: float | None
    highest_score: float | None
    failed_answers: int
    above_90: int = Field(alias="above90")
    from_70_to_89: int = Field(alias="from70To89")
    below_70: int = Field(alias="below70")
    # Audits in progress, shown only when the tenant's setting includes them (AC-007-12); never
    # part of the scores.
    in_progress: int | None = None


class SummaryRow(SummaryFigures):
    id: str
    name: str | None


class SummaryOut(Camel):
    group_by: str
    items: list[SummaryRow]
    total: SummaryFigures


_FIGURES = (
    "count(*) AS completed, avg(a.percentage) AS average_score,"
    " min(a.percentage) AS lowest_score, max(a.percentage) AS highest_score,"
    " coalesce(sum(a.failed_count), 0) AS failed_answers,"
    " count(*) FILTER (WHERE a.percentage >= 90) AS above_90,"
    " count(*) FILTER (WHERE a.percentage >= 70 AND a.percentage < 90) AS from_70_to_89,"
    " count(*) FILTER (WHERE a.percentage < 70) AS below_70"
)


def _figures(row: dict) -> dict:
    return {
        "completed": row["completed"],
        "average_score": rounded(row["average_score"]),
        "lowest_score": rounded(row["lowest_score"]),
        "highest_score": rounded(row["highest_score"]),
        "failed_answers": int(row["failed_answers"]),
        "above_90": row["above_90"],
        "from_70_to_89": row["from_70_to_89"],
        "below_70": row["below_70"],
    }


_EMPTY = {
    "completed": 0,
    "average_score": None,
    "lowest_score": None,
    "highest_score": None,
    "failed_answers": 0,
    "above_90": 0,
    "from_70_to_89": 0,
    "below_70": 0,
}


async def build_summary(
    ctx: AnalyticsContext, request: Request, capsules: list, filters: Filters, group_by: str
) -> SummaryOut:
    column, name, _ = GROUPS[group_by]
    where = await scored_where(ctx, request, capsules, filters)
    # The newest name of each group, so a renamed location shows its current name.
    await ctx.cur.execute(
        sql.SQL(
            "SELECT a.{col} AS id,"
            " (array_agg(a.{name} ORDER BY a.audit_date DESC, a.audit_id))[1] AS name, {figures}"
            " FROM analytics.audit_facts a WHERE {where} GROUP BY a.{col}"
            " ORDER BY 2 NULLS LAST, 1 LIMIT {limit}"
        ).format(
            col=sql.Identifier(column),
            name=sql.Identifier(name),
            figures=sql.SQL(_FIGURES),
            where=where,
            limit=sql.Literal(MAX_GROUPS + 1),
        )
    )
    rows = await ctx.cur.fetchall()
    if len(rows) > MAX_GROUPS:
        raise ApiError(422, "too_many_rows", str(TooManyRows(MAX_GROUPS)))
    await ctx.cur.execute(
        sql.SQL("SELECT {figures} FROM analytics.audit_facts a WHERE {where}").format(
            figures=sql.SQL(_FIGURES), where=where
        )
    )
    total = await ctx.cur.fetchone()
    items = {r["id"]: SummaryRow(id=r["id"], name=r["name"], **_figures(r)) for r in rows}
    totals = SummaryFigures(**_figures(total))
    if await include_in_progress(ctx.cur):
        progress = sql.SQL("{} AND a.status = 'in_progress'").format(
            await any_status_where(ctx, request, capsules, filters)
        )
        await ctx.cur.execute(
            sql.SQL(
                "SELECT a.{col} AS id,"
                " (array_agg(a.{name} ORDER BY a.audit_date DESC, a.audit_id))[1] AS name,"
                " count(*) AS n FROM analytics.audit_facts a WHERE {where} GROUP BY a.{col}"
                " LIMIT {limit}"
            ).format(
                col=sql.Identifier(column),
                name=sql.Identifier(name),
                where=progress,
                limit=sql.Literal(MAX_GROUPS + 1),
            )
        )
        for item in items.values():
            item.in_progress = 0
        for r in await ctx.cur.fetchall():
            if r["id"] not in items:
                items[r["id"]] = SummaryRow(id=r["id"], name=r["name"], **_EMPTY)
            items[r["id"]].in_progress = r["n"]
        if len(items) > MAX_GROUPS:
            raise ApiError(422, "too_many_rows", str(TooManyRows(MAX_GROUPS)))
        totals.in_progress = sum(i.in_progress or 0 for i in items.values())
    ordered = sorted(items.values(), key=lambda i: (i.name is None, i.name or "", i.id))
    return SummaryOut(group_by=group_by, items=ordered, total=totals)


@router.get(
    "/summary",
    response_model=SummaryOut,
    response_model_by_alias=True,
    summary="Audits grouped by company, location or checklist, with a total (FR-007-11)",
)
async def summary(
    ctx: Context, filters: FilterQuery, request: Request, group_by: GroupBy = None
) -> SummaryOut:
    capsules = ctx.require(VIEW)
    chosen = one_of(group_by, tuple(GROUPS), "groupBy")
    return await build_summary(ctx, request, capsules, filters, chosen)


@router.get(
    "/summary/csv",
    response_class=StreamingResponse,
    responses={200: {"content": {"text/csv": {}}, "description": "One line per group, then Total"}},
    summary="The summary table as CSV (FR-007-11; export permission)",
)
async def summary_csv(
    ctx: Context, filters: FilterQuery, request: Request, group_by: GroupBy = None
) -> StreamingResponse:
    ctx.require(VIEW)
    capsules = ctx.require(EXPORT)
    chosen = one_of(group_by, tuple(GROUPS), "groupBy")
    out = await build_summary(ctx, request, capsules, filters, chosen)
    columns = [
        ("name", GROUPS[chosen][2]),
        ("completed", "Audits completed"),
        ("average_score", "Average score"),
        ("lowest_score", "Lowest score"),
        ("highest_score", "Highest score"),
        ("failed_answers", "Failed answers"),
        ("above_90", "90 and above"),
        ("from_70_to_89", "70 to 89"),
        ("below_70", "Below 70"),
    ]
    if out.total.in_progress is not None:
        columns.insert(2, ("in_progress", "In progress"))
    rows = [row.model_dump() for row in out.items]
    rows.append({"name": "Total", **out.total.model_dump()})
    lines = csv_text(columns, rows, limit=MAX_GROUPS + 1)
    return StreamingResponse(
        (line.encode("utf-8") for line in lines),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="analytics-summary-{chosen}.csv"'},
    )
