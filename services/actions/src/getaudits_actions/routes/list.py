"""The actions list, overview counts, filter options and CSV export (006 T10; FR-006-16, 30;
AC-006-11; plan A23).

Every endpoint shows only actions the caller may see (`visible_sql`): in scope, and, without
`others`, only those assigned to them or raised by them. The list, the overview and the export
share one set of filters, so the counts match the rows and the export holds exactly the rows
the list shows. Overdue is not stored: an open, in progress or rejected action past its due
time (FR-006-08). Times in the export are local to each action's location.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from typing import Annotated, Any, Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Query, Response
from getaudits_shared.csvexport import MAX_ROWS, csv_text
from getaudits_shared.errors import ApiError
from getaudits_shared.pagination import Page, PageParams
from psycopg import sql

from getaudits_actions.access import VIEW, ActionsContext, Context
from getaudits_actions.raising import CLOSED, IN_PROGRESS, OPEN, REJECTED, STATUS_NAMES, SUBMITTED
from getaudits_actions.routes.actions import action_out, assignees_of, is_overdue
from getaudits_actions.routes.common import like
from getaudits_actions.schemas import ActionOut, FilterOptionsOut, Option, OverviewOut

router = APIRouter(tags=["actions"])

STATUS_CODES = {name: code for code, name in STATUS_NAMES.items()}
StatusFilter = Literal["open", "in_progress", "submitted", "rejected", "closed", "overdue"]
OVERDUE = "(a.status IN (1, 2, 4) AND a.due_at IS NOT NULL AND a.due_at < {now})"
SORTS = {
    "number": "a.number",
    "title": "lower(a.title)",
    "raisedAt": "a.raised_at",
    "dueAt": "a.due_at",
    "status": "a.status",
    "priority": "lower(a.priority_label)",
    "locationName": "lower(a.location_name)",
    "checklistName": "lower(a.checklist_name)",
    "closedAt": "a.closed_at",
    "updatedAt": "a.updated_at",
}
Ids = Annotated[list[str] | None, Query()]


@dataclass(frozen=True)
class ActionFilters:
    """The list's filters (FR-006-16), shared by the list, overview and export (FR-006-30)."""

    search: str | None
    archived: bool
    number: str | None
    report_no: str | None
    action_type: list[str] | None
    source: list[str] | None
    company_id: list[str] | None
    checklist_id: list[str] | None
    question_id: list[str] | None
    location_id: list[str] | None
    department_id: list[str] | None
    assignee_id: list[str] | None
    priority: list[str] | None
    status: list[str] | None
    created_from: datetime | None
    created_to: datetime | None
    audit_date_from: date | None
    audit_date_to: date | None
    due_from: datetime | None
    due_to: datetime | None
    closed_from: datetime | None
    closed_to: datetime | None
    repeat: str
    assignment: str


def action_filters(
    search: Annotated[str | None, Query(max_length=200)] = None,
    archived: bool = False,
    number: Annotated[str | None, Query(max_length=20)] = None,
    report_no: Annotated[str | None, Query(alias="reportNo", max_length=50)] = None,
    action_type: Annotated[list[str] | None, Query(alias="actionType")] = None,
    source: Annotated[
        list[Literal["audit", "ad_hoc", "automatic", "schedule"]] | None, Query()
    ] = None,
    company_id: Annotated[list[str] | None, Query(alias="companyId")] = None,
    checklist_id: Annotated[list[str] | None, Query(alias="checklistId")] = None,
    question_id: Annotated[list[str] | None, Query(alias="questionId")] = None,
    location_id: Annotated[list[str] | None, Query(alias="locationId")] = None,
    department_id: Annotated[list[str] | None, Query(alias="departmentId")] = None,
    assignee_id: Annotated[list[str] | None, Query(alias="assigneeId")] = None,
    priority: Annotated[list[str] | None, Query()] = None,
    status: Annotated[list[StatusFilter] | None, Query()] = None,
    created_from: Annotated[datetime | None, Query(alias="createdFrom")] = None,
    created_to: Annotated[datetime | None, Query(alias="createdTo")] = None,
    audit_date_from: Annotated[date | None, Query(alias="auditDateFrom")] = None,
    audit_date_to: Annotated[date | None, Query(alias="auditDateTo")] = None,
    due_from: Annotated[datetime | None, Query(alias="dueFrom")] = None,
    due_to: Annotated[datetime | None, Query(alias="dueTo")] = None,
    closed_from: Annotated[datetime | None, Query(alias="closedFrom")] = None,
    closed_to: Annotated[datetime | None, Query(alias="closedTo")] = None,
    repeat: Literal["all", "repeats"] = "all",
    assignment: Literal["all", "mine", "raised"] = "all",
) -> ActionFilters:
    for start, end in (
        (created_from, created_to),
        (audit_date_from, audit_date_to),
        (due_from, due_to),
        (closed_from, closed_to),
    ):
        if start and end and end < start:
            raise ApiError(422, "invalid_range", "The end is before the start")
    return ActionFilters(
        search,
        archived,
        number,
        report_no,
        action_type,
        source,
        company_id,
        checklist_id,
        question_id,
        location_id,
        department_id,
        assignee_id,
        priority,
        status,
        created_from,
        created_to,
        audit_date_from,
        audit_date_to,
        due_from,
        due_to,
        closed_from,
        closed_to,
        repeat,
        assignment,
    )


