"""Occurrences (004 T7 reads; T8 actions; FR-004-13 to 25; AC-004-03, 04, 06, 07; plan A2, A8).

List, calendar and summary share one set of filters (FR-004-20). Dates are local dates at each
occurrence's location. Without `others` a user sees only occurrences assigned to them.
"""

from datetime import date, time, timedelta
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query
from getaudits_shared.activity import write_activity
from getaudits_shared.errors import ApiError
from getaudits_shared.pagination import Page, PageParams
from getaudits_shared.timeutil import local_window

from getaudits_schedules import notices
from getaudits_schedules.access import (
    EDIT,
    LOCK,
    REASSIGN,
    SKIP,
    VIEW,
    Context,
    SchedulesContext,
    path_id,
)
from getaudits_schedules.recurrence import Rule
from getaudits_schedules.repo import occurrences as repo
from getaudits_schedules.repo import schedules as schedules_repo
from getaudits_schedules.repo.occurrences import Filters
from getaudits_schedules.routes.schedules import (
    SIZES,
    STATUS_NAME,
    log,
    save_new,
    schedule_out,
)
from getaudits_schedules.schemas import (
    ActivityOut,
    CalendarItem,
    CalendarOut,
    FilterOptionsOut,
    OccurrenceDetail,
    OccurrenceEditIn,
    OccurrenceOut,
    OccurrencePage,
    Person,
    ReassignIn,
    ScheduleBrief,
    ScheduleIn,
    ScheduleOut,
    SkipIn,
    SummaryGroup,
    SummaryOut,
)
from getaudits_schedules.status import ALL, SKIPPED, TO_DO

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
    names.update(row.get("assignee_names") or {})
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


@router.get("/filters", response_model=FilterOptionsOut, summary="Choices for the filters")
async def filter_options(ctx: Context) -> FilterOptionsOut:
    """FR-004-20: names come from the occurrences the caller can see, so a viewer without the
    platform's company, location or user permissions still gets working filters."""
    ctx.require(VIEW)
    options = await repo.filter_options(ctx.cur, ctx.occurrence_visible_sql(VIEW))
    return FilterOptionsOut.model_validate(options)


async def load(
    ctx: SchedulesContext, occurrence_id: str, action: str, *, lock: bool = False
) -> dict[str, Any]:
    """The occurrence if the caller may act on it: 404 when missing, 403 when out of scope."""
    oid = path_id(occurrence_id, "Occurrence")
    row = await repo.get(ctx.cur, oid, ctx.occurrence_visible_sql(action), ctx.now, lock=lock)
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


# Actions (004 T8; FR-004-14 to 17; plan A8, A10). Each one changes a stored to-do occurrence
# (to do, due soon or missed), writes the activity log and returns the occurrence.


def _snapshot(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "status": row["derived"],
        "startsAt": row["starts_at"].isoformat(),
        "endsAt": row["ends_at"].isoformat(),
        "checklistId": row["checklist_id"],
        "assigneeIds": list(row["assignee_ids"]),
        "locked": row["locked"],
        "skipReason": row["skip_reason"],
    }


async def _changed(
    ctx: SchedulesContext,
    before: dict[str, Any],
    action: str,
    logged: str,
    fields: dict[str, Any],
) -> OccurrenceDetail:
    try:
        await repo.update(ctx.cur, before["id"], fields)
    except repo.SlotTakenError as exc:
        raise ApiError(
            409,
            "slot_taken",
            "This schedule already has that checklist for that person on that day",
        ) from exc
    after = await load(ctx, before["id"], action)
    await write_activity(
        ctx.cur,
        tenant_id=ctx.tenant_id,
        user_id=ctx.user_id,
        action=logged,
        entity_type="occurrence",
        entity_id=before["id"],
        before=_snapshot(before),
        after=_snapshot(after),
        request_id=ctx.request_id,
        schema="schedules",
        user_name=ctx.user_name,
    )
    return detail(after)


