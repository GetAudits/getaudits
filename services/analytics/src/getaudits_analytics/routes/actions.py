"""Action plan: actions for the filter with how late each is, and the counts above the list
(007 T12; FR-007-15, 16; AC-007-04).

Needs action access as well as analytics access; the actions shown follow the caller's action
scope (the actions service's rule: company, location, and for checklist limits the checklist or
its departments, read from the audit the action came from; plan A21). The period applies to
the audit date of the action's audit, or to the day the action was raised (in its time zone)
when it has none. The company, checklist, location, location tag and custom field filters
apply; "Failed only" does not (it describes audits, not actions).

Days are read in the action's time zone: "Delayed by" is whole days from the due date to today
(or to the day it was closed), blank when not late; Overdue is not closed with a due date
before today; Due this week is not closed and due Monday to Sunday of the current week.
Resend email is the actions service's reminder (plan A14), called by the remote directly.
"""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Annotated

from fastapi import APIRouter, Query, Request
from getaudits_shared.access_grant import GrantCapsule
from getaudits_shared.errors import ApiError
from getaudits_shared.pagination import PageParams
from psycopg import sql

from getaudits_analytics.access import (
    ACTIONS_FEATURE,
    ACTIONS_VIEW,
    VIEW,
    AnalyticsContext,
    Context,
)
from getaudits_analytics.filters import FilterQuery, Filters
from getaudits_analytics.routes.common import Camel, one_of, rounded
from getaudits_analytics.scope import tagged_locations

router = APIRouter(tags=["action plan"])

MAX_ASSIGNEES = 50
MAX_PRIORITIES = 10
_ID = re.compile(r"^[0-9a-f]{32}$")
SHOW = ("all", "overdue", "due_week", "open", "closed")

_TZ = sql.SQL("coalesce(f.time_zone, 'UTC')")


class ActionRow(Camel):
    action_id: str
    number: str
    title: str | None
    location_name: str | None
    audit_id: str | None
    report_no: str | None
    audit_date: date | None
    status: str
    assignees: list[str]
    priority: str | None
    due_at: datetime | None
    time_zone: str | None
    delayed_by: int | None
    requested_due_at: datetime | None


class ActionCounts(Camel):
    open: int
    in_progress: int
    submitted: int
    overdue: int
    rejected: int
    closed: int
    average_days_to_close: float | None


class ActionPlanOut(Camel):
    counts: ActionCounts
    items: list[ActionRow]
    total: int
    total_pages: int
    page: int
    size: int


def action_capsule_sql(capsule: GrantCapsule) -> sql.Composable:
    """One capsule's scope over an `action_facts` row `f` with its audit `au` (may be null)."""
    parts: list[sql.Composable] = []
    if capsule.entity_ids:
        parts.append(
            sql.SQL("f.company_id = ANY({}::text[])").format(sql.Literal(capsule.entity_ids))
        )
    if capsule.location_ids:
        parts.append(
            sql.SQL("f.location_id = ANY({}::text[])").format(sql.Literal(capsule.location_ids))
        )
    if capsule.limits_checklists:
        parts.append(
            sql.SQL(
                "(f.checklist_id IS NULL OR f.checklist_id = ANY({k}::text[])"
                " OR coalesce(au.department_ids && {d}::text[], false))"
            ).format(k=sql.Literal(capsule.checklist_ids), d=sql.Literal(capsule.department_ids))
        )
    if not parts:
        return sql.SQL("TRUE")
    return sql.SQL("({})").format(sql.SQL(" AND ").join(parts))


def _today(now: datetime) -> sql.Composable:
    return sql.SQL("({}::timestamptz AT TIME ZONE {})::date").format(sql.Literal(now), _TZ)


def _local(column: str) -> sql.Composable:
    return sql.SQL("(f.{} AT TIME ZONE {})::date").format(sql.Identifier(column), _TZ)


async def action_where(
    ctx: AnalyticsContext,
    request: Request,
    capsules: list[GrantCapsule],
    filters: Filters,
    assignees: list[str],
    priorities: list[str],
) -> sql.Composable:
    raised = _local("raised_at")
    parts: list[sql.Composable] = [
        sql.SQL("NOT f.archived"),
        sql.SQL("({})").format(sql.SQL(" OR ").join(action_capsule_sql(c) for c in capsules)),
        sql.SQL("coalesce(au.audit_date, {}) BETWEEN {} AND {}").format(
            raised, sql.Literal(filters.date_from), sql.Literal(filters.date_to)
        ),
    ]
    for column, ids in (
        ("company_id", filters.company_ids),
        ("checklist_id", filters.checklist_ids),
        ("location_id", filters.location_ids),
    ):
        if ids:
            parts.append(
                sql.SQL("f.{} = ANY({}::text[])").format(
                    sql.Identifier(column), sql.Literal(list(ids))
                )
            )
    if filters.location_tag_ids:
        tagged = await tagged_locations(
            request.app.state.platform, ctx.tenant_id, filters.location_tag_ids
        )
        parts.append(sql.SQL("f.location_id = ANY({}::text[])").format(sql.Literal(tagged)))
    for field in filters.fields:
        parts.append(
            sql.SQL(
                "EXISTS (SELECT 1 FROM analytics.audit_fields x WHERE x.tenant_id = f.tenant_id"
                " AND x.audit_id = f.audit_id AND x.field_id = {}"
                " AND lower(x.value_text) = ANY({}::text[]))"
            ).format(sql.Literal(field.field_id), sql.Literal([v.lower() for v in field.values]))
        )
    if assignees:
        parts.append(sql.SQL("f.assignee_ids && {}::text[]").format(sql.Literal(assignees)))
    if priorities:
        parts.append(
            sql.SQL("lower(f.priority) = ANY({}::text[])").format(
                sql.Literal([p.lower() for p in priorities])
            )
        )
    return sql.SQL(" AND ").join(parts)