Filters = Annotated[ActionFilters, Depends(action_filters)]


def filter_sql(
    ctx: ActionsContext, f: ActionFilters, *, with_status: bool = True
) -> sql.Composable:
    """The WHERE condition for the actions the caller may see. Values are literals, so the
    query runs without parameters and a `%` in a search is never read as one."""
    lit = sql.Literal
    where: list[sql.Composable] = [
        ctx.visible_sql(VIEW, "a"),
        sql.SQL("a.archived = {}").format(lit(f.archived)),
    ]

    def add(clause: str, value: Any) -> None:
        where.append(sql.SQL(clause).format(lit(value)))

    for column, values in (
        ("company_id", f.company_id),
        ("checklist_id", f.checklist_id),
        ("location_id", f.location_id),
        ("question_id", f.question_id),
    ):
        if values:
            add(f"a.{column}::text = ANY({{}}::text[])", values)
    if f.action_type:
        add("a.action_type = ANY({}::text[])", f.action_type)
    if f.source:
        add("a.source = ANY({}::text[])", f.source)
    if f.priority:
        add("a.priority_label = ANY({}::text[])", f.priority)
    if f.department_id:
        add("a.department_ids && {}::text[]", f.department_id)
    if f.assignee_id:
        add(
            "EXISTS (SELECT 1 FROM actions.action_assignees aa WHERE aa.action_id = a.id"
            " AND aa.removed_at IS NULL"
            " AND (aa.user_id::text = ANY({0}::text[]) OR aa.email = ANY({0}::text[])))",
            f.assignee_id,
        )
    if f.number and f.number.strip():
        add("a.number ILIKE {}", f"%{like(f.number.strip())}%")
    if f.report_no and f.report_no.strip():
        add("a.report_no ILIKE {}", f"%{like(f.report_no.strip())}%")
    for clause, value in (
        ("a.raised_at >= {}", f.created_from),
        ("a.raised_at <= {}", f.created_to),
        ("a.audit_date >= {}", f.audit_date_from),
        ("a.audit_date <= {}", f.audit_date_to),
        ("a.due_at >= {}", f.due_from),
        ("a.due_at <= {}", f.due_to),
        ("a.closed_at >= {}", f.closed_from),
        ("a.closed_at <= {}", f.closed_to),
    ):
        if value is not None:
            add(clause, value)
    if f.repeat == "repeats":
        where.append(sql.SQL("a.repeat_of IS NOT NULL"))
    me = lit(ctx.user_id)
    if f.assignment == "mine":
        where.append(
            sql.SQL(
                "EXISTS (SELECT 1 FROM actions.action_assignees aa WHERE aa.action_id = a.id"
                " AND aa.removed_at IS NULL AND aa.user_id = {})"
            ).format(me)
        )
    elif f.assignment == "raised":
        where.append(sql.SQL("a.raised_by = {}").format(me))
    if f.search and f.search.strip():
        q = lit(f"%{like(f.search.strip())}%")
        where.append(
            sql.SQL(
                "(a.number ILIKE {q} OR a.title ILIKE {q} OR a.checklist_name ILIKE {q}"
                " OR a.question_text ILIKE {q} OR a.location_name ILIKE {q}"
                " OR EXISTS (SELECT 1 FROM actions.action_assignees aa"
                " WHERE aa.action_id = a.id AND aa.removed_at IS NULL"
                " AND (aa.name ILIKE {q} OR aa.email ILIKE {q})))"
            ).format(q=q)
        )
    if with_status and f.status:
        parts = [
            sql.SQL(OVERDUE).format(now=lit(ctx.now))
            if s == "overdue"
            else sql.SQL("a.status = {}").format(lit(STATUS_CODES[s]))
            for s in f.status
        ]
        where.append(sql.SQL("({})").format(sql.SQL(" OR ").join(parts)))
    return sql.SQL(" AND ").join(where)


def _order(sort: str, direction: str) -> sql.Composable:
    d = sql.SQL(direction.upper())
    return sql.SQL("{} {} NULLS LAST, a.id {}").format(sql.SQL(SORTS[sort]), d, d)


