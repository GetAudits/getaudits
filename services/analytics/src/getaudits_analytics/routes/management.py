"""Management view (009 T11; FR-009-14 to 16; plan A9).

Three tabs for people with full analytics access (directors), each with the 007 filters:

- Management: one row per manager (platform internal `team`: active people with direct reports)
  with the region of the tenant's analytics spine, audits submitted by their team, the average
  score, overdue actions assigned to their team and repeat failures (repeat actions raised from
  their team's audits); a manager's row drills down to the locations behind those figures.
- Contracts: one row per third party organisation (the email domain of third party assignees):
  actions assigned, closed on time, overdue, and the average days to close.
- Benchmarking: each location's average score, failure rate (failed answers out of answered
  ones, not applicable left out) and on time action closure, next to the tenant's and the
  region's figures over the same filters, with the difference.

Action figures need actions access (`sees_actions`); without it they are null. The figures
describe results; the wording never claims compliance or certification (BR-009-05).
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any

from fastapi import APIRouter, Request
from getaudits_shared.errors import ApiError
from psycopg import sql

from getaudits_analytics.access import (
    ACTIONS_FEATURE,
    ACTIONS_VIEW,
    FULL,
    AnalyticsContext,
    Context,
)
from getaudits_analytics.filters import FilterQuery, Filters
from getaudits_analytics.internal import call
from getaudits_analytics.routes.actions import ACTIONS_FROM, _local, _show, action_where
from getaudits_analytics.routes.common import Camel, rate, rounded, scored_where

router = APIRouter(tags=["management"])

_ID = re.compile(r"^[0-9a-f]{32}$")
REGION_PAGE = 500
MAX_LOCATIONS = 5000


class Region(Camel):
    id: str
    name: str


class ManagerRow(Camel):
    manager_id: str
    manager_name: str
    region: Region | None
    team_size: int
    audits: int
    average_score: float | None
    overdue_actions: int | None
    repeat_failures: int | None


class ManagersOut(Camel):
    items: list[ManagerRow]


class ManagerLocationRow(Camel):
    location_id: str
    location_name: str | None
    audits: int
    average_score: float | None
    overdue_actions: int | None
    repeat_failures: int | None


class ManagerLocationsOut(Camel):
    manager_id: str
    manager_name: str
    items: list[ManagerLocationRow]


class ContractRow(Camel):
    organisation: str
    assigned: int
    closed_on_time: int
    overdue: int
    average_days_to_close: float | None


class ContractsOut(Camel):
    items: list[ContractRow]


class Figures(Camel):
    average_score: float | None
    failure_rate: float | None
    on_time_closure: float | None


class Differences(Camel):
    average_score: float | None
    failure_rate: float | None
    on_time_closure: float | None


class BenchmarkRow(Camel):
    location_id: str
    location_name: str | None
    region: Region | None
    audits: int
    figures: Figures
    tenant_difference: Differences
    region_figures: Figures | None
    region_difference: Differences | None


class BenchmarkingOut(Camel):
    tenant: Figures
    items: list[BenchmarkRow]
    # How many locations there are; `items` stops at MAX_LOCATIONS. Always sent; optional in
    # the schema so the change is not breaking for clients of the earlier version.
    total: int | None = None


# Figures ----------------------------------------------------------------------------------


@dataclass
class Sums:
    """Sums behind the benchmarking figures, so a tenant or region figure is the same ratio over
    more rows (not an average of averages)."""

    audits: int = 0
    score_sum: float = 0.0
    scored: int = 0
    failed: int = 0
    answered: int = 0
    on_time: int = 0
    closed: int = 0
    names: list[str] = field(default_factory=list)

    def add(self, other: Sums) -> None:
        self.audits += other.audits
        self.score_sum += other.score_sum
        self.scored += other.scored
        self.failed += other.failed
        self.answered += other.answered
        self.on_time += other.on_time
        self.closed += other.closed

    def figures(self, actions: bool) -> Figures:
        return Figures(
            average_score=rounded(self.score_sum / self.scored) if self.scored else None,
            failure_rate=rate(self.failed, self.answered) if self.answered else None,
            on_time_closure=(rate(self.on_time, self.closed) if self.closed else None)
            if actions
            else None,
        )


def _diff(mine: Figures, other: Figures) -> Differences:
    def one(a: float | None, b: float | None) -> float | None:
        return None if a is None or b is None else round(a - b, 2)

    return Differences(
        average_score=one(mine.average_score, other.average_score),
        failure_rate=one(mine.failure_rate, other.failure_rate),
        on_time_closure=one(mine.on_time_closure, other.on_time_closure),
    )


def _region(value: Any) -> Region | None:
    if isinstance(value, dict) and value.get("id") and value.get("name"):
        return Region(id=value["id"], name=value["name"])
    return None


def _on_time() -> sql.Composable:
    """Closed by the due date, read in the action's time zone; no due date counts as on time."""
    return sql.SQL(
        "f.status = 'closed' AND f.closed_at IS NOT NULL"
        " AND (f.due_at IS NULL OR {closed} <= {due})"
    ).format(closed=_local("closed_at"), due=_local("due_at"))