def _to_do(row: dict[str, Any], code: str, message: str) -> None:
    if row["stored_status"] != TO_DO:
        raise ApiError(409, code, message)


def _people(ctx: SchedulesContext, row: dict[str, Any], people: list[Person]) -> dict[str, Any]:
    """Assignee fields for one occurrence; mode each holds exactly one person (its slot key)."""
    ids = list(dict.fromkeys(p.id for p in people))
    ctx.require_others(ids)
    if row["mode"] == "each" and len(ids) != 1:
        raise ApiError(422, "one_assignee", "Each person has their own occurrence: choose one")
    fields: dict[str, Any] = {
        "assignee_ids": ids,
        "assignee_names": {p.id: p.name for p in people},
    }
    if row["mode"] == "each":
        fields["assignee_key"] = ids[0]
    return fields


@router.put("/{occurrence_id}", response_model=OccurrenceDetail, summary="Edit this event")
async def edit_occurrence(
    ctx: Context, occurrence_id: str, body: OccurrenceEditIn
) -> OccurrenceDetail:
    """FR-004-14: date, window, checklist and assignees of one to-do occurrence."""
    row = await load(ctx, occurrence_id, EDIT, lock=True)
    _to_do(row, "not_editable", "Only an occurrence that has not started can be edited")
    starts, ends = local_window(body.date, body.start_time, body.duration_minutes, row["time_zone"])
    if ends <= ctx.now:
        raise ApiError(422, "window_in_past", "Choose a window that has not already ended")
    fields: dict[str, Any] = {"starts_at": starts, "ends_at": ends, "edited": True}
    if body.checklist_id is not None and body.checklist_id != row["checklist_id"]:
        named = {c["id"]: c["name"] for c in row["checklists"] or []}
        if body.checklist_id not in named:
            raise ApiError(422, "unknown_checklist", "Choose one of the schedule's checklists")
        fields |= {"checklist_id": body.checklist_id, "checklist_name": named[body.checklist_id]}
    if body.assignees is not None:
        fields |= _people(ctx, row, body.assignees)
    return await _changed(ctx, row, EDIT, "edit", fields)


@router.post("/{occurrence_id}/reassign", response_model=OccurrenceDetail, summary="Reassign")
async def reassign(ctx: Context, occurrence_id: str, body: ReassignIn) -> OccurrenceDetail:
    """FR-004-15. The occurrence counts as edited, so a series edit keeps it (plan A9)."""
    row = await load(ctx, occurrence_id, REASSIGN, lock=True)
    _to_do(row, "not_reassignable", "Only an occurrence that has not started can be reassigned")
    return await _changed(
        ctx, row, REASSIGN, "reassign", {**_people(ctx, row, body.assignees), "edited": True}
    )


@router.post("/{occurrence_id}/skip", response_model=OccurrenceDetail, summary="Skip with reason")
async def skip(ctx: Context, occurrence_id: str, body: SkipIn) -> OccurrenceDetail:
    """FR-004-16, AC-004-04: to do, due soon or missed only."""
    row = await load(ctx, occurrence_id, SKIP, lock=True)
    _to_do(row, "not_skippable", "Only an occurrence that has not started can be skipped")
    out = await _changed(
        ctx,
        row,
        SKIP,
        "skip",
        {
            "status": SKIPPED,
            "skip_reason": body.reason,
            "skipped_by": ctx.user_id,
            "skipped_by_name": ctx.user_name,
            "skipped_at": ctx.now,
        },
    )
    # 006 FR-006-34: notifications tell the assignees, in the same transaction as the skip.
    await notices.send_skipped(
        ctx.cur,
        {**row, "skip_reason": body.reason},
        by_user_id=ctx.user_id,
        by_user_name=ctx.user_name,
    )
    return out


