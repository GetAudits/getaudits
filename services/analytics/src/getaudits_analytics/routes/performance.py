"""Performance and performance analysis (007 T12; FR-007-13, 14).

Performance compares the page's period with the previous period of the same length, per
location, company or checklist: audits completed, average score and failed answers, with the
change. `direction` reads the average score: up, down or same, and null when either period has
no average to compare (the screen shows it as text as well as a marker, BR-007-07).

Performance analysis groups by auditor: audits completed, average score, average failed answers
per audit, average minutes from start to submit (audits with a start time), and the share of
scheduled audits submitted on the occurrence's day, both days read in the location's time zone.
"""

from __future__ import annotations

import re
from typing import Annotated

from fastapi import APIRouter, Query, Request
from getaudits_shared.csvexport import MAX_ROWS, TooManyRows
from getaudits_shared.errors import ApiError
from psycopg import sql

from getaudits_analytics.access import VIEW, Context
from getaudits_analytics.filters import FilterQuery
from getaudits_analytics.routes.common import Camel, one_of, rounded, scored_where
from getaudits_analytics.routes.home import Period, previous

router = APIRouter(tags=["performance"])

GROUPS = {
    "location": ("location_id", "location_name"),
    "company": ("company_id", "company_name"),
    "checklist": ("checklist_id", "checklist_name"),
}
MAX_GROUPS = MAX_ROWS
MAX_AUDITORS = 200
_ID = re.compile(r"^[0-9a-f]{32}$")


class PeriodFigures(Camel):
    completed: int
    average_score: float | None
    failed_answers: int


class PerformanceRow(Camel):
    id: str
    name: str | None
    current: PeriodFigures
    previous: PeriodFigures
    completed_change: int
    average_change: float | None
    failed_change: int
    direction: str | None


class PerformanceOut(Camel):
    group_by: str
    period: Period
    previous_period: Period
    items: list[PerformanceRow]


class AuditorRow(Camel):
    auditor_id: str
    auditor_name: str | None
    completed: int
    average_score: float | None
    average_failed: float | None
    average_duration_minutes: float | None
    on_scheduled_day_share: float | None


class AuditorsOut(Camel):
    items: list[AuditorRow]


def _direction(now: float | None, before: float | None) -> tuple[float | None, str | None]:
    if now is None or before is None:
        return None, None
    change = round(now - before, 2)
    return change, "up" if change > 0 else "down" if change < 0 else "same"


@router.get(
    "/performance",
    response_model=PerformanceOut,
    response_model_by_alias=True,
    summary="Each group's figures for the period and the previous one (FR-007-13)",
)
async def performance(
    ctx: Context,
    filters: FilterQuery,
    request: Request,
    group_by: Annotated[str | None, Query(alias="groupBy", max_length=16)] = None,
) -> PerformanceOut:
    capsules = ctx.require(VIEW)
    chosen = one_of(group_by, tuple(GROUPS), "groupBy")
    column, name = GROUPS[chosen]
    before = previous(filters)
    current_where = await scored_where(ctx, request, capsules, filters)
    previous_where = await scored_where(ctx, request, capsules, before)
    # One pass over both periods; a group shows when it has an audit in either.
    await ctx.cur.execute(
        sql.SQL(
            "SELECT a.{col} AS id,"
            " (array_agg(a.{name} ORDER BY a.audit_date DESC, a.audit_id))[1] AS name,"
            " count(*) FILTER (WHERE {now}) AS completed,"
            " avg(a.percentage) FILTER (WHERE {now}) AS average,"
            " coalesce(sum(a.failed_count) FILTER (WHERE {now}), 0) AS failed,"
            " count(*) FILTER (WHERE {before}) AS p_completed,"
            " avg(a.percentage) FILTER (WHERE {before}) AS p_average,"
            " coalesce(sum(a.failed_count) FILTER (WHERE {before}), 0) AS p_failed"
            " FROM analytics.audit_facts a WHERE ({now}) OR ({before})"
            " GROUP BY a.{col} ORDER BY 2 NULLS LAST, 1 LIMIT {limit}"
        ).format(
            col=sql.Identifier(column),
            name=sql.Identifier(name),
            now=current_where,
            before=previous_where,
            limit=sql.Literal(MAX_GROUPS + 1),
        )
    )
    rows = await ctx.cur.fetchall()
    if len(rows) > MAX_GROUPS:
        raise ApiError(422, "too_many_rows", str(TooManyRows(MAX_GROUPS)))
    items = []
    for r in rows:
        now = PeriodFigures(
            completed=r["completed"],
            average_score=rounded(r["average"]),
            failed_answers=int(r["failed"]),
        )
        then = PeriodFigures(
            completed=r["p_completed"],
            average_score=rounded(r["p_average"]),
            failed_answers=int(r["p_failed"]),
        )
        change, direction = _direction(now.average_score, then.average_score)
        items.append(
            PerformanceRow(
                id=r["id"],
                name=r["name"],
                current=now,
                previous=then,
                completed_change=now.completed - then.completed,
                average_change=change,
                failed_change=now.failed_answers - then.failed_answers,
                direction=direction,
            )
        )
    return PerformanceOut(
        group_by=chosen,
        period=Period(date_from=filters.date_from, date_to=filters.date_to),
        previous_period=Period(date_from=before.date_from, date_to=before.date_to),
        items=items,
    )


