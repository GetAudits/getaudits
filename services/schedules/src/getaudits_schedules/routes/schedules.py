"""Schedule API (004 T6; FR-004-01 to 12; BR-004-01, 03; AC-004-01, 05, 09; plan A6 to A9).

The remote resolves picks (location tags, departments, user tags, responsible people) before it
saves and sends the resolved lists with names (plan A6). This service cannot read other
services' data (ADR-002), so it checks what it is sent against the access grant: every location
(with its company) and checklist must be in one capsule granting the action (plan A7), and
assigning anyone but the caller needs `others` (plan A8).
"""

from collections import Counter
from typing import Annotated, Any

from fastapi import APIRouter, Query
from getaudits_shared.activity import write_activity
from getaudits_shared.errors import ApiError
from getaudits_shared.ids import new_id
from getaudits_shared.pagination import Page, PageParams
from getaudits_shared.timeutil import validate_timezone

from getaudits_schedules import generate
from getaudits_schedules.access import (
    ARCHIVE,
    CREATE,
    EDIT,
    VIEW,
    Context,
    SchedulesContext,
    path_id,
)
from getaudits_schedules.recurrence import Rule, suggest_title
from getaudits_schedules.repo import schedules as repo
from getaudits_schedules.schemas import (
    ActivityOut,
    ImportIn,
    ImportOut,
    PreviewCount,
    PreviewOut,
    PreviewWindow,
    ScheduleIn,
    ScheduleOut,
)

router = APIRouter(prefix="/schedules", tags=["schedules"])
SIZES = (10, 15, 25, 50, 100)
MAX_IMPORT_OCCURRENCES = 100000  # one import, across its rows, in the 90-day horizon
STATUS = {"active": repo.ACTIVE, "archived": repo.ARCHIVED}
STATUS_NAME = {v: k for k, v in STATUS.items()}
LOGGED = (
    "title",
    "category",
    "description",
    "company_id",
    "location_ids",
    "checklist_ids",
    "assignee_ids",
    "assignee_mode",
    "responsible_only",
    "rule",
    "start_time",
    "duration_minutes",
    "lock_default",
    "late_minutes",
    "status",
)


def _page_params(page: int, size: int) -> PageParams:
    if size not in SIZES:
        raise ApiError(
            422, "invalid_size", f"Page size must be one of {', '.join(map(str, SIZES))}"
        )
    return PageParams(page=page, size=size)


def _assignee_ids(body: ScheduleIn) -> list[str]:
    ids = [p.id for p in body.resolved.assignees]
    for people in (body.resolved.assignees_by_location or {}).values():
        ids.extend(people)
    return list(dict.fromkeys(ids))


def _check(ctx: SchedulesContext, body: ScheduleIn, action: str) -> generate.Series:
    """Validate what was resolved and the caller's access; the series to generate from."""
    resolved = body.resolved
    if not resolved.locations or not resolved.checklists or not resolved.assignees:
        raise ApiError(
            422,
            "nothing_to_schedule",
            "Choose at least one location, one checklist and one assignee",
        )
    for place in resolved.locations:
        try:
            validate_timezone(place.time_zone)
        except ValueError as exc:
            raise ApiError(422, "invalid_time_zone", f"Unknown time zone for {place.name}") from exc
    ctx.require_covered(action, resolved.locations, resolved.checklists)
    other = [p.id for p in resolved.locations if p.company_id != body.company_id]
    if other:
        raise ApiError(
            422,
            "location_other_company",
            "Every location must belong to the schedule's company",
            {"locationIds": other},
        )
    people = {p.id for p in resolved.assignees}
    by_location = None
    if body.responsible_only:
        given = resolved.assignees_by_location or {}
        wanted = {p.id for p in resolved.locations}
        if set(given) - wanted or any(set(ids) - people for ids in given.values()):
            raise ApiError(
                422,
                "invalid_responsible",
                "Responsible people must be assignees of the schedule's locations",
            )
        by_location = {loc: tuple(dict.fromkeys(ids)) for loc, ids in given.items()}
    ctx.require_others(_assignee_ids(body))
    return generate.Series(
        rule=body.rule,
        start_time=body.start_time,
        duration_minutes=body.duration_minutes,
        mode=body.assignee_mode,
        locations=tuple(
            generate.Place(p.id, p.name, p.time_zone, p.company_id) for p in resolved.locations
        ),
        checklists=tuple(generate.Checklist(c.id, c.name) for c in resolved.checklists),
        assignee_ids=tuple(p.id for p in resolved.assignees),
        by_location=by_location,
    )