Sort = Annotated[Literal[tuple(SORTS)], Query()]  # type: ignore[valid-type]
Direction = Annotated[Literal["asc", "desc"], Query()]


@router.get(
    "/actions/filters",
    response_model=FilterOptionsOut,
    summary="Names for the list filters, from the actions the caller can see (FR-006-16)",
)
async def filter_options(ctx: Context) -> FilterOptionsOut:
    ctx.require(VIEW)
    visible = ctx.visible_sql(VIEW, "a")

    async def pairs(id_col: str, name_col: str) -> list[Option]:
        # The latest name wins when a copy was renamed; names sort for the dropdowns.
        await ctx.cur.execute(
            sql.SQL(
                "SELECT DISTINCT ON (a.{id}) a.{id} AS id, a.{name} AS name"
                " FROM actions.actions a WHERE {visible} AND a.{id} IS NOT NULL"
                " ORDER BY a.{id}, a.updated_at DESC"
            ).format(id=sql.Identifier(id_col), name=sql.Identifier(name_col), visible=visible)
        )
        rows = sorted(await ctx.cur.fetchall(), key=lambda r: (r["name"].lower(), r["id"]))
        return [Option(id=r["id"], name=r["name"]) for r in rows]

    async def values(column: str) -> list[str]:
        await ctx.cur.execute(
            sql.SQL(
                "SELECT DISTINCT a.{c} AS v FROM actions.actions a"
                " WHERE {visible} AND a.{c} IS NOT NULL ORDER BY 1"
            ).format(c=sql.Identifier(column), visible=visible)
        )
        return [r["v"] for r in await ctx.cur.fetchall()]

    await ctx.cur.execute(
        sql.SQL(
            "SELECT DISTINCT ON (coalesce(aa.user_id::text, aa.email))"
            " coalesce(aa.user_id::text, aa.email) AS id, aa.name"
            " FROM actions.action_assignees aa JOIN actions.actions a ON a.id = aa.action_id"
            " WHERE {visible} AND aa.removed_at IS NULL"
            " ORDER BY coalesce(aa.user_id::text, aa.email), aa.added_at DESC"
        ).format(visible=visible)
    )
    people = sorted(await ctx.cur.fetchall(), key=lambda r: (r["name"] or r["id"]).lower())
    await ctx.cur.execute(
        sql.SQL(
            "SELECT DISTINCT unnest(a.department_ids)::text AS id FROM actions.actions a"
            " WHERE {visible} ORDER BY 1"
        ).format(visible=visible)
    )
    departments = [r["id"].strip() for r in await ctx.cur.fetchall()]
    return FilterOptionsOut(
        companies=await pairs("company_id", "company_name"),
        locations=await pairs("location_id", "location_name"),
        checklists=await pairs("checklist_id", "checklist_name"),
        assignees=[Option(id=r["id"].strip(), name=r["name"] or r["id"]) for r in people],
        action_types=await values("action_type"),
        priorities=await values("priority_label"),
        department_ids=departments,
    )


@router.get(
    "/actions/overview",
    response_model=OverviewOut,
    summary="Counts by status for the current filters (FR-006-16)",
)
async def overview(ctx: Context, filters: Filters) -> OverviewOut:
    ctx.require(VIEW)
    condition = filter_sql(ctx, filters, with_status=False)
    await ctx.cur.execute(
        sql.SQL(
            'SELECT count(*) AS "all", count(*) FILTER (WHERE a.status = 1) AS open,'
            " count(*) FILTER (WHERE a.status = 2) AS in_progress,"
            " count(*) FILTER (WHERE a.status = 3) AS submitted,"
            " count(*) FILTER (WHERE a.status = 4) AS rejected,"
            " count(*) FILTER (WHERE a.status = 5) AS closed,"
            " count(*) FILTER (WHERE {overdue}) AS overdue"
            " FROM actions.actions a WHERE {condition}"
        ).format(overdue=sql.SQL(OVERDUE).format(now=sql.Literal(ctx.now)), condition=condition)
    )
    return OverviewOut.model_validate(await ctx.cur.fetchone())


def local_time(value: datetime | None, zone: str) -> str | None:
    """ISO local time with the zone named, for example 2027-01-06T17:30:00+05:30 (Asia/Kolkata)."""
    if value is None:
        return None
    return f"{value.astimezone(ZoneInfo(zone)).isoformat(timespec='seconds')} ({zone})"


def _people(row: dict[str, Any]) -> str:
    return "; ".join(p["name"] or p["email"] or "" for p in row["assignees"])