async def _set_lock(ctx: SchedulesContext, occurrence_id: str, locked: bool) -> OccurrenceDetail:
    row = await load(ctx, occurrence_id, LOCK, lock=True)
    _to_do(row, "not_lockable", "Only an occurrence that has not started can be locked")
    return await _changed(ctx, row, LOCK, "lock" if locked else "unlock", {"locked": locked})


@router.post("/{occurrence_id}/lock", response_model=OccurrenceDetail, summary="Lock")
async def lock(ctx: Context, occurrence_id: str) -> OccurrenceDetail:
    """FR-004-17: its audit can then start only inside its window (BR-004-04)."""
    return await _set_lock(ctx, occurrence_id, True)


@router.post("/{occurrence_id}/unlock", response_model=OccurrenceDetail, summary="Unlock")
async def unlock(ctx: Context, occurrence_id: str) -> OccurrenceDetail:
    return await _set_lock(ctx, occurrence_id, False)


@router.post(
    "/{occurrence_id}/split",
    response_model=ScheduleOut,
    status_code=201,
    summary="Edit this and following events",
)
async def split(ctx: Context, occurrence_id: str, body: ScheduleIn) -> ScheduleOut:
    """Plan A10, AC-004-06: the old schedule ends the day before; a new one starts on it."""
    row = await load(ctx, occurrence_id, EDIT, lock=True)
    _to_do(row, "not_editable", "Only an occurrence that has not started can be edited")
    before = await schedules_repo.get(ctx.cur, row["schedule_id"], ctx.visible_sql(EDIT), lock=True)
    if before is None:
        raise ApiError(403, "out_of_scope", "This schedule is outside your access")
    if before["status"] != schedules_repo.ACTIVE:
        raise ApiError(409, "schedule_archived", "Restore the schedule before editing it")
    slot: date = row["slot_date"]
    old_rule = before["rule"]
    if slot <= date.fromisoformat(old_rule["start"]):
        raise ApiError(
            422,
            "use_edit_series",
            "This is the first occurrence: edit the whole series instead",
        )
    last = slot - timedelta(days=1)
    if old_rule.get("end") == "until" and date.fromisoformat(old_rule["until"]) < last:
        last = date.fromisoformat(old_rule["until"])
    ended = {k: v for k, v in old_rule.items() if k != "count"}
    ended |= {"end": "until", "until": last.isoformat()}
    ended = Rule.model_validate(ended).model_dump(mode="json", by_alias=True, exclude_none=True)
    await schedules_repo.update(ctx.cur, before["id"], {"rule": ended, "updated_by": ctx.user_id})
    await repo.drop_following(ctx.cur, before["id"], slot)
    starting = Rule.model_validate(
        {**body.rule.model_dump(mode="json", by_alias=True, exclude_none=True), "start": slot}
    )
    saved = await save_new(ctx, body.model_copy(update={"rule": starting}), EDIT, "create")
    after = await schedules_repo.get(ctx.cur, before["id"], ctx.visible_sql(EDIT))
    assert after is not None  # noqa: S101  (locked and updated in this transaction)
    await log(ctx, "split", before, after)
    return await schedule_out(ctx, saved)


@router.get(
    "/{occurrence_id}/activity", response_model=Page[ActivityOut], summary="Occurrence activity"
)
async def occurrence_activity(
    ctx: Context,
    occurrence_id: str,
    page: Annotated[int, Query(ge=1)] = 1,
    size: int = 25,
) -> Page[ActivityOut]:
    row = await load(ctx, occurrence_id, VIEW)
    if size not in SIZES:
        raise ApiError(
            422, "invalid_size", f"Page size must be one of {', '.join(map(str, SIZES))}"
        )
    params = PageParams(page=page, size=size)
    rows, total = await repo.activity_page(ctx.cur, row["id"], params.size, params.offset)
    return Page[ActivityOut].build([ActivityOut.model_validate(r) for r in rows], total, params)