def _planned(series: generate.Series, ctx: SchedulesContext) -> list[generate.Occurrence]:
    occurrences = generate.plan(series, ctx.now)
    if not occurrences:
        raise ApiError(
            422, "no_occurrences", "This schedule would not create any occurrence in 90 days"
        )
    if len(occurrences) > generate.MAX_OCCURRENCES:
        raise ApiError(
            422,
            "too_many_occurrences",
            f"This schedule would create more than {generate.MAX_OCCURRENCES} occurrences in"
            " 90 days; split it into smaller schedules",
        )
    return occurrences


def _title(body: ScheduleIn) -> tuple[str, bool]:
    if body.title:
        return body.title, True
    names = [c.name for c in body.resolved.checklists]
    return suggest_title(body.rule, body.start_time, names), False


def _fields(body: ScheduleIn) -> dict[str, Any]:
    title, edited = _title(body)
    return {
        "company_id": body.company_id,
        "company_name": body.company_name,
        "title": title,
        "title_edited": edited,
        "category": body.category,
        "description": body.description,
        "location_picks": body.location_picks.model_dump(mode="json", by_alias=True),
        "checklist_picks": body.checklist_picks.model_dump(mode="json", by_alias=True),
        "assignee_picks": body.assignee_picks.model_dump(mode="json", by_alias=True),
        "assignee_mode": body.assignee_mode,
        "responsible_only": body.responsible_only,
        "rule": body.rule.model_dump(mode="json", by_alias=True, exclude_none=True),
        "start_time": body.start_time,
        "duration_minutes": body.duration_minutes,
        "due_soon_minutes": body.due_soon_minutes,
        "remind_before_start_minutes": body.remind_before_start_minutes,
        "remind_before_end_minutes": body.remind_before_end_minutes,
        "lock_default": body.lock_default,
        "late_minutes": body.late_minutes,
        "resolved": body.resolved.model_dump(mode="json", by_alias=True, exclude_none=True),
        "location_ids": [p.id for p in body.resolved.locations],
        "checklist_ids": [c.id for c in body.resolved.checklists],
        "assignee_ids": _assignee_ids(body),
    }


def _snapshot(row: dict[str, Any]) -> dict[str, Any]:
    out = {k: row[k] for k in LOGGED}
    out["start_time"] = row["start_time"].strftime("%H:%M")
    out["status"] = STATUS_NAME[row["status"]]
    return out


def _out(row: dict[str, Any], upcoming: int = 0) -> ScheduleOut:
    return ScheduleOut.model_validate(
        {
            **row,
            "rule": Rule.model_validate(row["rule"]),
            "start_time": row["start_time"].strftime("%H:%M"),
            "status": STATUS_NAME[row["status"]],
            "occurrence_count": upcoming,
        }
    )


async def log(ctx: SchedulesContext, action: str, before: dict | None, after: dict) -> None:
    await write_activity(
        ctx.cur,
        tenant_id=ctx.tenant_id,
        user_id=ctx.user_id,
        action=action,
        entity_type="schedule",
        entity_id=after["id"],
        before=_snapshot(before) if before else None,
        after=_snapshot(after),
        request_id=ctx.request_id,
        schema="schedules",
        user_name=ctx.user_name,
    )


async def _load(
    ctx: SchedulesContext, schedule_id: str, action: str, *, lock: bool = False
) -> dict[str, Any]:
    """The schedule if the caller may act on it: 404 when missing, 403 when out of scope."""
    sid = path_id(schedule_id)
    row = await repo.get(ctx.cur, sid, ctx.visible_sql(action), lock=lock)
    if row is not None:
        return row
    if not await repo.exists(ctx.cur, sid):
        raise ApiError(404, "not_found", "Schedule not found")
    ctx.require(action)
    raise ApiError(403, "out_of_scope", "This schedule is outside your access")


async def schedule_out(ctx: SchedulesContext, row: dict[str, Any]) -> ScheduleOut:
    counts = await repo.upcoming_counts(ctx.cur, [row["id"]], ctx.now)
    return _out(row, counts.get(row["id"], 0))


async def _write_occurrences(
    ctx: SchedulesContext, row: dict[str, Any], occurrences: list[generate.Occurrence]
) -> None:
    await generate.insert(
        ctx.cur,
        tenant_id=ctx.tenant_id,
        schedule_id=row["id"],
        company_name=row["company_name"],
        mode=row["assignee_mode"],
        locked=row["lock_default"],
        occurrences=occurrences,
    )


