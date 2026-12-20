"""Public API v1 reporting (feature 011 T7; FR-011-14, 15; AC-011-07).

- `GET /v1/reporting/actions`: actions with number, title, status, priority, due date,
  location, checklist, audit, raised and closed times and days overdue, newest raised first,
  paged by cursor. The period and the company, location and checklist filters work as on the
  007 action plan (an action counts on its audit's date, or on the day it was raised when it
  has no audit; archived actions are left out); `status`, `priority` and `updatedSince` narrow
  further. Needs `action:api:read` (`reporting:read` or `actions:read`).
- `GET /v1/reporting/schedule-completion`: planned, completed on time, completed late, missed
  and skipped occurrences per location, per checklist or overall, and per day, week, month or
  the whole period, from the schedules service as the 007 schedule insights count them. Needs
  `analytics:api:read` (`reporting:read`).

The period defaults to the last 30 days ending today (UTC) and is at most 366 days, as on the
analytics pages. A key limited to companies or locations sees only figures there.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Query, Request
from getaudits_shared.access_grant import GrantCapsule, GrantClaims
from getaudits_shared.db import tenant_transaction
from getaudits_shared.errors import ApiError
from getaudits_shared.public_api import Cursor, CursorPage, KeyGrant, PublicModel
from psycopg import sql

from getaudits_analytics.filters import Filters, parse_filters
from getaudits_analytics.internal import call
from getaudits_analytics.routes.actions import ACTIONS_FROM, _local, _today, action_capsule_sql
from getaudits_analytics.routes.common import rate
from getaudits_analytics.routes.home import narrowed_scope

router = APIRouter(tags=["reporting"])
ACTIONS_FEATURE, ACTION_READ = "feat:actions", "action:api:read"
ANALYTICS_FEATURE, ANALYTICS_READ = "feat:analytics", "analytics:api:read"
MAX_VALUES = 20


class PublicActionRow(PublicModel):
    id: str
    number: str
    title: str | None
    status: str
    priority: str | None
    due_at: datetime | None
    time_zone: str | None
    company_id: str | None
    company_name: str | None
    location_id: str | None
    location_name: str | None
    checklist_id: str | None
    checklist_name: str | None
    audit_id: str | None
    report_no: str | None
    raised_at: datetime
    closed_at: datetime | None
    overdue_days: int
    updated_at: datetime


class CompletionRow(PublicModel):
    group_id: str | None
    group_name: str | None
    period_start: date | None
    planned: int
    completed_on_time: int
    completed_late: int
    missed: int
    skipped: int
    completion_rate: float


class CompletionOut(PublicModel):
    date_from: date
    date_to: date
    group_by: Literal["location", "checklist", "none"]
    period: Literal["day", "week", "month", "none"]
    rows: list[CompletionRow]


def capsules_for(grant: GrantClaims, feature: str, action: str) -> list[GrantCapsule]:
    found = [c for c in grant.capsules if action in c.grants.get(feature, ())]
    if not found:
        raise ApiError(403, "forbidden", "This API key does not have the permission for this")
    return found


def filters_from(
    request: Request,
    date_from: date | None,
    date_to: date | None,
    company_id: list[str] | None,
    location_id: list[str] | None,
    checklist_id: list[str] | None,
) -> Filters:
    """The 007 filter rules over the public parameter names."""
    query: dict[str, list[str]] = {
        "company": company_id or [],
        "location": location_id or [],
        "checklist": checklist_id or [],
    }
    if date_from is not None:
        query["from"] = [date_from.isoformat()]
    if date_to is not None:
        query["to"] = [date_to.isoformat()]
    today = request.app.state.clock().astimezone(UTC).date()
    return parse_filters(query, today)


def _texts(values: list[str] | None, name: str) -> list[str]:
    out = [v.strip().lower() for v in values or [] if v.strip()]
    if len(out) > MAX_VALUES or any(len(v) > 100 for v in out):
        raise ApiError(422, "validation_error", f"At most {MAX_VALUES} {name} values")
    return out


@router.get(
    "/reporting/actions",
    response_model=CursorPage[PublicActionRow],
    response_model_by_alias=True,
    summary="Actions in a period, newest raised first",
)
async def reporting_actions(
    request: Request,
    grant: KeyGrant,
    cursor: Cursor,
    date_from: Annotated[date | None, Query(alias="from")] = None,
    date_to: Annotated[date | None, Query(alias="to")] = None,
    company_id: Annotated[list[str] | None, Query(alias="companyId", max_length=200)] = None,
    location_id: Annotated[list[str] | None, Query(alias="locationId", max_length=200)] = None,
    checklist_id: Annotated[list[str] | None, Query(alias="checklistId", max_length=200)] = None,
    status: Annotated[list[str] | None, Query(max_length=MAX_VALUES)] = None,
    priority: Annotated[list[str] | None, Query(max_length=MAX_VALUES)] = None,
    updated_since: Annotated[datetime | None, Query(alias="updatedSince")] = None,
) -> CursorPage[PublicActionRow]:
    capsules = capsules_for(grant, ACTIONS_FEATURE, ACTION_READ)
    filters = filters_from(request, date_from, date_to, company_id, location_id, checklist_id)
    now = request.app.state.clock()
    parts: list[sql.Composable] = [
        sql.SQL("NOT f.archived"),
        sql.SQL("({})").format(sql.SQL(" OR ").join(action_capsule_sql(c) for c in capsules)),
        sql.SQL("coalesce(au.audit_date, {}) BETWEEN {} AND {}").format(
            _local("raised_at"), sql.Literal(filters.date_from), sql.Literal(filters.date_to)
        ),
    ]
    for column, ids in (
        ("company_id", filters.company_ids),
        ("location_id", filters.location_ids),
        ("checklist_id", filters.checklist_ids),
    ):
        if ids:
            parts.append(
                sql.SQL("f.{} = ANY({}::text[])").format(
                    sql.Identifier(column), sql.Literal(list(ids))
                )
            )
    statuses, priorities = _texts(status, "status"), _texts(priority, "priority")
    if statuses:
        parts.append(sql.SQL("lower(f.status) = ANY({}::text[])").format(sql.Literal(statuses)))
    if priorities:
        parts.append(sql.SQL("lower(f.priority) = ANY({}::text[])").format(sql.Literal(priorities)))
    if updated_since is not None:
        parts.append(sql.SQL("f.changed_at >= {}").format(sql.Literal(updated_since)))
    if cursor.after is not None:
        raised, row_id = cursor.after
        try:
            raised_at = datetime.fromisoformat(raised)
        except ValueError:
            raise ApiError(400, "invalid_cursor", "The cursor is not valid") from None
        parts.append(
            sql.SQL("(f.raised_at, f.action_id) < ({}, {})").format(
                sql.Literal(raised_at), sql.Literal(row_id)
            )
        )
    due, today = _local("due_at"), _today(now)
    query = sql.SQL(
        "SELECT f.action_id, f.number, f.title, f.status, f.priority, f.due_at, f.time_zone,"
        " f.company_id, f.company_name, f.location_id, f.location_name, f.checklist_id,"
        " f.checklist_name, f.audit_id, f.report_no, f.raised_at, f.closed_at, f.changed_at,"
        " CASE WHEN f.status <> 'closed' AND {due} < {today} THEN {today} - {due} ELSE 0 END"
        " AS overdue_days"
        " FROM {from_} WHERE {where} ORDER BY f.raised_at DESC, f.action_id DESC LIMIT {limit}"
    ).format(
        due=due,
        today=today,
        from_=ACTIONS_FROM,
        where=sql.SQL(" AND ").join(parts),
        limit=sql.Literal(cursor.fetch),
    )
    pool = request.app.state.pool
    if pool is None:
        raise ApiError(503, "no_database", "Database is not configured")
    async with tenant_transaction(pool, grant.tenant_id) as cur:
        await cur.execute(query)
        rows = await cur.fetchall()
    return CursorPage[PublicActionRow].build(rows, cursor, _action, _raised, _action_id)


def _action(row: dict[str, Any]) -> PublicActionRow:
    return PublicActionRow(
        id=row["action_id"],
        updated_at=row["changed_at"],
        **{
            k: row[k]
            for k in (
                "number",
                "title",
                "status",
                "priority",
                "due_at",
                "time_zone",
                "company_id",
                "company_name",
                "location_id",
                "location_name",
                "checklist_id",
                "checklist_name",
                "audit_id",
                "report_no",
                "raised_at",
                "closed_at",
                "overdue_days",
            )
        },
    )


def _raised(row: dict[str, Any]) -> str:
    return row["raised_at"].isoformat()


def _action_id(row: dict[str, Any]) -> str:
    return row["action_id"]


@router.get(
    "/reporting/schedule-completion",
    response_model=CompletionOut,
    response_model_by_alias=True,
    summary="Planned, on time, late, missed and skipped occurrences for a period",
)
async def schedule_completion(
    request: Request,
    grant: KeyGrant,
    date_from: Annotated[date | None, Query(alias="from")] = None,
    date_to: Annotated[date | None, Query(alias="to")] = None,
    group_by: Annotated[
        Literal["location", "checklist", "none"], Query(alias="groupBy")
    ] = "location",
    period: Literal["day", "week", "month", "none"] = "none",
    company_id: Annotated[list[str] | None, Query(alias="companyId", max_length=200)] = None,
    location_id: Annotated[list[str] | None, Query(alias="locationId", max_length=200)] = None,
    checklist_id: Annotated[list[str] | None, Query(alias="checklistId", max_length=200)] = None,
) -> CompletionOut:
    capsules = capsules_for(grant, ANALYTICS_FEATURE, ANALYTICS_READ)
    filters = filters_from(request, date_from, date_to, company_id, location_id, checklist_id)
    args: dict[str, Any] = {
        "from": filters.date_from.isoformat(),
        "to": filters.date_to.isoformat(),
        "scope": narrowed_scope(capsules, filters),
        "group_by": group_by,
        "bucket": period,
    }
    if filters.location_ids:
        args["location_ids"] = list(filters.location_ids)
    if filters.checklist_ids:
        args["checklist_ids"] = list(filters.checklist_ids)
    out = await call(
        request.app.state.schedules, "schedules", "occurrence_counts", grant.tenant_id, **args
    )
    rows = [
        CompletionRow(
            group_id=r["groupId"],
            group_name=r["groupName"],
            period_start=date.fromisoformat(r["bucket"]) if r["bucket"] else None,
            planned=r["planned"],
            completed_on_time=r["completedOnTime"],
            completed_late=r["completedLate"],
            missed=r["missed"],
            skipped=r["skipped"],
            completion_rate=rate(r["completedOnTime"] + r["completedLate"], r["planned"]),
        )
        for r in out["rows"]
    ]
    return CompletionOut(
        date_from=filters.date_from,
        date_to=filters.date_to,
        group_by=group_by,
        period=period,
        rows=rows,
    )
