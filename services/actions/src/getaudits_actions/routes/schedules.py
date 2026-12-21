"""Action schedules (009 T23; FR-009-29, FR-009-30; plan A14).

A schedule names an action configuration, one location (copied from the platform with its time
zone), optional assignees (names copied), an optional priority from the configuration, and a
pattern. The sweeper (`schedules_app`) raises its actions; these routes set schedules up and show
them as a list, a calendar of due dates (raised or to come) and a summary. Each person sees and
changes the schedules of the companies and locations their grant covers. Nothing is deleted:
schedules are archived and restored.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Query, Request
from getaudits_shared.errors import ApiError
from getaudits_shared.ids import new_id
from getaudits_shared.pagination import Page, PageParams
from psycopg import sql
from psycopg.types.json import Jsonb

from getaudits_actions.access import (
    SCHEDULE_ARCHIVE,
    SCHEDULE_CREATE,
    SCHEDULE_EDIT,
    SCHEDULE_VIEW,
    ActionsContext,
    Context,
    path_id,
)
from getaudits_actions.platform import Platform
from getaudits_actions.raising import STATUS_NAMES as ACTION_STATUS
from getaudits_actions.routes.common import ACTIVE, ARCHIVED, STATUS_CODES, STATUS_NAMES, like, log
from getaudits_actions.scheduling import Pattern, today_in
from getaudits_actions.schemas import (
    ActionScheduleIn,
    ActionScheduleOut,
    ScheduleAssignee,
    ScheduleCalendarOut,
    ScheduleConfigurationOut,
    ScheduleOccurrence,
    SchedulePriority,
    ScheduleSummaryOut,
    Settings,
)

router = APIRouter(prefix="/action-schedules", tags=["action schedules"])
ENTITY = "action_schedule"
MAX_CALENDAR_DAYS = 62
OPEN_STATUSES = (1, 2, 4)  # open, in progress, rejected (006 plan A7)


def scope_sql(ctx: ActionsContext, action: str, alias: str = "s") -> sql.Composable:
    """Schedules at companies and locations a capsule granting the verb covers."""
    capsules = ctx.capsules(action)
    if not capsules:
        return sql.SQL("FALSE")
    t = sql.Identifier(alias)
    ors: list[sql.Composable] = []
    for c in capsules:
        parts: list[sql.Composable] = []
        if c.entity_ids:
            parts.append(
                sql.SQL("{}.company_id::text = ANY({}::text[])").format(
                    t, sql.Literal(c.entity_ids)
                )
            )
        if c.location_ids:
            parts.append(
                sql.SQL("{}.location_id::text = ANY({}::text[])").format(
                    t, sql.Literal(c.location_ids)
                )
            )
        ors.append(
            sql.SQL("({})").format(sql.SQL(" AND ").join(parts)) if parts else sql.SQL("TRUE")
        )
    return sql.SQL("({})").format(sql.SQL(" OR ").join(ors))


SELECT = (
    "SELECT s.*, c.name AS configuration_name, c.action_type, c.payload AS configuration_payload,"
    " (SELECT count(*) FROM actions.schedule_runs r WHERE r.schedule_id = s.id"
    "  AND r.action_id IS NOT NULL) AS raised_count,"
    " (SELECT max(r.due_date) FROM actions.schedule_runs r WHERE r.schedule_id = s.id"
    "  AND r.action_id IS NOT NULL) AS last_raised_for"
    " FROM actions.action_schedules s"
    " JOIN actions.configurations c ON c.tenant_id = s.tenant_id AND c.id = s.configuration_id"
)


def _priority_label(row: dict[str, Any]) -> str | None:
    if not row["priority_id"]:
        return None
    settings = Settings.model_validate(row["configuration_payload"])
    return next((p.label for p in settings.priority_choices if p.id == row["priority_id"]), None)


def schedule_out(row: dict[str, Any], ctx: ActionsContext) -> ActionScheduleOut:
    pattern = Pattern.of(row)
    return ActionScheduleOut(
        id=row["id"],
        title=row["title"],
        description=row["description"],
        configuration_id=row["configuration_id"],
        configuration_name=row["configuration_name"],
        action_type=row["action_type"],
        company_id=row["company_id"],
        company_name=row["company_name"],
        location_id=row["location_id"],
        location_name=row["location_name"],
        time_zone=row["time_zone"],
        assignees=[ScheduleAssignee(id=a["user_id"], name=a["name"]) for a in row["assignees"]],
        priority_id=row["priority_id"],
        priority_label=_priority_label(row),
        frequency=row["frequency"],
        weekdays=list(pattern.weekdays),
        month_day=row["month_day"],
        start_date=row["start_date"],
        end_date=row["end_date"],
        lead_days=row["lead_days"],
        pattern=pattern.describe(),
        next_due=pattern.next_due(today_in(row["time_zone"], ctx.now))
        if row["status"] == ACTIVE
        else None,
        status=STATUS_NAMES[row["status"]],
        raised_count=row["raised_count"],
        last_raised_for=row["last_raised_for"],
        created_by_name=row["created_by_name"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def _snapshot(row: dict[str, Any]) -> dict[str, Any]:
    """What the activity log keeps of a schedule: its settings, not who saved it."""
    return {
        "title": row["title"],
        "description": row["description"],
        "configurationId": row["configuration_id"],
        "locationId": row["location_id"],
        "locationName": row["location_name"],
        "assignees": [a["name"] for a in row["assignees"]],
        "priorityId": row["priority_id"],
        "pattern": Pattern.of(row).describe(),
        "startDate": row["start_date"].isoformat(),
        "endDate": row["end_date"].isoformat() if row["end_date"] else None,
        "leadDays": row["lead_days"],
    }


async def _load(ctx: ActionsContext, schedule_id: str, action: str, *, lock: bool = False):
    query = sql.SQL("{select} WHERE s.id = %s AND {scope}{lock}").format(
        select=sql.SQL(SELECT),
        scope=scope_sql(ctx, action),
        lock=sql.SQL(" FOR UPDATE OF s" if lock else ""),
    )
    await ctx.cur.execute(query, (path_id(schedule_id, "Action schedule"),))
    row = await ctx.cur.fetchone()
    if row is None:
        raise ApiError(404, "not_found", "Action schedule not found")
    return row


async def _checked(
    ctx: ActionsContext, platform: Platform, body: ActionScheduleIn, action: str
) -> dict[str, Any]:
    """The values to store: the location, people and priority checked and their names copied."""
    await ctx.cur.execute(
        "SELECT id, status, payload FROM actions.configurations WHERE id = %s",
        (body.configuration_id,),
    )
    configuration = await ctx.cur.fetchone()
    if configuration is None or configuration["status"] != ACTIVE:
        raise ApiError(
            422,
            "unknown_configuration",
            "Choose an active action configuration",
            {"field": "configurationId"},
        )
    settings = Settings.model_validate(configuration["payload"])
    if body.priority_id is not None:
        known = {p.id for p in settings.priority_choices} if settings.use_priority else set()
        if body.priority_id not in known:
            raise ApiError(
                422,
                "unknown_priority",
                "Choose a priority of this action configuration",
                {"field": "priorityId"},
            )
    place = await platform.place(ctx.tenant_id, body.location_id)
    if place is None or not place["active"]:
        raise ApiError(
            422,
            "unknown_location",
            "This location is not active in this tenant",
            {"field": "locationId"},
        )
    ctx.require_covered(action, place["company_id"], place["location_id"], None, [])
    people = await platform.people(ctx.tenant_id, body.assignee_ids)
    missing = [u for u in body.assignee_ids if u not in people]
    if missing:
        raise ApiError(
            422,
            "unknown_assignee",
            "Assignees must be active people in this tenant",
            {"field": "assigneeIds", "userIds": missing},
        )
    return {
        "title": body.title,
        "description": body.description,
        "configuration_id": body.configuration_id,
        "company_id": place["company_id"],
        "company_name": place["company_name"],
        "location_id": place["location_id"],
        "location_name": place["location_name"],
        "time_zone": place["time_zone"],
        "assignees": Jsonb([{"user_id": u, "name": people[u]["name"]} for u in body.assignee_ids]),
        "priority_id": body.priority_id,
        "frequency": body.frequency,
        "weekdays": body.weekdays,
        "month_day": body.month_day,
        "start_date": body.start_date,
        "end_date": body.end_date,
        "lead_days": body.lead_days,
    }


def platform_of(request: Request) -> Platform:
    return Platform(request.app.state.platform)


@router.get("", response_model=Page[ActionScheduleOut], summary="List action schedules")
async def list_schedules(
    ctx: Context,
    status: Literal["active", "archived"] = "active",
    search: Annotated[str, Query(max_length=100)] = "",
    location_id: Annotated[str | None, Query(alias="locationId")] = None,
    frequency: Literal["daily", "weekly", "monthly"] | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 25,
) -> Page[ActionScheduleOut]:
    ctx.require(SCHEDULE_VIEW)
    params = PageParams(page=page, size=size)
    where = sql.SQL("s.status = {} AND {}").format(
        sql.Literal(STATUS_CODES[status]), scope_sql(ctx, SCHEDULE_VIEW)
    )
    args: list[Any] = []
    if search.strip():
        # A parameter, not a literal: the wildcards would read as placeholders.
        where = sql.SQL("{} AND (s.title ILIKE %s OR s.location_name ILIKE %s)").format(where)
        args += [f"%{like(search.strip())}%"] * 2
    if location_id:
        where = sql.SQL("{} AND s.location_id = {}").format(
            where, sql.Literal(path_id(location_id, "Location"))
        )
    if frequency:
        where = sql.SQL("{} AND s.frequency = {}").format(where, sql.Literal(frequency))
    await ctx.cur.execute(
        sql.SQL("SELECT count(*) AS n FROM actions.action_schedules s WHERE {}").format(where),
        args,
    )
    total = (await ctx.cur.fetchone())["n"]
    await ctx.cur.execute(
        sql.SQL("{select} WHERE {where} ORDER BY lower(s.title), s.id LIMIT %s OFFSET %s").format(
            select=sql.SQL(SELECT),
            where=where,
        ),
        (*args, params.size, params.offset),
    )
    rows = await ctx.cur.fetchall()
    return Page[ActionScheduleOut].build([schedule_out(r, ctx) for r in rows], total, params)


@router.get("/summary", response_model=ScheduleSummaryOut, summary="Counts for the summary view")
async def summary(ctx: Context) -> ScheduleSummaryOut:
    ctx.require(SCHEDULE_VIEW)
    scope = scope_sql(ctx, SCHEDULE_VIEW)
    await ctx.cur.execute(
        sql.SQL("SELECT * FROM actions.action_schedules s WHERE {}").format(scope)
    )
    rows = await ctx.cur.fetchall()
    active = [r for r in rows if r["status"] == ACTIVE]
    soon = 0
    for r in active:
        today = today_in(r["time_zone"], ctx.now)
        soon += sum(1 for _ in Pattern.of(r).due_dates(today, today + timedelta(days=6)))
    await ctx.cur.execute(
        sql.SQL(
            "SELECT count(*) FILTER (WHERE a.raised_at >= %s - interval '30 days') AS recent,"
            " count(*) FILTER (WHERE a.status = ANY(%s) AND NOT a.archived) AS open,"
            " count(*) FILTER (WHERE a.status = ANY(%s) AND NOT a.archived"
            "  AND a.due_at IS NOT NULL AND a.due_at < %s) AS overdue"
            " FROM actions.actions a JOIN actions.action_schedules s"
            " ON s.tenant_id = a.tenant_id AND s.id = a.schedule_id WHERE {}"
        ).format(scope),
        (ctx.now, list(OPEN_STATUSES), list(OPEN_STATUSES), ctx.now),
    )
    counts = await ctx.cur.fetchone()
    return ScheduleSummaryOut(
        active=len(active),
        archived=len(rows) - len(active),
        daily=sum(1 for r in active if r["frequency"] == "daily"),
        weekly=sum(1 for r in active if r["frequency"] == "weekly"),
        monthly=sum(1 for r in active if r["frequency"] == "monthly"),
        due_next_7_days=soon,
        raised_last_30_days=counts["recent"],
        open_from_schedules=counts["open"],
        overdue_from_schedules=counts["overdue"],
    )


@router.get(
    "/calendar",
    response_model=ScheduleCalendarOut,
    summary="Due dates in a period: raised ones with their action, and those to come",
)
async def schedule_calendar(
    ctx: Context,
    from_date: Annotated[date, Query(alias="from")],
    to_date: Annotated[date, Query(alias="to")],
    location_id: Annotated[str | None, Query(alias="locationId")] = None,
) -> ScheduleCalendarOut:
    ctx.require(SCHEDULE_VIEW)
    if to_date < from_date or (to_date - from_date).days >= MAX_CALENDAR_DAYS:
        raise ApiError(
            422,
            "invalid_period",
            f"Choose a period of 1 to {MAX_CALENDAR_DAYS} days",
            {"field": "to"},
        )
    where = scope_sql(ctx, SCHEDULE_VIEW)
    if location_id:
        where = sql.SQL("{} AND s.location_id = {}").format(
            where, sql.Literal(path_id(location_id, "Location"))
        )
    await ctx.cur.execute(
        sql.SQL("SELECT * FROM actions.action_schedules s WHERE {}").format(where)
    )
    schedules = {r["id"]: r for r in await ctx.cur.fetchall()}
    await ctx.cur.execute(
        sql.SQL(
            "SELECT r.schedule_id, r.due_date, r.action_id, r.skipped, a.number, a.status"
            " FROM actions.schedule_runs r JOIN actions.action_schedules s"
            " ON s.tenant_id = r.tenant_id AND s.id = r.schedule_id"
            " LEFT JOIN actions.actions a ON a.tenant_id = r.tenant_id AND a.id = r.action_id"
            " WHERE r.due_date BETWEEN %s AND %s AND {}"
        ).format(where),
        (from_date, to_date),
    )
    items: dict[tuple[str, date], ScheduleOccurrence] = {}
    for run in await ctx.cur.fetchall():
        s = schedules[run["schedule_id"]]
        items[(s["id"], run["due_date"])] = ScheduleOccurrence(
            schedule_id=s["id"],
            title=s["title"],
            location_name=s["location_name"],
            due_date=run["due_date"],
            action_id=run["action_id"],
            action_number=run["number"],
            action_status=ACTION_STATUS.get(run["status"]) if run["status"] else None,
            skipped=run["skipped"],
        )
    for s in schedules.values():
        if s["status"] != ACTIVE:
            continue
        today = today_in(s["time_zone"], ctx.now)
        for day in Pattern.of(s).due_dates(max(from_date, today), to_date):
            items.setdefault(
                (s["id"], day),
                ScheduleOccurrence(
                    schedule_id=s["id"],
                    title=s["title"],
                    location_name=s["location_name"],
                    due_date=day,
                ),
            )
    ordered = sorted(items.values(), key=lambda o: (o.due_date, o.title.lower(), o.schedule_id))
    return ScheduleCalendarOut(from_date=from_date, to_date=to_date, items=ordered)


@router.get(
    "/configurations",
    response_model=list[ScheduleConfigurationOut],
    summary="Active action configurations to choose in the schedule editor",
)
async def schedule_configurations(ctx: Context) -> list[ScheduleConfigurationOut]:
    if not (ctx.capsules(SCHEDULE_CREATE) or ctx.capsules(SCHEDULE_EDIT)):
        ctx.require(SCHEDULE_CREATE)
    await ctx.cur.execute(
        "SELECT id, name, action_type, payload FROM actions.configurations"
        " WHERE status = %s ORDER BY lower(name), id",
        (ACTIVE,),
    )
    out = []
    for row in await ctx.cur.fetchall():
        settings = Settings.model_validate(row["payload"])
        choices = settings.priority_choices if settings.use_priority else []
        out.append(
            ScheduleConfigurationOut(
                id=row["id"],
                name=row["name"],
                action_type=row["action_type"],
                priorities=[
                    SchedulePriority(id=p.id, label=p.label, is_default=p.is_default)
                    for p in choices
                ],
            )
        )
    return out


@router.get("/{schedule_id}", response_model=ActionScheduleOut, summary="One action schedule")
async def get_schedule(ctx: Context, schedule_id: str) -> ActionScheduleOut:
    ctx.require(SCHEDULE_VIEW)
    return schedule_out(await _load(ctx, schedule_id, SCHEDULE_VIEW), ctx)


@router.post(
    "", response_model=ActionScheduleOut, status_code=201, summary="Add an action schedule"
)
async def create_schedule(
    ctx: Context, body: ActionScheduleIn, request: Request
) -> ActionScheduleOut:
    ctx.require(SCHEDULE_CREATE)
    values = await _checked(ctx, platform_of(request), body, SCHEDULE_CREATE)
    schedule_id = new_id()
    columns = ["tenant_id", "id", "created_by", "created_by_name", *values]
    await ctx.cur.execute(
        sql.SQL("INSERT INTO actions.action_schedules ({}) VALUES ({})").format(
            sql.SQL(", ").join(map(sql.Identifier, columns)),
            sql.SQL(", ").join(sql.Placeholder() * len(columns)),
        ),
        (ctx.tenant_id, schedule_id, ctx.user_id, ctx.user_name, *values.values()),
    )
    # Read back under the scope that allowed the write, not view (CodeAnt on #420).
    row = await _load(ctx, schedule_id, SCHEDULE_CREATE)
    await log(ctx, "create", ENTITY, schedule_id, _snapshot(row))
    return schedule_out(row, ctx)


@router.put("/{schedule_id}", response_model=ActionScheduleOut, summary="Change an action schedule")
async def update_schedule(
    ctx: Context, schedule_id: str, body: ActionScheduleIn, request: Request
) -> ActionScheduleOut:
    ctx.require(SCHEDULE_EDIT)
    before = await _load(ctx, schedule_id, SCHEDULE_EDIT, lock=True)
    if before["status"] != ACTIVE:
        raise ApiError(409, "archived", "Restore the schedule before changing it")
    values = await _checked(ctx, platform_of(request), body, SCHEDULE_EDIT)
    await ctx.cur.execute(
        sql.SQL(
            "UPDATE actions.action_schedules SET {}, revision = revision + 1, updated_at = %s"
            " WHERE id = %s"
        ).format(
            sql.SQL(", ").join(
                sql.SQL("{} = {}").format(sql.Identifier(k), sql.Placeholder()) for k in values
            )
        ),
        (*values.values(), ctx.now, before["id"]),
    )
    row = await _load(ctx, schedule_id, SCHEDULE_EDIT)
    after = _snapshot(row)
    old = _snapshot(before)
    if after != old:
        await log(ctx, "update", ENTITY, before["id"], after, old)
    return schedule_out(row, ctx)


async def _set_status(ctx: ActionsContext, schedule_id: str, status: int) -> ActionScheduleOut:
    ctx.require(SCHEDULE_ARCHIVE)
    row = await _load(ctx, schedule_id, SCHEDULE_ARCHIVE, lock=True)
    if row["status"] != status:
        await ctx.cur.execute(
            "UPDATE actions.action_schedules SET status = %s, revision = revision + 1,"
            " updated_at = %s WHERE id = %s",
            (status, ctx.now, row["id"]),
        )
        await log(
            ctx,
            "archive" if status == ARCHIVED else "restore",
            ENTITY,
            row["id"],
            {"status": STATUS_NAMES[status]},
            {"status": STATUS_NAMES[row["status"]]},
        )
    return schedule_out(await _load(ctx, schedule_id, SCHEDULE_ARCHIVE), ctx)


@router.post(
    "/{schedule_id}/archive",
    response_model=ActionScheduleOut,
    summary="Archive: no more actions are raised; those raised stay",
)
async def archive_schedule(ctx: Context, schedule_id: str) -> ActionScheduleOut:
    return await _set_status(ctx, schedule_id, ARCHIVED)


@router.post(
    "/{schedule_id}/restore",
    response_model=ActionScheduleOut,
    summary="Restore: actions are raised again from the next due date",
)
async def restore_schedule(ctx: Context, schedule_id: str) -> ActionScheduleOut:
    return await _set_status(ctx, schedule_id, ACTIVE)
