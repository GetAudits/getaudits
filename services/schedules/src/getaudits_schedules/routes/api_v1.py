"""Public API v1 schedules and occurrences (feature 011 T9; FR-011-22, 23; AC-011-07).

- `POST /v1/schedules`, `PUT /v1/schedules/{id}` and `POST /v1/schedules/{id}/archive` take the
  004 schedule shape with plain ids: locations, checklists and assignees. In the product the
  screen resolves those picks into names and time zones before it saves (004 plan A6); a key
  sends ids only, so this service resolves them itself, from the platform (locations with
  their company and time zone, active people) and from audits (published checklists with their
  departments and tags). Then the product's own checks and generation run: one company,
  valid time zones, the key's companies, locations and checklists, at most 90 days of
  occurrences. A create takes an `Idempotency-Key`. Needs `schedule:api:write`.
- `GET /v1/schedules`, `GET /v1/schedules/{id}` and `GET /v1/occurrences` (period, location,
  checklist, schedule, status; cursor paging) read. Needs `schedule:api:read`.

A key acts for the organisation, not for one person, so it is given the product's `others`
capability: it sees and assigns schedules for anyone in its companies and locations. "Only
responsible people" (assignees per location) stays in the product, where the screen picks them.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import date, datetime, time, timedelta
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse
from getaudits_shared.access_grant import GrantCapsule, GrantClaims
from getaudits_shared.db import tenant_transaction
from getaudits_shared.errors import ApiError
from getaudits_shared.internal import InternalCallError, InternalRefusal
from getaudits_shared.public_api import (
    Cursor,
    CursorPage,
    Idempotency,
    KeyGrant,
    PublicInput,
    PublicModel,
    idempotency_for,
)
from psycopg import sql
from pydantic import Field, StringConstraints, field_validator

from getaudits_schedules.access import (
    ARCHIVE,
    CREATE,
    EDIT,
    FEATURE,
    OTHERS,
    VIEW,
    SchedulesContext,
    path_id,
    request_id_of,
)
from getaudits_schedules.recurrence import Rule
from getaudits_schedules.repo import occurrences as occurrences_repo
from getaudits_schedules.repo import schedules as repo
from getaudits_schedules.repo.occurrences import Filters
from getaudits_schedules.routes import occurrences as product_occurrences
from getaudits_schedules.routes import schedules as product
from getaudits_schedules.schemas import (
    MAX_ASSIGNEES,
    MAX_CHECKLISTS,
    MAX_LOCATIONS,
    AssigneePicks,
    ChecklistPicks,
    LocationPicks,
    Minutes,
    Person,
    Resolved,
    ResolvedChecklist,
    ResolvedLocation,
    ScheduleIn,
    Status,
)
from getaudits_schedules.status import ALL

router = APIRouter(tags=["schedules"])
READ, WRITE = "schedule:api:read", "schedule:api:write"
# What a key's grant action allows, in the product's own actions (the key is given `others`).
PRODUCT_ACTIONS = {READ: (VIEW, OTHERS), WRITE: (VIEW, CREATE, EDIT, ARCHIVE, OTHERS)}
NOT_FOUND = "Schedule not found"
MAX_DAYS = 366
Id = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{32}$")]
Text = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]
Idem = Annotated[Idempotency, Depends(idempotency_for("schedules"))]


# Shapes


class ScheduleApiIn(PublicInput):
    title: Text = ""
    category: Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)] = ""
    description: Annotated[str, StringConstraints(max_length=2000)] = ""
    location_ids: Annotated[list[Id], Field(min_length=1, max_length=MAX_LOCATIONS)]
    checklist_ids: Annotated[list[Id], Field(min_length=1, max_length=MAX_CHECKLISTS)]
    assignee_ids: Annotated[list[Id], Field(min_length=1, max_length=MAX_ASSIGNEES)]
    assignee_mode: Literal["any", "each"]
    rule: Rule
    start_time: time
    duration_minutes: Annotated[int, Field(ge=15, le=10080)]
    due_soon_minutes: Minutes = 1440
    remind_before_start_minutes: Annotated[list[Minutes], Field(max_length=5)] = Field(
        default_factory=list
    )
    remind_before_end_minutes: Annotated[list[Minutes], Field(max_length=5)] = Field(
        default_factory=list
    )
    lock_default: bool = False
    late_minutes: Minutes = 0

    @field_validator("location_ids", "checklist_ids", "assignee_ids")
    @classmethod
    def _unique(cls, ids: list[str]) -> list[str]:
        return list(dict.fromkeys(ids))


class Named(PublicModel):
    id: str
    name: str


class PublicLocationRef(Named):
    time_zone: str


class PublicSchedule(PublicModel):
    id: str
    title: str
    category: str
    description: str
    company_id: str
    company_name: str
    locations: list[PublicLocationRef]
    checklists: list[Named]
    assignees: list[Named]
    assignee_mode: str
    rule: Rule
    start_time: str = Field(description="HH:MM, wall clock time in each location's time zone")
    duration_minutes: int
    due_soon_minutes: int
    remind_before_start_minutes: list[int]
    remind_before_end_minutes: list[int]
    lock_default: bool
    late_minutes: int
    status: Literal["active", "archived"]
    upcoming_occurrences: int
    created_by_name: str
    created_at: datetime
    updated_at: datetime


class PublicOccurrence(PublicModel):
    id: str
    schedule_id: str
    title: str
    company_id: str
    location_id: str
    location_name: str
    time_zone: str
    checklist_id: str
    checklist_name: str
    assignees: list[Named]
    mode: str
    starts_at: datetime
    ends_at: datetime
    status: Status
    locked: bool
    audit_id: str | None
    started_by_name: str | None
    started_at: datetime | None
    completed_at: datetime | None
    skip_reason: str | None
    skipped_at: datetime | None


# Access


def key_grant_as_product(grant: GrantClaims, action: str) -> GrantClaims:
    """The key's grant with the product's schedule actions in place of `action`, kept to the
    capsules that hold it; 403 when none does."""
    capsules = [c for c in grant.capsules if action in c.grants.get(FEATURE, ())]
    if not capsules:
        raise ApiError(403, "forbidden", "This API key does not have the permission for this")
    mapped = [
        GrantCapsule(**{**c.model_dump(), "grants": {FEATURE: list(PRODUCT_ACTIONS[action])}})
        for c in capsules
    ]
    return grant.model_copy(update={"capsules": mapped})


@asynccontextmanager
async def key_context(
    request: Request, grant: GrantClaims, action: str
) -> AsyncIterator[SchedulesContext]:
    product_grant = key_grant_as_product(grant, action)
    pool = request.app.state.pool
    if pool is None:
        raise ApiError(503, "no_database", "Database is not configured")
    async with tenant_transaction(pool, grant.tenant_id) as cur:
        yield SchedulesContext(
            product_grant, cur, request_id_of(request), request.app.state.clock()
        )


# Resolving ids (004 plan A6, done here for a key)


async def _call(transport: Any, service: str, op: str, tenant_id: str, **args: Any) -> Any:
    if transport is None:
        raise ApiError(503, f"{service}_unavailable", f"The {service} service cannot be reached")
    try:
        return await transport.call(op, tenant_id, **args)
    except InternalCallError as exc:
        raise ApiError(
            503, f"{service}_unavailable", f"The {service} service cannot be reached"
        ) from exc
    except InternalRefusal as exc:
        raise ApiError(
            503, f"{service}_unavailable", f"The {service} service refused the request"
        ) from exc


def _missing(code: str, message: str, wanted: list[str], found: set[str], field: str) -> None:
    missing = [i for i in wanted if i not in found]
    if missing:
        raise ApiError(422, code, message, {field: missing})


async def resolve(request: Request, tenant_id: str, body: ScheduleApiIn) -> ScheduleIn:
    """The product's schedule input for a key's ids, checked against the other services."""
    state = request.app.state
    places = await _call(
        state.platform, "platform", "locations", tenant_id, ids=body.location_ids, status="all"
    )
    active = {p["id"]: p for p in places["locations"] if p["active"]}
    _missing(
        "unknown_location", "Choose active locations", body.location_ids, set(active), "locationIds"
    )
    companies = {active[i]["companyId"] for i in body.location_ids}
    if len(companies) != 1:
        raise ApiError(
            422,
            "location_other_company",
            "Every location must belong to one company",
            {"locationIds": body.location_ids},
        )
    first = active[body.location_ids[0]]
    found = await _call(state.audits, "audits", "checklists", tenant_id, ids=body.checklist_ids)
    usable = {c["id"]: c for c in found if c["active"]}
    _missing(
        "unknown_checklist",
        "Choose published, active checklists",
        body.checklist_ids,
        set(usable),
        "checklistIds",
    )
    people = await _call(
        state.platform, "platform", "recipients", tenant_id, users=body.assignee_ids, roles=[]
    )
    named = {p["id"]: p["name"] for p in people}
    _missing(
        "unknown_assignee",
        "Assignees must be active people in this tenant",
        body.assignee_ids,
        set(named),
        "assigneeIds",
    )
    return ScheduleIn(
        company_id=first["companyId"],
        company_name=first["companyName"],
        title=body.title,
        category=body.category,
        description=body.description,
        location_picks=LocationPicks(location_ids=body.location_ids),
        checklist_picks=ChecklistPicks(checklist_ids=body.checklist_ids),
        assignee_picks=AssigneePicks(user_ids=body.assignee_ids),
        assignee_mode=body.assignee_mode,
        responsible_only=False,
        rule=body.rule,
        start_time=body.start_time,
        duration_minutes=body.duration_minutes,
        due_soon_minutes=body.due_soon_minutes,
        remind_before_start_minutes=body.remind_before_start_minutes,
        remind_before_end_minutes=body.remind_before_end_minutes,
        lock_default=body.lock_default,
        late_minutes=body.late_minutes,
        resolved=Resolved(
            locations=[
                ResolvedLocation(
                    id=i,
                    name=active[i]["name"],
                    time_zone=active[i]["timeZone"],
                    company_id=active[i]["companyId"],
                )
                for i in body.location_ids
            ],
            checklists=[
                ResolvedChecklist(
                    id=i,
                    name=usable[i]["name"],
                    department_ids=usable[i]["department_ids"],
                    tag_ids=usable[i]["tag_ids"],
                )
                for i in body.checklist_ids
            ],
            assignees=[Person(id=i, name=named[i]) for i in body.assignee_ids],
        ),
    )


# Output


def schedule_model(row: dict[str, Any], upcoming: int) -> PublicSchedule:
    resolved = row["resolved"]
    return PublicSchedule(
        id=row["id"],
        title=row["title"],
        category=row["category"],
        description=row["description"],
        company_id=row["company_id"],
        company_name=row["company_name"],
        locations=[
            PublicLocationRef(id=p["id"], name=p["name"], time_zone=p["timeZone"])
            for p in resolved.get("locations", [])
        ],
        checklists=[Named(id=c["id"], name=c["name"]) for c in resolved.get("checklists", [])],
        assignees=[Named(id=p["id"], name=p["name"]) for p in resolved.get("assignees", [])],
        assignee_mode=row["assignee_mode"],
        rule=Rule.model_validate(row["rule"]),
        start_time=row["start_time"].strftime("%H:%M"),
        duration_minutes=row["duration_minutes"],
        due_soon_minutes=row["due_soon_minutes"],
        remind_before_start_minutes=list(row["remind_before_start_minutes"]),
        remind_before_end_minutes=list(row["remind_before_end_minutes"]),
        lock_default=row["lock_default"],
        late_minutes=row["late_minutes"],
        status=product.STATUS_NAME[row["status"]],
        upcoming_occurrences=upcoming,
        created_by_name=row["created_by_name"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def schedule_json(row: dict[str, Any], upcoming: int) -> dict[str, Any]:
    return schedule_model(row, upcoming).model_dump(mode="json", by_alias=True)


async def _schedule_json(ctx: SchedulesContext, row: dict[str, Any]) -> dict[str, Any]:
    counts = await repo.upcoming_counts(ctx.cur, [row["id"]], ctx.now)
    return schedule_json(row, counts.get(row["id"], 0))


def occurrence_out(row: dict[str, Any]) -> PublicOccurrence:
    shown = product_occurrences._out(row)
    return PublicOccurrence(
        id=shown["id"],
        schedule_id=shown["schedule_id"],
        title=shown["title"],
        company_id=shown["company_id"],
        location_id=shown["location_id"],
        location_name=shown["location_name"],
        time_zone=shown["time_zone"],
        checklist_id=shown["checklist_id"],
        checklist_name=shown["checklist_name"],
        assignees=[Named(id=a["id"], name=a["name"]) for a in shown["assignees"]],
        mode=shown["mode"],
        starts_at=shown["starts_at"],
        ends_at=shown["ends_at"],
        status=shown["status"],
        locked=shown["locked"],
        audit_id=shown["audit_id"],
        started_by_name=shown["started_by_name"],
        started_at=shown["started_at"],
        completed_at=shown["completed_at"],
        skip_reason=shown["skip_reason"],
        skipped_at=shown["skipped_at"],
    )


# Writes


@router.post(
    "/schedules",
    response_model=PublicSchedule,
    response_model_by_alias=True,
    status_code=201,
    summary="Create a schedule and its occurrences for the next 90 days",
)
async def create_schedule(
    request: Request, grant: KeyGrant, idem: Idem, body: ScheduleApiIn
) -> JSONResponse:
    key_grant_as_product(grant, WRITE)  # 403 before any other service is asked
    # A replay, or a reused key, is answered before the ids are looked up again: the stored
    # answer stands even if a location has since closed or a service is down. The other
    # services are asked outside the write transaction, which checks the key again.
    async with key_context(request, grant, WRITE) as ctx:
        stored = await idem.begin(ctx.cur, ctx.now)
    if stored is not None:
        return stored.response()
    schedule = await resolve(request, grant.tenant_id, body)
    async with key_context(request, grant, WRITE) as ctx:
        stored = await idem.begin(ctx.cur, ctx.now)
        if stored is not None:
            return stored.response()
        row = await product.save_new(ctx, schedule, CREATE, "create")
        content = await _schedule_json(ctx, row)
        await idem.finish(ctx.cur, ctx.now, 201, content)
    return JSONResponse(status_code=201, content=content)


@router.put(
    "/schedules/{schedule_id}",
    response_model=PublicSchedule,
    response_model_by_alias=True,
    summary="Replace a schedule's series; to-do occurrences not yet started are planned again",
)
async def edit_schedule(
    request: Request, grant: KeyGrant, schedule_id: str, body: ScheduleApiIn
) -> JSONResponse:
    key_grant_as_product(grant, WRITE)
    path_id(schedule_id)
    # 404, 403 and 409 come before the ids are looked up (the product edit checks again).
    async with key_context(request, grant, WRITE) as ctx:
        await product.check_editable(ctx, schedule_id)
    schedule = await resolve(request, grant.tenant_id, body)
    async with key_context(request, grant, WRITE) as ctx:
        out = await product.edit_schedule(ctx, schedule_id, schedule)
        row = await repo.get(ctx.cur, out.id, ctx.visible_sql(VIEW))
        content = schedule_json(row, out.occurrence_count)
    return JSONResponse(status_code=200, content=content)


@router.post(
    "/schedules/{schedule_id}/archive",
    response_model=PublicSchedule,
    response_model_by_alias=True,
    summary="Archive a schedule; its future occurrences are archived with it",
)
async def archive_schedule(request: Request, grant: KeyGrant, schedule_id: str) -> JSONResponse:
    async with key_context(request, grant, WRITE) as ctx:
        out = await product.archive_schedule(ctx, schedule_id)
        row = await repo.get(ctx.cur, out.id, ctx.visible_sql(VIEW))
        content = schedule_json(row, out.occurrence_count)
    return JSONResponse(status_code=200, content=content)


# Reads


@router.get(
    "/schedules",
    response_model=CursorPage[PublicSchedule],
    response_model_by_alias=True,
    summary="Schedules in the key's scope, in id order",
)
async def list_schedules(
    request: Request,
    grant: KeyGrant,
    cursor: Cursor,
    status: Literal["active", "archived", "all"] = "active",
    company_id: Annotated[str | None, Query(alias="companyId", pattern="^[0-9a-f]{32}$")] = None,
    updated_since: Annotated[datetime | None, Query(alias="updatedSince")] = None,
) -> CursorPage[PublicSchedule]:
    async with key_context(request, grant, READ) as ctx:
        parts: list[sql.Composable] = [ctx.visible_sql(VIEW)]
        if status != "all":
            parts.append(sql.SQL("s.status = {}").format(sql.Literal(product.STATUS[status])))
        if company_id is not None:
            parts.append(sql.SQL("s.company_id = {}").format(sql.Literal(company_id)))
        if updated_since is not None:
            if updated_since.tzinfo is None:
                raise ApiError(422, "validation_error", "updatedSince needs a time zone offset")
            parts.append(sql.SQL("s.updated_at >= {}").format(sql.Literal(updated_since)))
        if cursor.after is not None:
            parts.append(sql.SQL("s.id > {}").format(sql.Literal(cursor.after[1])))
        await ctx.cur.execute(
            sql.SQL("SELECT {} FROM schedules.schedules s WHERE {} ORDER BY s.id LIMIT {}").format(
                sql.SQL(repo.COLUMNS), sql.SQL(" AND ").join(parts), sql.Literal(cursor.fetch)
            )
        )
        rows = await ctx.cur.fetchall()
        counts = await repo.upcoming_counts(ctx.cur, [r["id"] for r in rows], ctx.now)
    return CursorPage[PublicSchedule].build(
        rows,
        cursor,
        lambda r: schedule_model(r, counts.get(r["id"], 0)),
        lambda r: r["id"],
        lambda r: r["id"],
    )


@router.get(
    "/schedules/{schedule_id}",
    response_model=PublicSchedule,
    response_model_by_alias=True,
    summary="One schedule",
)
async def get_schedule(request: Request, grant: KeyGrant, schedule_id: str) -> JSONResponse:
    async with key_context(request, grant, READ) as ctx:
        row = await repo.get(ctx.cur, path_id(schedule_id), ctx.visible_sql(VIEW))
        if row is None:
            raise ApiError(404, "not_found", NOT_FOUND)
        content = await _schedule_json(ctx, row)
    return JSONResponse(content=content)


@router.get(
    "/occurrences",
    response_model=CursorPage[PublicOccurrence],
    response_model_by_alias=True,
    summary="Occurrences in a period, earliest first",
)
async def list_occurrences(
    request: Request,
    grant: KeyGrant,
    cursor: Cursor,
    date_from: Annotated[date | None, Query(alias="from")] = None,
    date_to: Annotated[date | None, Query(alias="to")] = None,
    location_id: Annotated[str | None, Query(alias="locationId", pattern="^[0-9a-f]{32}$")] = None,
    checklist_id: Annotated[
        str | None, Query(alias="checklistId", pattern="^[0-9a-f]{32}$")
    ] = None,
    schedule_id: Annotated[str | None, Query(alias="scheduleId", pattern="^[0-9a-f]{32}$")] = None,
    status: Annotated[list[Literal[ALL]] | None, Query()] = None,  # type: ignore[valid-type]
) -> CursorPage[PublicOccurrence]:
    async with key_context(request, grant, READ) as ctx:
        first = date_from or ctx.now.date()
        last = date_to or first + timedelta(days=product_occurrences.DEFAULT_DAYS)
        if last < first:
            raise ApiError(422, "invalid_range", "The end date is before the start date")
        if (last - first).days + 1 > MAX_DAYS:
            raise ApiError(422, "range_too_long", f"Choose a period of at most {MAX_DAYS} days")
        f = Filters(
            date_from=first,
            date_to=last,
            location_id=location_id,
            checklist_id=checklist_id,
            schedule_id=schedule_id,
            statuses=tuple(status or ()),
        )
        visible = ctx.occurrence_visible_sql(VIEW)
        if cursor.after is not None:
            starts, row_id = cursor.after
            try:
                starts_at = datetime.fromisoformat(starts)
            except ValueError:
                raise ApiError(400, "invalid_cursor", "The cursor is not valid") from None
            visible = sql.SQL("({} AND (o.starts_at, o.id) > ({}, {}))").format(
                visible, sql.Literal(starts_at), sql.Literal(row_id)
            )
        rows, _ = await occurrences_repo.page(
            ctx.cur,
            f,
            visible,
            ctx.now,
            sort="date",
            descending=False,
            limit=cursor.fetch,
            offset=0,
        )
    return CursorPage[PublicOccurrence].build(
        rows, cursor, occurrence_out, lambda r: r["starts_at"].isoformat(), lambda r: r["id"]
    )
