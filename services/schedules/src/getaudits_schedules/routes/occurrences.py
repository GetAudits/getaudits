"""Occurrence reads (004 T7; FR-004-13, 19 to 25; AC-004-03, 07; plan A2, A8).

List, calendar and summary share one set of filters (FR-004-20). Dates are local dates at each
occurrence's location. Without `others` a user sees only occurrences assigned to them.
"""

from datetime import date, time, timedelta
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query
from getaudits_shared.errors import ApiError

from getaudits_schedules.access import VIEW, Context, SchedulesContext, path_id
from getaudits_schedules.recurrence import Rule
from getaudits_schedules.repo import occurrences as repo
from getaudits_schedules.repo.occurrences import Filters
from getaudits_schedules.routes.schedules import SIZES, STATUS_NAME
from getaudits_schedules.schemas import (
    CalendarItem,
    CalendarOut,
    OccurrenceDetail,
    OccurrenceOut,
    OccurrencePage,
    ScheduleBrief,
    SummaryGroup,
    SummaryOut,
)
from getaudits_schedules.status import ALL

router = APIRouter(prefix="/occurrences", tags=["occurrences"])
HexId = Annotated[str | None, Query(pattern="^[0-9a-f]{32}$")]
Text = Annotated[str | None, Query(max_length=200)]
DEFAULT_DAYS = 14
MAX_LIST_DAYS = 366
MAX_CALENDAR_DAYS = 62
CALENDAR_LIMIT = 5000


def _zero() -> dict[str, int]:
    return dict.fromkeys(ALL, 0)


def filters(
    ctx: Context,
    date_from: Annotated[date | None, Query(alias="from")] = None,
    date_to: Annotated[date | None, Query(alias="to")] = None,
    search: Text = None,
    title: Text = None,
    schedule_id: Annotated[HexId, Query(alias="scheduleId")] = None,
    company_id: Annotated[HexId, Query(alias="companyId")] = None,
    location_id: Annotated[HexId, Query(alias="locationId")] = None,
    department_id: Annotated[HexId, Query(alias="departmentId")] = None,
    category: Annotated[str | None, Query(max_length=100)] = None,
    frequency: Annotated[
        Literal["once", "daily", "weekly", "monthly", "yearly"] | None, Query()
    ] = None,
    checklist_id: Annotated[HexId, Query(alias="checklistId")] = None,
    assignee_id: Annotated[HexId, Query(alias="assigneeId")] = None,
    started_by: Annotated[HexId, Query(alias="startedBy")] = None,
    started: Annotated[Literal["yes", "no"] | None, Query()] = None,
    created_by: Annotated[HexId, Query(alias="createdBy")] = None,
    reason: Text = None,
    start_from: Annotated[time | None, Query(alias="startFrom")] = None,
    start_to: Annotated[time | None, Query(alias="startTo")] = None,
    status: Annotated[list[Literal[ALL]] | None, Query()] = None,  # type: ignore[valid-type]
) -> Filters:
    """FR-004-20. The default range is today and the next 14 days (UTC date)."""
    first = date_from or ctx.now.date()
    last = date_to or first + timedelta(days=DEFAULT_DAYS)
    if last < first:
        raise ApiError(422, "invalid_range", "The end date is before the start date")
    return Filters(
        date_from=first,
        date_to=last,
        search=search or None,
        title=title or None,
        schedule_id=schedule_id,
        company_id=company_id,
        location_id=location_id,
        department_id=department_id,
        category=category or None,
        frequency=frequency,
        checklist_id=checklist_id,
        assignee_id=assignee_id,
        started_by=started_by,
        started=None if started is None else started == "yes",
        created_by=created_by,
        reason=reason or None,
        start_from=start_from,
        start_to=start_to,
        statuses=tuple(status or ()),
    )


Picked = Annotated[Filters, Depends(filters)]


def _span(f: Filters, limit: int) -> None:
    if (f.date_to - f.date_from).days + 1 > limit:
        raise ApiError(422, "range_too_long", f"Choose a date range of at most {limit} days")


def _out(row: dict[str, Any]) -> dict[str, Any]:
    names = {p["id"]: p["name"] for p in row["people"] or []}
    rule = row["rule"]
    return {
        **row,
        "frequency": rule["kind"],
        "interval": rule.get("interval", 1),
        "assignees": [{"id": a, "name": names.get(a, "")} for a in row["assignee_ids"]],
        "status": row["derived"],
    }