STATUS_LABELS = {
    OPEN: "Open",
    IN_PROGRESS: "In progress",
    SUBMITTED: "Submitted",
    REJECTED: "Rejected",
    CLOSED: "Closed",
}
# Export columns (FR-006-30): key, header and how a row shows it.
EXPORT_COLUMNS: dict[str, tuple[str, Callable[[dict[str, Any]], Any]]] = {
    "number": ("Action number", lambda r: r["number"]),
    "title": ("Title", lambda r: r["title"]),
    "description": ("Description", lambda r: r["description"]),
    "status": ("Status", lambda r: STATUS_LABELS[r["status"]]),
    "overdue": ("Overdue", lambda r: "Yes" if r["overdue"] else "No"),
    "source": ("Source", lambda r: r["source"].replace("_", " ").capitalize()),
    "actionType": ("Action type", lambda r: r["action_type"]),
    "priority": ("Priority", lambda r: r["priority_label"]),
    "dueAt": ("Due", lambda r: local_time(r["due_at"], r["time_zone"])),
    "raisedAt": ("Raised", lambda r: local_time(r["raised_at"], r["time_zone"])),
    "raisedByName": ("Raised by", lambda r: r["raised_by_name"]),
    "assignees": ("Assignees", _people),
    "companyName": ("Company", lambda r: r["company_name"]),
    "locationName": ("Location", lambda r: r["location_name"]),
    "checklistName": ("Checklist", lambda r: r["checklist_name"]),
    "questionText": ("Question", lambda r: r["question_text"]),
    "reportNo": ("Report number", lambda r: r["report_no"]),
    "auditDate": ("Audit date", lambda r: r["audit_date"].isoformat() if r["audit_date"] else None),
    "repeat": ("Repeat", lambda r: "Yes" if r["repeat_of"] else "No"),
    "closedAt": ("Closed", lambda r: local_time(r["closed_at"], r["time_zone"])),
}


@router.get(
    "/actions/export",
    response_class=Response,
    summary="CSV of the filtered actions with the chosen columns (FR-006-30; AC-006-11)",
    responses={200: {"content": {"text/csv": {}}}},
)
async def export_actions(
    ctx: Context,
    filters: Filters,
    columns: Annotated[str, Query(min_length=1, max_length=500)],
    sort: Sort = "raisedAt",
    direction: Direction = "desc",
) -> Response:
    ctx.require(VIEW)
    keys = [k.strip() for k in columns.split(",") if k.strip()]
    unknown = [k for k in keys if k not in EXPORT_COLUMNS]
    if not keys or unknown:
        raise ApiError(422, "unknown_columns", "Choose columns the list has", {"unknown": unknown})
    await ctx.cur.execute(
        sql.SQL("SELECT a.* FROM actions.actions a WHERE {} ORDER BY {} LIMIT {}").format(
            filter_sql(ctx, filters), _order(sort, direction), sql.Literal(MAX_ROWS + 1)
        )
    )
    rows = await ctx.cur.fetchall()
    if len(rows) > MAX_ROWS:
        raise ApiError(
            422, "too_many_rows", f"An export holds at most {MAX_ROWS} rows. Narrow the filters."
        )
    people = await assignees_of(ctx.cur, [r["id"] for r in rows])
    for r in rows:
        r["assignees"] = people[r["id"]]
        r["overdue"] = is_overdue(r, ctx.now)
    chosen = [(k, EXPORT_COLUMNS[k][0]) for k in keys]
    shown = ({k: EXPORT_COLUMNS[k][1](r) for k in keys} for r in rows)
    text = "".join(csv_text(chosen, shown, limit=MAX_ROWS))
    name = f"actions-{ctx.now:%Y%m%d}.csv"
    return Response(
        content=text.encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


@router.get(
    "/actions",
    response_model=Page[ActionOut],
    summary="Actions the caller may see, filtered, searched, sorted and paged (FR-006-16)",
)
async def list_actions(
    ctx: Context,
    filters: Filters,
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 25,
    sort: Sort = "raisedAt",
    direction: Direction = "desc",
) -> Page[ActionOut]:
    ctx.require(VIEW)
    params = PageParams(page=page, size=size)
    condition = filter_sql(ctx, filters)
    await ctx.cur.execute(
        sql.SQL("SELECT count(*) AS n FROM actions.actions a WHERE {}").format(condition)
    )
    total = (await ctx.cur.fetchone())["n"]
    await ctx.cur.execute(
        sql.SQL("SELECT a.* FROM actions.actions a WHERE {} ORDER BY {} LIMIT {} OFFSET {}").format(
            condition,
            _order(sort, direction),
            sql.Literal(params.size),
            sql.Literal(params.offset),
        )
    )
    rows = await ctx.cur.fetchall()
    people = await assignees_of(ctx.cur, [r["id"] for r in rows])
    return Page[ActionOut].build(
        [action_out(r, people[r["id"]], ctx.now) for r in rows], total, params
    )