def _pairs(managers: list[dict[str, Any]]) -> tuple[list[str], list[str]]:
    """(manager, team member) pairs as two arrays for `unnest`."""
    left: list[str] = []
    right: list[str] = []
    for m in managers:
        for member in m.get("teamIds") or []:
            left.append(m["id"])
            right.append(member)
    return left, right


async def _managers(ctx: AnalyticsContext, request: Request) -> list[dict[str, Any]]:
    result = await call(request.app.state.platform, "platform", "team", ctx.tenant_id)
    return [m for m in result.get("managers", []) if _ID.match(str(m.get("id", "")))]


async def _action_where(
    ctx: AnalyticsContext, request: Request, filters: Filters
) -> sql.Composable | None:
    """The action facts in the caller's actions scope and the filters, or None without access."""
    if not ctx.sees_actions:
        return None
    capsules = ctx.capsules(ACTIONS_VIEW, ACTIONS_FEATURE)
    return await action_where(ctx, request, capsules, filters, [], [])


# Management -------------------------------------------------------------------------------


async def _team_figures(
    ctx: AnalyticsContext,
    request: Request,
    filters: Filters,
    managers: list[dict[str, Any]],
    by_location: bool,
) -> dict[tuple[str, str], dict[str, Any]]:
    """Figures per manager (and location when `by_location`), keyed (manager, location or "")."""
    capsules = ctx.require(FULL)
    left, right = _pairs(managers)
    pairs = sql.SQL("unnest({}::text[], {}::text[]) AS p(manager_id, member_id)").format(
        sql.Literal(left), sql.Literal(right)
    )
    out: dict[tuple[str, str], dict[str, Any]] = defaultdict(
        lambda: {"audits": 0, "average": None, "overdue": 0, "repeat": 0, "name": None}
    )
    audit_where = await scored_where(ctx, request, capsules, filters, alias="x")
    location = sql.SQL("x.location_id") if by_location else sql.SQL("''")
    await ctx.cur.execute(
        sql.SQL(
            "SELECT p.manager_id, {loc} AS location_id,"
            " (array_agg(x.location_name ORDER BY x.audit_date DESC))[1] AS location_name,"
            " count(DISTINCT x.audit_id) AS audits, avg(x.percentage) AS average"
            " FROM {pairs} JOIN analytics.audit_facts x ON x.auditor_id = p.member_id"
            " WHERE {where} GROUP BY 1, 2"
        ).format(loc=location, pairs=pairs, where=audit_where)
    )
    for r in await ctx.cur.fetchall():
        row = out[(r["manager_id"], r["location_id"])]
        row.update(audits=r["audits"], average=r["average"], name=r["location_name"])
    where = await _action_where(ctx, request, filters)
    if where is not None:
        location = sql.SQL("coalesce(f.location_id, '')") if by_location else sql.SQL("''")
        await ctx.cur.execute(
            sql.SQL(
                "SELECT p.manager_id, {loc} AS location_id,"
                " (array_agg(f.location_name))[1] AS location_name,"
                " count(DISTINCT f.action_id) FILTER (WHERE f.assignee_ids @> ARRAY[p.member_id]"
                " AND {overdue}) AS overdue,"
                " count(DISTINCT f.action_id) FILTER (WHERE f.repeat"
                " AND au.auditor_id = p.member_id) AS repeat"
                " FROM {pairs} JOIN {source}"
                " ON f.assignee_ids @> ARRAY[p.member_id] OR au.auditor_id = p.member_id"
                " WHERE {where} GROUP BY 1, 2"
            ).format(
                loc=location,
                pairs=pairs,
                source=ACTIONS_FROM,
                overdue=_show("overdue", ctx.now),
                where=where,
            )
        )
        for r in await ctx.cur.fetchall():
            row = out[(r["manager_id"], r["location_id"])]
            row.update(overdue=r["overdue"], repeat=r["repeat"])
            row["name"] = row["name"] or r["location_name"]
    return out