def _show(kind: str, now: datetime) -> sql.Composable:
    today, due = _today(now), _local("due_at")
    if kind == "overdue":
        return sql.SQL("f.status <> 'closed' AND {} < {}").format(due, today)
    if kind == "due_week":
        return sql.SQL(
            "f.status <> 'closed' AND {due} BETWEEN date_trunc('week', {today})::date"
            " AND date_trunc('week', {today})::date + 6"
        ).format(due=due, today=today)
    if kind == "open":
        return sql.SQL("f.status <> 'closed'")
    if kind == "closed":
        return sql.SQL("f.status = 'closed'")
    return sql.SQL("TRUE")


ACTIONS_FROM = sql.SQL(
    "analytics.action_facts f LEFT JOIN analytics.audit_facts au"
    " ON au.tenant_id = f.tenant_id AND au.audit_id = f.audit_id"
)


@router.get(
    "/actions",
    response_model=ActionPlanOut,
    response_model_by_alias=True,
    summary="Actions for the filter with Delayed by, and the counts above the list (FR-007-15, 16)",
)
async def action_plan(
    ctx: Context,
    filters: FilterQuery,
    request: Request,
    assignee: Annotated[list[str] | None, Query()] = None,
    priority: Annotated[list[str] | None, Query()] = None,
    show: Annotated[str | None, Query(max_length=16)] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 25,
) -> ActionPlanOut:
    ctx.require(VIEW)
    capsules = ctx.require(ACTIONS_VIEW, ACTIONS_FEATURE)
    assignees = assignee or []
    if len(assignees) > MAX_ASSIGNEES or any(not _ID.match(a) for a in assignees):
        raise ApiError(
            422, "invalid_filter", f"assignee takes up to {MAX_ASSIGNEES} 32-character ids."
        )
    priorities = [p.strip() for p in priority or [] if p.strip()]
    if len(priorities) > MAX_PRIORITIES or any(len(p) > 100 for p in priorities):
        raise ApiError(422, "invalid_filter", f"priority takes up to {MAX_PRIORITIES} values.")
    kind = one_of(show, SHOW, "show")
    params = PageParams(page=page, size=size)
    now = ctx.now
    base = await action_where(ctx, request, capsules, filters, assignees, priorities)

    await ctx.cur.execute(
        sql.SQL(
            "SELECT count(*) FILTER (WHERE f.status = 'open') AS open,"
            " count(*) FILTER (WHERE f.status = 'in_progress') AS in_progress,"
            " count(*) FILTER (WHERE f.status = 'submitted') AS submitted,"
            " count(*) FILTER (WHERE {overdue}) AS overdue,"
            " count(*) FILTER (WHERE f.status = 'rejected') AS rejected,"
            " count(*) FILTER (WHERE f.status = 'closed') AS closed,"
            " avg(extract(epoch FROM f.closed_at - f.raised_at) / 86400)"
            " FILTER (WHERE f.status = 'closed' AND f.closed_at IS NOT NULL) AS days_to_close"
            " FROM {from_} WHERE {where}"
        ).format(overdue=_show("overdue", now), from_=ACTIONS_FROM, where=base)
    )
    c = await ctx.cur.fetchone()
    counts = ActionCounts(
        open=c["open"],
        in_progress=c["in_progress"],
        submitted=c["submitted"],
        overdue=c["overdue"],
        rejected=c["rejected"],
        closed=c["closed"],
        average_days_to_close=rounded(c["days_to_close"]),
    )

    where = sql.SQL("{} AND {}").format(base, _show(kind, now))
    await ctx.cur.execute(
        sql.SQL("SELECT count(*) AS n FROM {} WHERE {}").format(ACTIONS_FROM, where)
    )
    total = (await ctx.cur.fetchone())["n"]
    today, due = _today(now), _local("due_at")
    await ctx.cur.execute(
        sql.SQL(
            "SELECT f.action_id, f.number, f.title, f.location_name, f.audit_id, f.report_no,"
            " au.audit_date, f.status, f.assignee_names, f.priority, f.due_at, f.time_zone,"
            " f.pending_due_at,"
            " CASE WHEN f.due_at IS NULL THEN NULL"
            " WHEN f.status = 'closed' THEN nullif(greatest({closed} - {due}, 0), 0)"
            " ELSE nullif(greatest({today} - {due}, 0), 0) END AS delayed_by"
            " FROM {from_} WHERE {where}"
            " ORDER BY f.due_at NULLS LAST, f.number, f.action_id LIMIT {limit} OFFSET {offset}"
        ).format(
            closed=_local("closed_at"),
            due=due,
            today=today,
            from_=ACTIONS_FROM,
            where=where,
            limit=sql.Literal(params.size),
            offset=sql.Literal(params.offset),
        )
    )
    items = [
        ActionRow(
            action_id=r["action_id"],
            number=r["number"],
            title=r["title"],
            location_name=r["location_name"],
            audit_id=r["audit_id"],
            report_no=r["report_no"],
            audit_date=r["audit_date"],
            status=r["status"],
            assignees=list(r["assignee_names"] or []),
            priority=r["priority"],
            due_at=r["due_at"],
            time_zone=r["time_zone"],
            delayed_by=r["delayed_by"],
            requested_due_at=r["pending_due_at"],
        )
        for r in await ctx.cur.fetchall()
    ]
    pages = -(-total // params.size) if total else 0
    return ActionPlanOut(
        counts=counts, items=items, total=total, total_pages=pages, page=page, size=params.size
    )