@router.post("/preview", response_model=PreviewOut, summary="What saving would create (FR-004-08)")
async def preview(ctx: Context, body: ScheduleIn) -> PreviewOut:
    series = _check(ctx, body, CREATE)
    occurrences = generate.plan(series, ctx.now)
    per = Counter((o.location.id, o.checklist.id) for o in occurrences)
    counts = [
        PreviewCount(
            location_id=p.id,
            location_name=p.name,
            checklist_id=c.id,
            checklist_name=c.name,
            count=per[(p.id, c.id)],
        )
        for p in series.locations
        for c in series.checklists
    ]
    first = [
        PreviewWindow(
            location_id=o.location.id,
            location_name=o.location.name,
            checklist_id=o.checklist.id,
            checklist_name=o.checklist.name,
            time_zone=o.location.time_zone,
            starts_at=o.starts_at,
            ends_at=o.ends_at,
        )
        for o in occurrences[:10]
    ]
    return PreviewOut(
        total=len(occurrences),
        counts=counts,
        first=first,
        suggested_title=_title(body.model_copy(update={"title": ""}))[0],
        horizon_until=generate.horizon(ctx.now),
    )


@router.post("", response_model=ScheduleOut, status_code=201, summary="Create a schedule")
async def create_schedule(ctx: Context, body: ScheduleIn) -> ScheduleOut:
    return await schedule_out(ctx, await save_new(ctx, body, CREATE, "create"))


async def save_new(
    ctx: SchedulesContext, body: ScheduleIn, action: str, logged: str
) -> dict[str, Any]:
    """Check, save and generate a new schedule (create, and the new half of a split)."""
    series = _check(ctx, body, action)
    return await _save(ctx, body, _planned(series, ctx), action, logged)


async def _save(
    ctx: SchedulesContext,
    body: ScheduleIn,
    occurrences: list[generate.Occurrence],
    action: str,
    logged: str,
) -> dict[str, Any]:
    row = {
        "id": new_id(),
        "tenant_id": ctx.tenant_id,
        **_fields(body),
        "horizon_until": generate.horizon(ctx.now),
        "created_by": ctx.user_id,
        "created_by_name": ctx.user_name,
        "updated_by": ctx.user_id,
    }
    await repo.insert(ctx.cur, row)
    await _write_occurrences(ctx, row, occurrences)
    saved = await repo.get(ctx.cur, row["id"], ctx.visible_sql(action))
    assert saved is not None  # noqa: S101  (just written in this transaction)
    await log(ctx, logged, None, saved)
    return saved


@router.post(
    "/import", response_model=ImportOut, status_code=201, summary="Import schedules (all or none)"
)
async def import_schedules(ctx: Context, body: ImportIn) -> ImportOut:
    """FR-004-26, AC-004-08, plan A12: every row is checked first; one bad row creates nothing
    and the error lists each bad row by its number (1 is the first data row)."""
    ctx.require(CREATE)
    planned: list[list[generate.Occurrence]] = []
    errors: list[dict[str, Any]] = []
    total = 0
    for number, row in enumerate(body.rows, start=1):
        try:
            occurrences = _planned(_check(ctx, row, CREATE), ctx)
        except ApiError as exc:
            errors.append({"row": number, "code": exc.code, "message": exc.message})
            continue
        planned.append(occurrences)
        total += len(occurrences)
    if errors:
        raise ApiError(
            422,
            "import_failed",
            f"{len(errors)} of {len(body.rows)} rows cannot be imported; nothing was created",
            {"rows": errors},
        )
    if total > MAX_IMPORT_OCCURRENCES:
        raise ApiError(
            422,
            "too_many_occurrences",
            f"This import would create more than {MAX_IMPORT_OCCURRENCES} occurrences in 90"
            " days; split it into smaller files",
        )
    ids = []
    for row, occurrences in zip(body.rows, planned, strict=True):
        ids.append((await _save(ctx, row, occurrences, CREATE, "import"))["id"])
    return ImportOut(created=len(ids), ids=ids)


@router.get("", response_model=Page[ScheduleOut], summary="List schedules")
async def list_schedules(
    ctx: Context,
    page: Annotated[int, Query(ge=1)] = 1,
    size: int = 25,
    search: Annotated[str | None, Query(max_length=200)] = None,
    company_id: Annotated[str | None, Query(alias="companyId", pattern="^[0-9a-f]{32}$")] = None,
    category: Annotated[str | None, Query(max_length=100)] = None,
    status: Annotated[str, Query(pattern="^(active|archived)$")] = "active",
) -> Page[ScheduleOut]:
    ctx.require(VIEW)
    params = _page_params(page, size)
    rows, total = await repo.page(
        ctx.cur,
        visible=ctx.visible_sql(VIEW),
        status=STATUS[status],
        search=search,
        company_id=company_id,
        category=category,
        limit=params.size,
        offset=params.offset,
    )
    counts = await repo.upcoming_counts(ctx.cur, [r["id"] for r in rows], ctx.now)
    return Page[ScheduleOut].build([_out(r, counts.get(r["id"], 0)) for r in rows], total, params)