@router.get(
    "/performance/auditors",
    response_model=AuditorsOut,
    response_model_by_alias=True,
    summary="Figures per auditor for the filter (FR-007-14)",
)
async def auditors(
    ctx: Context,
    filters: FilterQuery,
    request: Request,
    auditor: Annotated[list[str] | None, Query()] = None,
) -> AuditorsOut:
    capsules = ctx.require(VIEW)
    chosen = auditor or []
    if len(chosen) > MAX_AUDITORS or any(not _ID.match(a) for a in chosen):
        raise ApiError(
            422, "invalid_filter", f"auditor takes up to {MAX_AUDITORS} 32-character ids."
        )
    where = await scored_where(ctx, request, capsules, filters)
    parts = [where, sql.SQL("a.auditor_id IS NOT NULL")]
    if chosen:
        parts.append(sql.SQL("a.auditor_id = ANY({}::text[])").format(sql.Literal(chosen)))
    await ctx.cur.execute(
        sql.SQL(
            "SELECT a.auditor_id,"
            " (array_agg(a.auditor_name ORDER BY a.audit_date DESC, a.audit_id))[1] AS name,"
            " count(*) AS completed, avg(a.percentage) AS average,"
            " avg(a.failed_count) AS failed,"
            " avg(extract(epoch FROM a.submitted_at - a.started_at) / 60)"
            " FILTER (WHERE a.started_at IS NOT NULL AND a.submitted_at >= a.started_at)"
            " AS duration,"
            " count(*) FILTER (WHERE a.occurrence_starts_at IS NOT NULL) AS scheduled,"
            " count(*) FILTER (WHERE a.occurrence_starts_at IS NOT NULL"
            " AND (a.submitted_at AT TIME ZONE a.time_zone)::date"
            " = (a.occurrence_starts_at AT TIME ZONE a.time_zone)::date) AS on_day"
            " FROM analytics.audit_facts a WHERE {} GROUP BY a.auditor_id"
            " ORDER BY 2 NULLS LAST, 1 LIMIT {}"
        ).format(sql.SQL(" AND ").join(parts), sql.Literal(MAX_GROUPS))
    )
    return AuditorsOut(
        items=[
            AuditorRow(
                auditor_id=r["auditor_id"],
                auditor_name=r["name"],
                completed=r["completed"],
                average_score=rounded(r["average"]),
                average_failed=rounded(r["failed"]),
                average_duration_minutes=rounded(r["duration"]),
                on_scheduled_day_share=(
                    round(100 * r["on_day"] / r["scheduled"], 2) if r["scheduled"] else None
                ),
            )
            for r in await ctx.cur.fetchall()
        ]
    )