@router.get(
    "/management/managers",
    response_model=ManagersOut,
    response_model_by_alias=True,
    summary="Each manager's team figures with their region (FR-009-14)",
)
async def managers(ctx: Context, filters: FilterQuery, request: Request) -> ManagersOut:
    ctx.require(FULL)
    people = await _managers(ctx, request)
    figures = await _team_figures(ctx, request, filters, people, by_location=False)
    actions = ctx.sees_actions
    items = []
    for m in people:
        f = figures.get((m["id"], ""), {})
        items.append(
            ManagerRow(
                manager_id=m["id"],
                manager_name=m.get("name") or "",
                region=_region(m.get("region")),
                team_size=len(m.get("teamIds") or []),
                audits=f.get("audits", 0),
                average_score=rounded(f.get("average")),
                overdue_actions=f.get("overdue", 0) if actions else None,
                repeat_failures=f.get("repeat", 0) if actions else None,
            )
        )
    return ManagersOut(items=items)


@router.get(
    "/management/managers/{manager_id}/locations",
    response_model=ManagerLocationsOut,
    response_model_by_alias=True,
    summary="One manager's figures per location (FR-009-14 drill down)",
)
async def manager_locations(
    manager_id: str, ctx: Context, filters: FilterQuery, request: Request
) -> ManagerLocationsOut:
    ctx.require(FULL)
    people = await _managers(ctx, request)
    manager = next((m for m in people if m["id"] == manager_id), None)
    if manager is None:
        raise ApiError(404, "not_found", "Manager not found")
    figures = await _team_figures(ctx, request, filters, [manager], by_location=True)
    actions = ctx.sees_actions
    items = [
        ManagerLocationRow(
            location_id=loc,
            location_name=f["name"],
            audits=f["audits"],
            average_score=rounded(f["average"]),
            overdue_actions=f["overdue"] if actions else None,
            repeat_failures=f["repeat"] if actions else None,
        )
        for (_, loc), f in figures.items()
        if loc
    ]
    items.sort(key=lambda r: ((r.location_name or "").lower(), r.location_id))
    return ManagerLocationsOut(
        manager_id=manager["id"], manager_name=manager.get("name") or "", items=items
    )


# Contracts --------------------------------------------------------------------------------


@router.get(
    "/management/contracts",
    response_model=ContractsOut,
    response_model_by_alias=True,
    summary="Third party organisations' action figures (FR-009-15)",
)
async def contracts(ctx: Context, filters: FilterQuery, request: Request) -> ContractsOut:
    ctx.require(FULL)
    ctx.require(ACTIONS_VIEW, ACTIONS_FEATURE)
    where = await _action_where(ctx, request, filters)
    await ctx.cur.execute(
        sql.SQL(
            "SELECT d.domain, count(*) AS assigned,"
            " count(*) FILTER (WHERE {on_time}) AS on_time,"
            " count(*) FILTER (WHERE {overdue}) AS overdue,"
            " avg(extract(epoch FROM f.closed_at - f.raised_at) / 86400)"
            " FILTER (WHERE f.status = 'closed' AND f.closed_at IS NOT NULL) AS days"
            " FROM {source} CROSS JOIN LATERAL unnest(f.third_party_domains) AS d(domain)"
            " WHERE {where} GROUP BY d.domain ORDER BY d.domain"
        ).format(
            on_time=_on_time(),
            overdue=_show("overdue", ctx.now),
            source=ACTIONS_FROM,
            where=where,
        )
    )
    return ContractsOut(
        items=[
            ContractRow(
                organisation=r["domain"],
                assigned=r["assigned"],
                closed_on_time=r["on_time"],
                overdue=r["overdue"],
                average_days_to_close=rounded(r["days"]),
            )
            for r in await ctx.cur.fetchall()
        ]
    )


