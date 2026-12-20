"""Trends: how often each answer choice was picked, per week or per month (007 T11; FR-007-12).

A choice is grouped by its label, so "Yes" in two checklists is one line. The choice pattern
reads the answer a choice was picked in: Failed counts choices of failed answers, Passed of
answers neither failed nor not applicable, Not applicable of answers marked not applicable
(a not applicable answer with no choice counts as "Not applicable"). Weeks start on Monday;
every week or month of the period is listed, empty ones as 0.

`series` holds every choice, most picked first (at most `MAX_SERIES`; `truncated` says when
more exist), for the table view; `chart` keeps the 10 most picked and adds the rest as Other.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Annotated

from fastapi import APIRouter, Query, Request
from psycopg import sql

from getaudits_analytics.access import VIEW, Context
from getaudits_analytics.filters import FilterQuery
from getaudits_analytics.routes.common import Camel, one_of, scored_where

router = APIRouter(tags=["trends"])

CHART_LINES = 10
MAX_SERIES = 500
INTERVALS = ("month", "week")
PATTERNS = {
    "all": sql.SQL("TRUE"),
    "failed": sql.SQL("f.failed AND NOT f.not_applicable"),
    "passed": sql.SQL("NOT f.failed AND NOT f.not_applicable"),
    "na": sql.SQL("f.not_applicable"),
}
NA_LABEL = "Not applicable"


class Series(Camel):
    label: str
    counts: list[int]


class TrendsOut(Camel):
    interval: str
    periods: list[date]
    series: list[Series]
    chart: list[Series]
    truncated: bool


def periods_of(start: date, end: date, interval: str) -> list[date]:
    """Every bucket start from the one holding `start` to the one holding `end`."""
    if interval == "week":
        current = start - timedelta(days=start.weekday())
        out = []
        while current <= end:
            out.append(current)
            current += timedelta(days=7)
        return out
    current = start.replace(day=1)
    out = []
    while current <= end:
        out.append(current)
        current = (current.replace(day=28) + timedelta(days=4)).replace(day=1)
    return out


def _escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


@router.get(
    "/trends",
    response_model=TrendsOut,
    response_model_by_alias=True,
    summary="Answer choices picked per week or month (FR-007-12)",
)
async def trends(
    ctx: Context,
    filters: FilterQuery,
    request: Request,
    interval: Annotated[str | None, Query(max_length=8)] = None,
    pattern: Annotated[str | None, Query(max_length=8)] = None,
    choice_text: Annotated[str | None, Query(alias="choiceText", max_length=100)] = None,
) -> TrendsOut:
    capsules = ctx.require(VIEW)
    bucket = one_of(interval, INTERVALS, "interval")
    kind = one_of(pattern, tuple(PATTERNS), "pattern")
    where = await scored_where(ctx, request, capsules, filters)
    parts: list[sql.Composable] = [where, PATTERNS[kind]]
    if choice_text and choice_text.strip():
        parts.append(
            sql.SQL("c.label ILIKE {} ESCAPE '\\'").format(
                sql.Literal(f"%{_escape_like(choice_text.strip())}%")
            )
        )
    await ctx.cur.execute(
        sql.SQL(
            "SELECT c.label, date_trunc({bucket}, a.audit_date)::date AS period, count(*) AS n"
            " FROM analytics.answer_facts f JOIN analytics.audit_facts a"
            " ON a.tenant_id = f.tenant_id AND a.audit_id = f.audit_id"
            " CROSS JOIN LATERAL unnest(CASE WHEN cardinality(f.option_labels) > 0"
            " THEN f.option_labels WHEN f.not_applicable THEN ARRAY[{na}]::text[]"
            " ELSE ARRAY[]::text[] END) AS c(label)"
            " WHERE {where} GROUP BY 1, 2"
        ).format(
            bucket=sql.Literal(bucket),
            na=sql.Literal(NA_LABEL),
            where=sql.SQL(" AND ").join(parts),
        )
    )
    rows = await ctx.cur.fetchall()
    periods = periods_of(filters.date_from, filters.date_to, bucket)
    index = {p: i for i, p in enumerate(periods)}
    counts: dict[str, list[int]] = {}
    for r in rows:
        line = counts.setdefault(r["label"], [0] * len(periods))
        line[index[r["period"]]] += r["n"]
    ordered = sorted(counts.items(), key=lambda item: (-sum(item[1]), item[0]))
    series = [Series(label=label, counts=line) for label, line in ordered]
    chart = series[:CHART_LINES]
    rest = series[CHART_LINES:]
    if rest:
        chart = [
            *chart,
            Series(
                label="Other", counts=[sum(s.counts[i] for s in rest) for i in range(len(periods))]
            ),
        ]
    return TrendsOut(
        interval=bucket,
        periods=periods,
        series=series[:MAX_SERIES],
        chart=chart,
        truncated=len(series) > MAX_SERIES,
    )