@router.get("/{schedule_id}", response_model=ScheduleOut, summary="Get a schedule")
async def get_schedule(ctx: Context, schedule_id: str) -> ScheduleOut:
    return await schedule_out(ctx, await _load(ctx, schedule_id, VIEW))


async def check_editable(
    ctx: SchedulesContext, schedule_id: str, *, lock: bool = False
) -> dict[str, Any]:
    """The schedule if the caller may edit it now: 404, 403 or 409 `schedule_archived` first,
    so these answers come before any check of the new series."""
    before = await _load(ctx, schedule_id, EDIT, lock=lock)
    if before["status"] != repo.ACTIVE:
        raise ApiError(409, "schedule_archived", "Restore the schedule before editing it")
    return before


@router.put("/{schedule_id}", response_model=ScheduleOut, summary="Edit the series (plan A9)")
async def edit_schedule(ctx: Context, schedule_id: str, body: ScheduleIn) -> ScheduleOut:
    before = await check_editable(ctx, schedule_id, lock=True)
    series = _check(ctx, body, EDIT)
    occurrences = _planned(series, ctx)
    fields = _fields(body)
    fields.update(horizon_until=generate.horizon(ctx.now), updated_by=ctx.user_id)
    await repo.update(ctx.cur, before["id"], fields)
    await repo.drop_replaceable(ctx.cur, before["id"], ctx.now)
    after = await repo.get(ctx.cur, before["id"], ctx.visible_sql(EDIT))
    if after is None:
        # The new locations or assignees are outside what the caller may change.
        raise ApiError(403, "out_of_scope", "Locations or checklists are outside your access")
    await _write_occurrences(ctx, after, occurrences)
    await log(ctx, "edit", before, after)
    return await schedule_out(ctx, after)


@router.post("/{schedule_id}/archive", response_model=ScheduleOut, summary="Archive a schedule")
async def archive_schedule(ctx: Context, schedule_id: str) -> ScheduleOut:
    before = await _load(ctx, schedule_id, ARCHIVE, lock=True)
    if before["status"] == repo.ARCHIVED:
        raise ApiError(409, "already_archived", "This schedule is already archived")
    await repo.update(ctx.cur, before["id"], {"status": repo.ARCHIVED, "updated_by": ctx.user_id})
    await repo.set_future_archived(ctx.cur, before["id"], ctx.now, archived=True)
    after = await _load(ctx, schedule_id, ARCHIVE)
    await log(ctx, "archive", before, after)
    return await schedule_out(ctx, after)


@router.post("/{schedule_id}/restore", response_model=ScheduleOut, summary="Restore a schedule")
async def restore_schedule(ctx: Context, schedule_id: str) -> ScheduleOut:
    before = await _load(ctx, schedule_id, ARCHIVE, lock=True)
    if before["status"] == repo.ACTIVE:
        raise ApiError(409, "not_archived", "This schedule is not archived")
    await repo.update(
        ctx.cur,
        before["id"],
        {
            "status": repo.ACTIVE,
            "horizon_until": generate.horizon(ctx.now),
            "updated_by": ctx.user_id,
        },
    )
    await repo.set_future_archived(ctx.cur, before["id"], ctx.now, archived=False)
    after = await _load(ctx, schedule_id, ARCHIVE)
    body = ScheduleIn.model_validate({k: after[k] for k in ScheduleIn.model_fields})
    series = _check(ctx, body, ARCHIVE)
    await _write_occurrences(ctx, after, generate.plan(series, ctx.now))
    await log(ctx, "restore", before, after)
    return await schedule_out(ctx, after)


@router.get(
    "/{schedule_id}/activity", response_model=Page[ActivityOut], summary="Schedule activity log"
)
async def schedule_activity(
    ctx: Context,
    schedule_id: str,
    page: Annotated[int, Query(ge=1)] = 1,
    size: int = 25,
) -> Page[ActivityOut]:
    row = await _load(ctx, schedule_id, VIEW)
    params = _page_params(page, size)
    rows, total = await repo.activity_page(
        ctx.cur, "schedule", row["id"], params.size, params.offset
    )
    return Page[ActivityOut].build([ActivityOut.model_validate(r) for r in rows], total, params)