# Benchmarking -----------------------------------------------------------------------------


async def _regions(
    ctx: AnalyticsContext, request: Request, location_ids: list[str]
) -> dict[str, Region | None]:
    found: dict[str, Region | None] = {}
    for start in range(0, len(location_ids), REGION_PAGE):
        page = await call(
            request.app.state.platform,
            "platform",
            "locations",
            ctx.tenant_id,
            ids=location_ids[start : start + REGION_PAGE],
            status="all",
        )
        for loc in page.get("locations", []):
            found[loc["id"]] = _region(loc.get("region"))
    return found


@router.get(
    "/management/benchmarking",
    response_model=BenchmarkingOut,
    response_model_by_alias=True,
    summary="Each location against the tenant and region figures (FR-009-16)",
)
async def benchmarking(ctx: Context, filters: FilterQuery, request: Request) -> BenchmarkingOut:
    capsules = ctx.require(FULL)
    where = await scored_where(ctx, request, capsules, filters)
    sums: dict[str, Sums] = defaultdict(Sums)
    await ctx.cur.execute(
        sql.SQL(
            "SELECT a.location_id,"
            " (array_agg(a.location_name ORDER BY a.audit_date DESC))[1] AS name,"
            " count(*) AS audits, coalesce(sum(a.percentage), 0) AS score_sum,"
            " count(a.percentage) AS scored,"
            " coalesce(sum(x.failed), 0) AS failed, coalesce(sum(x.answered), 0) AS answered"
            " FROM analytics.audit_facts a LEFT JOIN LATERAL ("
            " SELECT count(*) FILTER (WHERE n.failed) AS failed, count(*) AS answered"
            " FROM analytics.answer_facts n WHERE n.tenant_id = a.tenant_id"
            " AND n.audit_id = a.audit_id AND NOT n.not_applicable) x ON true"
            " WHERE {where} GROUP BY a.location_id"
        ).format(where=where)
    )
    for r in await ctx.cur.fetchall():
        s = sums[r["location_id"]]
        s.audits = r["audits"]
        s.score_sum = float(r["score_sum"])
        s.scored = r["scored"]
        s.failed = r["failed"]
        s.answered = r["answered"]
        s.names = [r["name"]] if r["name"] else []
    actions = ctx.sees_actions
    action_where_ = await _action_where(ctx, request, filters)
    if action_where_ is not None:
        await ctx.cur.execute(
            sql.SQL(
                "SELECT f.location_id, (array_agg(f.location_name))[1] AS name,"
                " count(*) FILTER (WHERE f.status = 'closed') AS closed,"
                " count(*) FILTER (WHERE {on_time}) AS on_time"
                " FROM {source} WHERE {where} AND f.location_id IS NOT NULL"
                " GROUP BY f.location_id"
            ).format(on_time=_on_time(), source=ACTIONS_FROM, where=action_where_)
        )
        for r in await ctx.cur.fetchall():
            s = sums[r["location_id"]]
            s.closed, s.on_time = r["closed"], r["on_time"]
            if not s.names and r["name"]:
                s.names = [r["name"]]
    tenant = Sums()
    for s in sums.values():
        tenant.add(s)
    regions = await _regions(ctx, request, sorted(sums))
    by_region: dict[str, Sums] = defaultdict(Sums)
    for loc, s in sums.items():
        region = regions.get(loc)
        if region:
            by_region[region.id].add(s)
    tenant_figures = tenant.figures(actions)
    items = []
    for loc, s in sums.items():
        mine = s.figures(actions)
        region = regions.get(loc)
        region_figures = by_region[region.id].figures(actions) if region else None
        items.append(
            BenchmarkRow(
                location_id=loc,
                location_name=s.names[0] if s.names else None,
                region=region,
                audits=s.audits,
                figures=mine,
                tenant_difference=_diff(mine, tenant_figures),
                region_figures=region_figures,
                region_difference=_diff(mine, region_figures) if region_figures else None,
            )
        )
    items.sort(key=lambda r: ((r.location_name or "").lower(), r.location_id))
    # Tenant and region figures cover every location; the rows stop at MAX_LOCATIONS, and
    # `total` says how many there are (CodeAnt on #412).
    return BenchmarkingOut(tenant=tenant_figures, items=items[:MAX_LOCATIONS], total=len(items))
