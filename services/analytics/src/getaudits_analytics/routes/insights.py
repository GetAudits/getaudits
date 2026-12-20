"""Insights: audits, actions, schedules and locations (007 T14; FR-007-25 to 28; AC-007-06).

- Audits: completed and average score per week of the period (every week listed, Monday
  start), by company and by checklist, rating bands, and the share of audits with a failed
  answer. Scores from submitted audits only; `inProgress` appears when the setting includes
  audits in progress.
- Actions (action access): raised and closed per week (by the day each happened, in the
  action's time zone), open (not closed) and overdue per priority, average days to close per
  priority, repeat actions, and the 10 locations with the most open actions. The actions are
  those of the action plan for the filter (plan A21).
- Schedules (schedule access): occurrence counts from the schedules service for the period in
  the caller's scope, completion rate (completed on time or late over planned) by location and
  checklist, and the 10 locations with the most missed occurrences. The service being
  unreachable answers 503.
- Locations: every active location in scope and the company, location and tag filters, with
  audits completed and average score in the period, the last audit date, open actions and
  missed occurrences (when the caller may see those); locations not audited in the period first.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from fastapi import APIRouter, Request
from getaudits_shared.errors import ApiError
from psycopg import sql
from pydantic import Field

from getaudits_analytics.access import (
    ACTIONS_FEATURE,
    ACTIONS_VIEW,
    SCHEDULES_FEATURE,
    SCHEDULES_VIEW,
    VIEW,
    AnalyticsContext,
    Context,
)
from getaudits_analytics.filters import FilterQuery, Filters
from getaudits_analytics.internal import call
from getaudits_analytics.routes.actions import ACTIONS_FROM, action_capsule_sql, action_where
from getaudits_analytics.routes.common import Camel, any_status_where, rate, rounded, scored_where
from getaudits_analytics.routes.home import narrowed_scope
from getaudits_analytics.scope import LOCATIONS_PAGE, include_in_progress, tagged_locations

router = APIRouter(tags=["insights"])

TOP = 10


def weeks_of(start: date, end: date) -> list[date]:
    current = start - timedelta(days=start.weekday())
    out = []
    while current <= end:
        out.append(current)
        current += timedelta(days=7)
    return out


# Audit insights


class AuditWeek(Camel):
    week: date
    completed: int
    average_score: float | None


class Group(Camel):
    id: str
    name: str | None
    completed: int
    average_score: float | None


class Bands(Camel):
    above_90: int = Field(alias="above90")
    from_70_to_89: int = Field(alias="from70To89")
    below_70: int = Field(alias="below70")


class AuditInsights(Camel):
    weekly: list[AuditWeek]
    by_company: list[Group]
    by_checklist: list[Group]
    bands: Bands
    failed_share: float
    in_progress: int | None


async def _groups(cur, where: sql.Composable, column: str, name: str) -> list[Group]:
    await cur.execute(
        sql.SQL(
            "SELECT a.{col} AS id,"
            " (array_agg(a.{name} ORDER BY a.audit_date DESC, a.audit_id))[1] AS name,"
            " count(*) AS n, avg(a.percentage) AS average FROM analytics.audit_facts a"
            " WHERE {where} GROUP BY a.{col} ORDER BY 2 NULLS LAST, 1 LIMIT 5000"
        ).format(col=sql.Identifier(column), name=sql.Identifier(name), where=where)
    )
    return [
        Group(id=r["id"], name=r["name"], completed=r["n"], average_score=rounded(r["average"]))
        for r in await cur.fetchall()
    ]


@router.get(
    "/insights/audits",
    response_model=AuditInsights,
    response_model_by_alias=True,
    summary="Audit insights: weekly, by company and checklist, bands, failed share (FR-007-25)",
)
async def audit_insights(ctx: Context, filters: FilterQuery, request: Request) -> AuditInsights:
    capsules = ctx.require(VIEW)
    where = await scored_where(ctx, request, capsules, filters)
    await ctx.cur.execute(
        sql.SQL(
            "SELECT date_trunc('week', a.audit_date)::date AS week, count(*) AS n,"
            " avg(a.percentage) AS average FROM analytics.audit_facts a WHERE {} GROUP BY 1"
        ).format(where)
    )
    by_week = {r["week"]: r for r in await ctx.cur.fetchall()}
    weekly = [
        AuditWeek(
            week=w,
            completed=by_week[w]["n"] if w in by_week else 0,
            average_score=rounded(by_week[w]["average"]) if w in by_week else None,
        )
        for w in weeks_of(filters.date_from, filters.date_to)
    ]
    await ctx.cur.execute(
        sql.SQL(
            "SELECT count(*) AS n,"
            " count(*) FILTER (WHERE a.percentage >= 90) AS above_90,"
            " count(*) FILTER (WHERE a.percentage >= 70 AND a.percentage < 90) AS mid,"
            " count(*) FILTER (WHERE a.percentage < 70) AS below_70,"
            " count(*) FILTER (WHERE a.failed_count > 0) AS failed"
            " FROM analytics.audit_facts a WHERE {}"
        ).format(where)
    )
    totals = await ctx.cur.fetchone()
    in_progress = None
    if await include_in_progress(ctx.cur):
        progress = await any_status_where(ctx, request, capsules, filters)
        await ctx.cur.execute(
            sql.SQL(
                "SELECT count(*) AS n FROM analytics.audit_facts a"
                " WHERE {} AND a.status = 'in_progress'"
            ).format(progress)
        )
        in_progress = (await ctx.cur.fetchone())["n"]
    return AuditInsights(
        weekly=weekly,
        by_company=await _groups(ctx.cur, where, "company_id", "company_name"),
        by_checklist=await _groups(ctx.cur, where, "checklist_id", "checklist_name"),
        bands=Bands(
            above_90=totals["above_90"], from_70_to_89=totals["mid"], below_70=totals["below_70"]
        ),
        failed_share=rate(totals["failed"], totals["n"]),
        in_progress=in_progress,
    )


# Action insights


class ActionWeek(Camel):
    week: date
    raised: int
    closed: int


class PriorityFigures(Camel):
    priority: str | None
    open: int
    overdue: int
    average_days_to_close: float | None


class LocationOpen(Camel):
    location_id: str | None
    name: str | None
    open: int


class ActionInsights(Camel):
    weekly: list[ActionWeek]
    by_priority: list[PriorityFigures]
    repeat: int
    top_locations: list[LocationOpen]


_TZ = sql.SQL("coalesce(f.time_zone, 'UTC')")


@router.get(
    "/insights/actions",
    response_model=ActionInsights,
    response_model_by_alias=True,
    summary="Action insights: weekly raised and closed, by priority, repeats, top locations "
    "(FR-007-26)",
)
async def action_insights(ctx: Context, filters: FilterQuery, request: Request) -> ActionInsights:
    ctx.require(VIEW)
    capsules = ctx.require(ACTIONS_VIEW, ACTIONS_FEATURE)
    where = await action_where(ctx, request, capsules, filters, [], [])
    today = sql.SQL("({}::timestamptz AT TIME ZONE {})::date").format(sql.Literal(ctx.now), _TZ)
    await ctx.cur.execute(
        sql.SQL(
            "SELECT date_trunc('week', (f.raised_at AT TIME ZONE {tz})::date)::date AS week,"
            " count(*) AS n FROM {from_} WHERE {where} GROUP BY 1"
        ).format(tz=_TZ, from_=ACTIONS_FROM, where=where)
    )
    raised = {r["week"]: r["n"] for r in await ctx.cur.fetchall()}
    await ctx.cur.execute(
        sql.SQL(
            "SELECT date_trunc('week', (f.closed_at AT TIME ZONE {tz})::date)::date AS week,"
            " count(*) AS n FROM {from_} WHERE {where} AND f.closed_at IS NOT NULL GROUP BY 1"
        ).format(tz=_TZ, from_=ACTIONS_FROM, where=where)
    )
    closed = {r["week"]: r["n"] for r in await ctx.cur.fetchall()}
    weekly = [
        ActionWeek(week=w, raised=raised.get(w, 0), closed=closed.get(w, 0))
        for w in weeks_of(filters.date_from, filters.date_to)
    ]
    await ctx.cur.execute(
        sql.SQL(
            "SELECT f.priority, count(*) FILTER (WHERE f.status <> 'closed') AS open,"
            " count(*) FILTER (WHERE f.status <> 'closed'"
            " AND (f.due_at AT TIME ZONE {tz})::date < {today}) AS overdue,"
            " avg(extract(epoch FROM f.closed_at - f.raised_at) / 86400)"
            " FILTER (WHERE f.status = 'closed' AND f.closed_at IS NOT NULL) AS days"
            " FROM {from_} WHERE {where} GROUP BY f.priority"
            " ORDER BY f.priority IS NULL, f.priority"
        ).format(tz=_TZ, today=today, from_=ACTIONS_FROM, where=where)
    )
    by_priority = [
        PriorityFigures(
            priority=r["priority"],
            open=r["open"],
            overdue=r["overdue"],
            average_days_to_close=rounded(r["days"]),
        )
        for r in await ctx.cur.fetchall()
    ]
    await ctx.cur.execute(
        sql.SQL("SELECT count(*) AS n FROM {} WHERE {} AND f.repeat").format(ACTIONS_FROM, where)
    )
    repeat = (await ctx.cur.fetchone())["n"]
    await ctx.cur.execute(
        sql.SQL(
            "SELECT f.location_id, max(f.location_name) AS name, count(*) AS n FROM {} WHERE {}"
            " AND f.status <> 'closed' GROUP BY f.location_id ORDER BY n DESC, name, 1 LIMIT {}"
        ).format(ACTIONS_FROM, where, sql.Literal(TOP))
    )
    top = [
        LocationOpen(location_id=r["location_id"], name=r["name"], open=r["n"])
        for r in await ctx.cur.fetchall()
    ]
    return ActionInsights(weekly=weekly, by_priority=by_priority, repeat=repeat, top_locations=top)


# Schedule insights


class OccurrenceFigures(Camel):
    planned: int
    completed_on_time: int
    completed_late: int
    missed: int
    skipped: int
    completion_rate: float


class OccurrenceGroup(OccurrenceFigures):
    id: str | None
    name: str | None


class ScheduleInsights(Camel):
    totals: OccurrenceFigures
    by_location: list[OccurrenceGroup]
    by_checklist: list[OccurrenceGroup]
    most_missed: list[OccurrenceGroup]


def _figures(rows: list[dict[str, Any]]) -> dict[str, Any]:
    keys = ("planned", "completedOnTime", "completedLate", "missed", "skipped")
    sums = {k: sum(r[k] for r in rows) for k in keys}
    return {
        "planned": sums["planned"],
        "completed_on_time": sums["completedOnTime"],
        "completed_late": sums["completedLate"],
        "missed": sums["missed"],
        "skipped": sums["skipped"],
        "completion_rate": rate(sums["completedOnTime"] + sums["completedLate"], sums["planned"]),
    }


async def _filter_locations(ctx: AnalyticsContext, request: Request, filters: Filters):
    chosen = set(filters.location_ids) if filters.location_ids else None
    if filters.location_tag_ids:
        tagged = set(
            await tagged_locations(
                request.app.state.platform, ctx.tenant_id, filters.location_tag_ids
            )
        )
        chosen = tagged if chosen is None else chosen & tagged
    return None if chosen is None else sorted(chosen)


async def occurrence_rows(
    ctx: AnalyticsContext, request: Request, filters: Filters, capsules: list, group_by: str
) -> list[dict[str, Any]]:
    """Occurrence counts in scope and the filters from the schedules service; 503 when it
    cannot be reached."""
    args: dict[str, Any] = {
        "from": filters.date_from.isoformat(),
        "to": filters.date_to.isoformat(),
        "scope": narrowed_scope(capsules, filters),
        "group_by": group_by,
    }
    locations = await _filter_locations(ctx, request, filters)
    if locations is not None:
        args["location_ids"] = locations
    if filters.checklist_ids:
        args["checklist_ids"] = list(filters.checklist_ids)
    out = await call(
        request.app.state.schedules, "schedules", "occurrence_counts", ctx.tenant_id, **args
    )
    return out["rows"]


def _grouped(rows: list[dict[str, Any]]) -> list[OccurrenceGroup]:
    groups: dict[str | None, list[dict[str, Any]]] = {}
    names: dict[str | None, str | None] = {}
    for r in rows:
        groups.setdefault(r["groupId"], []).append(r)
        names.setdefault(r["groupId"], r["groupName"])
    items = [
        OccurrenceGroup(id=gid, name=names[gid], **_figures(group)) for gid, group in groups.items()
    ]
    return sorted(items, key=lambda g: (g.name is None, g.name or "", g.id or ""))


@router.get(
    "/insights/schedules",
    response_model=ScheduleInsights,
    response_model_by_alias=True,
    summary="Schedule insights: planned, on time, late, missed, skipped, completion rates "
    "(FR-007-27)",
)
async def schedule_insights(
    ctx: Context, filters: FilterQuery, request: Request
) -> ScheduleInsights:
    ctx.require(VIEW)
    capsules = ctx.require(SCHEDULES_VIEW, SCHEDULES_FEATURE)
    totals = await occurrence_rows(ctx, request, filters, capsules, "none")
    by_location = _grouped(await occurrence_rows(ctx, request, filters, capsules, "location"))
    by_checklist = _grouped(await occurrence_rows(ctx, request, filters, capsules, "checklist"))
    most_missed = sorted(
        (g for g in by_location if g.missed > 0), key=lambda g: (-g.missed, g.name or "")
    )[:TOP]
    return ScheduleInsights(
        totals=OccurrenceFigures(**_figures(totals)),
        by_location=by_location,
        by_checklist=by_checklist,
        most_missed=most_missed,
    )


# Location insights


class LocationFigures(Camel):
    location_id: str
    name: str | None
    audited: bool
    completed: int
    average_score: float | None
    last_audit_date: date | None
    open_actions: int | None
    missed_occurrences: int | None


class LocationInsights(Camel):
    items: list[LocationFigures]
    unavailable: list[str]


async def _scoped_locations(
    ctx: AnalyticsContext, request: Request, filters: Filters, capsules: list
) -> list[dict[str, Any]]:
    """Active locations the caller's capsules cover, within the company, location and tag
    filters."""
    found: list[dict[str, Any]] = []
    after = None
    args: dict[str, Any] = {"status": "active", "limit": LOCATIONS_PAGE}
    if filters.location_tag_ids:
        args["tag_ids"] = list(filters.location_tag_ids)
    while True:
        page = await call(
            request.app.state.platform, "platform", "locations", ctx.tenant_id, after=after, **args
        )
        for loc in page["locations"]:
            if filters.company_ids and loc["companyId"] not in filters.company_ids:
                continue
            if filters.location_ids and loc["id"] not in filters.location_ids:
                continue
            if any(c.covers_location(loc["companyId"], loc["id"]) for c in capsules):
                found.append(loc)
        after = page.get("next")
        if not after:
            return found


@router.get(
    "/insights/locations",
    response_model=LocationInsights,
    response_model_by_alias=True,
    summary="Every location in scope with its figures, not audited first (FR-007-28)",
)
async def location_insights(
    ctx: Context, filters: FilterQuery, request: Request
) -> LocationInsights:
    capsules = ctx.require(VIEW)
    locations = await _scoped_locations(ctx, request, filters, capsules)
    ids = [loc["id"] for loc in locations]
    unavailable: list[str] = []
    where = await scored_where(ctx, request, capsules, filters)
    await ctx.cur.execute(
        sql.SQL(
            "SELECT a.location_id, count(*) AS n, avg(a.percentage) AS average"
            " FROM analytics.audit_facts a WHERE {} AND a.location_id = ANY({}::text[])"
            " GROUP BY a.location_id"
        ).format(where, sql.Literal(ids))
    )
    figures = {r["location_id"]: r for r in await ctx.cur.fetchall()}
    # The last audit ever, not only in the period: "not audited since".
    await ctx.cur.execute(
        "SELECT location_id, max(audit_date) AS last FROM analytics.audit_facts"
        " WHERE status = 'submitted' AND location_id = ANY(%s::text[]) GROUP BY location_id",
        (ids,),
    )
    last = {r["location_id"]: r["last"] for r in await ctx.cur.fetchall()}

    open_actions: dict[str, int] | None = None
    action_capsules = ctx.capsules(ACTIONS_VIEW, ACTIONS_FEATURE)
    if action_capsules:
        scope = sql.SQL(" OR ").join(action_capsule_sql(c) for c in action_capsules)
        await ctx.cur.execute(
            sql.SQL(
                "SELECT f.location_id, count(*) AS n FROM {} WHERE NOT f.archived"
                " AND f.status <> 'closed' AND ({}) AND f.location_id = ANY({}::text[])"
                " GROUP BY f.location_id"
            ).format(ACTIONS_FROM, scope, sql.Literal(ids))
        )
        open_actions = {r["location_id"]: r["n"] for r in await ctx.cur.fetchall()}

    missed: dict[str, int] | None = None
    schedule_capsules = ctx.capsules(SCHEDULES_VIEW, SCHEDULES_FEATURE)
    if schedule_capsules:
        try:
            rows = await occurrence_rows(ctx, request, filters, schedule_capsules, "location")
            missed = {}
            for r in rows:
                missed[r["groupId"]] = missed.get(r["groupId"], 0) + r["missed"]
        except ApiError:
            unavailable.append("schedules")

    items = [
        LocationFigures(
            location_id=loc["id"],
            name=loc.get("name"),
            audited=loc["id"] in figures,
            completed=figures[loc["id"]]["n"] if loc["id"] in figures else 0,
            average_score=rounded(figures[loc["id"]]["average"]) if loc["id"] in figures else None,
            last_audit_date=last.get(loc["id"]),
            open_actions=open_actions.get(loc["id"], 0) if open_actions is not None else None,
            missed_occurrences=missed.get(loc["id"], 0) if missed is not None else None,
        )
        for loc in locations
    ]
    items.sort(key=lambda i: (i.audited, i.name or "", i.location_id))
    return LocationInsights(items=items, unavailable=unavailable)