@router.get("", response_model=OccurrencePage, summary="List occurrences with tab counts")
async def list_occurrences(
    ctx: Context,
    f: Picked,
    page: Annotated[int, Query(ge=1)] = 1,
    size: int = 25,
    sort: Annotated[Literal[tuple(repo.SORTS)], Query()] = "date",  # type: ignore[valid-type]
    direction: Annotated[Literal["asc", "desc"], Query()] = "asc",
) -> OccurrencePage:
    ctx.require(VIEW)
    if size not in SIZES:
        raise ApiError(
            422, "invalid_size", f"Page size must be one of {', '.join(map(str, SIZES))}"
        )
    _span(f, MAX_LIST_DAYS)
    visible = ctx.occurrence_visible_sql(VIEW)
    rows, total = await repo.page(
        ctx.cur,
        f,
        visible,
        ctx.now,
        sort=sort,
        descending=direction == "desc",
        limit=size,
        offset=(page - 1) * size,
    )
    counts = _zero() | await repo.counts(ctx.cur, f, visible, ctx.now)
    return OccurrencePage(
        items=[OccurrenceOut.model_validate(_out(r)) for r in rows],
        total=total,
        page=page,
        size=size,
        counts=counts,
    )


@router.get("/calendar", response_model=CalendarOut, summary="Occurrences for a calendar range")
async def calendar(ctx: Context, f: Picked) -> CalendarOut:
    """FR-004-22: at most 62 days, compact rows."""
    ctx.require(VIEW)
    _span(f, MAX_CALENDAR_DAYS)
    rows = await repo.calendar(
        ctx.cur, f, ctx.occurrence_visible_sql(VIEW), ctx.now, CALENDAR_LIMIT + 1
    )
    return CalendarOut(
        items=[
            CalendarItem.model_validate({**r, "status": r["derived"]})
            for r in rows[:CALENDAR_LIMIT]
        ],
        truncated=len(rows) > CALENDAR_LIMIT,
    )


@router.get("/summary", response_model=SummaryOut, summary="Counts by status per group")
async def summary(
    ctx: Context,
    f: Picked,
    group_by: Annotated[
        Literal["location", "checklist", "assignee"], Query(alias="groupBy")
    ] = "location",
) -> SummaryOut:
    """FR-004-23."""
    ctx.require(VIEW)
    _span(f, MAX_LIST_DAYS)
    rows = await repo.summary(ctx.cur, f, ctx.occurrence_visible_sql(VIEW), ctx.now, group_by)
    groups: dict[str, SummaryGroup] = {}
    for r in rows:
        g = groups.setdefault(
            r["id"], SummaryGroup(id=r["id"], name=r["name"], total=0, counts=_zero())
        )
        g.counts[r["derived"]] += r["n"]
        g.total += r["n"]
    return SummaryOut(group_by=group_by, groups=list(groups.values()))


async def load(ctx: SchedulesContext, occurrence_id: str, action: str) -> dict[str, Any]:
    """The occurrence if the caller may act on it: 404 when missing, 403 when out of scope."""
    oid = path_id(occurrence_id, "Occurrence")
    row = await repo.get(ctx.cur, oid, ctx.occurrence_visible_sql(action), ctx.now)
    if row is not None:
        return row
    if not await repo.exists(ctx.cur, oid):
        raise ApiError(404, "not_found", "Occurrence not found")
    ctx.require(action)
    raise ApiError(403, "out_of_scope", "This occurrence is outside your access")


def detail(row: dict[str, Any]) -> OccurrenceDetail:
    return OccurrenceDetail.model_validate(
        {
            **_out(row),
            "schedule": ScheduleBrief(
                id=row["schedule_id"],
                title=row["title"],
                status=STATUS_NAME[row["schedule_status"]],
                rule=Rule.model_validate(row["rule"]),
            ),
        }
    )


@router.get("/{occurrence_id}", response_model=OccurrenceDetail, summary="Get an occurrence")
async def get_occurrence(ctx: Context, occurrence_id: str) -> OccurrenceDetail:
    return detail(await load(ctx, occurrence_id, VIEW))
