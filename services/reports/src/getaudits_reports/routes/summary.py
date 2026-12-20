"""Summary reports for audits and actions (006 T21; FR-006-28; plan A14, A23).

They read only this service's copies (`audit_results`, `action_facts`), never other schemas.
Each needs `report:portal:view` and counts only what one of the caller's capsules covers: the
audit's company and location and, when the capsule limits checklists, its checklist by id or
department (an action reaches by its checklist, by its audit's departments, or, raised ad hoc,
by its place only). Withdrawn audits and archived actions are left out.

- audits: checklist, company, location, department and audit date range; totals, average
  score, scores by location and by checklist, the 10 most failed questions.
- actions: the same plus status and priority, with the date range on the due date; totals,
  overdue (due before now, not closed), counts by status, priority and location.

Each has a JSON form, a CSV of the rows (at most 10,000; plan A23) and a PDF.
"""

import asyncio
from collections.abc import Iterator
from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response, StreamingResponse
from getaudits_shared.access_grant import GrantCapsule
from getaudits_shared.csvexport import MAX_ROWS, TooManyRows, csv_text
from getaudits_shared.errors import ApiError
from psycopg import sql
from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel

from getaudits_reports.access import VIEW, Context, ReportsContext
from getaudits_reports.model import _number
from getaudits_reports.pdf import render_tables

router = APIRouter(tags=["summaries"])

TOP_FAILED = 10
Hex = Annotated[str | None, Query(pattern=r"^[0-9a-f]{32}$")]


class _Camel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class Group(_Camel):
    id: str | None
    name: str
    count: int
    average_percentage: float | None


class FailedQuestion(_Camel):
    question_id: str
    text: str
    checklist_name: str
    count: int


class AuditSummary(_Camel):
    total: int
    average_percentage: float | None
    by_location: list[Group]
    by_checklist: list[Group]
    top_failed: list[FailedQuestion]


class Count(_Camel):
    key: str
    count: int


class LocationCount(_Camel):
    id: str | None
    name: str
    count: int
    overdue: int


class ActionSummary(_Camel):
    total: int
    overdue: int
    by_status: list[Count]
    by_priority: list[Count]
    by_location: list[LocationCount]


class _Filters:
    def __init__(
        self,
        checklist_id: Annotated[Hex, Query(alias="checklistId")] = None,
        company_id: Annotated[Hex, Query(alias="companyId")] = None,
        location_id: Annotated[Hex, Query(alias="locationId")] = None,
        department_id: Annotated[Hex, Query(alias="departmentId")] = None,
        date_from: Annotated[date | None, Query(alias="from")] = None,
        date_to: Annotated[date | None, Query(alias="to")] = None,
    ) -> None:
        if date_from and date_to and date_from > date_to:
            raise ApiError(422, "invalid_range", "The start date is after the end date")
        self.checklist_id = checklist_id
        self.company_id = company_id
        self.location_id = location_id
        self.department_id = department_id
        self.date_from = date_from
        self.date_to = date_to


Filters = Annotated[_Filters, Depends()]


def _round(value: Any) -> float | None:
    return None if value is None else float(round(value, 1))


def _capsule(capsule: GrantCapsule, departments: sql.Composable) -> sql.Composable:
    parts: list[sql.Composable] = []
    if capsule.entity_ids:
        parts.append(
            sql.SQL("t.company_id::text = ANY({}::text[])").format(sql.Literal(capsule.entity_ids))
        )
    if capsule.location_ids:
        parts.append(
            sql.SQL("t.location_id::text = ANY({}::text[])").format(
                sql.Literal(capsule.location_ids)
            )
        )
    if capsule.limits_checklists:
        parts.append(
            sql.SQL("(t.checklist_id::text = ANY({k}::text[]) OR {d})").format(
                k=sql.Literal(capsule.checklist_ids),
                d=departments.format(d=sql.Literal(capsule.department_ids)),
            )
        )
    return sql.SQL("({})").format(sql.SQL(" AND ").join(parts)) if parts else sql.SQL("TRUE")


def _scope(ctx: ReportsContext, departments: str) -> sql.Composable:
    capsules = ctx.require(VIEW)
    return sql.SQL("({})").format(
        sql.SQL(" OR ").join(_capsule(c, sql.SQL(departments)) for c in capsules)
    )


AUDIT_DEPARTMENTS = "t.department_ids::text[] && {d}::text[]"
# An ad hoc action has no checklist, so only its place counts; one raised from an audit also
# reaches by that audit's departments.
ACTION_DEPARTMENTS = (
    "t.checklist_id IS NULL OR EXISTS (SELECT 1 FROM reports.audit_results r"
    " WHERE r.audit_id = t.audit_id AND r.department_ids::text[] && {d}::text[])"
)


def _audit_where(ctx: ReportsContext, f: _Filters) -> sql.Composable:
    parts = [sql.SQL("NOT t.withdrawn"), _scope(ctx, AUDIT_DEPARTMENTS)]
    if f.checklist_id:
        parts.append(sql.SQL("t.checklist_id = {}").format(sql.Literal(f.checklist_id)))
    if f.company_id:
        parts.append(sql.SQL("t.company_id = {}").format(sql.Literal(f.company_id)))
    if f.location_id:
        parts.append(sql.SQL("t.location_id = {}").format(sql.Literal(f.location_id)))
    if f.department_id:
        parts.append(
            sql.SQL("{}::text = ANY(t.department_ids::text[])").format(sql.Literal(f.department_id))
        )
    if f.date_from:
        parts.append(sql.SQL("t.audit_date >= {}").format(sql.Literal(f.date_from)))
    if f.date_to:
        parts.append(sql.SQL("t.audit_date <= {}").format(sql.Literal(f.date_to)))
    return sql.SQL(" AND ").join(parts)


def _action_where(
    ctx: ReportsContext, f: _Filters, status: str | None, priority: str | None
) -> sql.Composable:
    parts = [sql.SQL("NOT t.archived"), _scope(ctx, ACTION_DEPARTMENTS)]
    if f.checklist_id:
        parts.append(sql.SQL("t.checklist_id = {}").format(sql.Literal(f.checklist_id)))
    if f.company_id:
        parts.append(sql.SQL("t.company_id = {}").format(sql.Literal(f.company_id)))
    if f.location_id:
        parts.append(sql.SQL("t.location_id = {}").format(sql.Literal(f.location_id)))
    if f.department_id:
        parts.append(
            sql.SQL(
                "EXISTS (SELECT 1 FROM reports.audit_results r WHERE r.audit_id = t.audit_id"
                " AND {}::text = ANY(r.department_ids::text[]))"
            ).format(sql.Literal(f.department_id))
        )
    if f.date_from:
        parts.append(sql.SQL("t.due_at::date >= {}").format(sql.Literal(f.date_from)))
    if f.date_to:
        parts.append(sql.SQL("t.due_at::date <= {}").format(sql.Literal(f.date_to)))
    if status:
        parts.append(sql.SQL("t.status = {}").format(sql.Literal(status)))
    if priority:
        parts.append(sql.SQL("t.priority = {}").format(sql.Literal(priority)))
    return sql.SQL(" AND ").join(parts)


async def _fetch(ctx: ReportsContext, query: sql.Composable) -> list[dict]:
    await ctx.cur.execute(query)
    return await ctx.cur.fetchall()


async def audit_summary(ctx: ReportsContext, f: _Filters) -> AuditSummary:
    where = _audit_where(ctx, f)
    [totals] = await _fetch(
        ctx,
        sql.SQL(
            "SELECT count(*) AS n, avg(percentage) AS avg FROM reports.audit_results t WHERE {}"
        ).format(where),
    )

    async def groups(column: str, name: str) -> list[Group]:
        rows = await _fetch(
            ctx,
            sql.SQL(
                "SELECT t.{c} AS id, max(t.data->>{n}) AS name, count(*) AS n,"
                " avg(t.percentage) AS avg FROM reports.audit_results t WHERE {w}"
                " GROUP BY t.{c} ORDER BY count(*) DESC, max(t.data->>{n})"
            ).format(c=sql.Identifier(column), n=sql.Literal(name), w=where),
        )
        return [
            Group(
                id=r["id"], name=r["name"] or "", count=r["n"], average_percentage=_round(r["avg"])
            )
            for r in rows
        ]

    failed = await _fetch(
        ctx,
        sql.SQL(
            "SELECT q->>'id' AS id, max(q->>'text') AS text, max(t.data->>'checklist_name') AS cl,"
            " count(*) AS n FROM reports.audit_results t,"
            " jsonb_array_elements(coalesce(t.data->'failed_questions', '[]'::jsonb)) q"
            " WHERE {} GROUP BY q->>'id' ORDER BY count(*) DESC, max(q->>'text') LIMIT {}"
        ).format(where, sql.Literal(TOP_FAILED)),
    )
    return AuditSummary(
        total=totals["n"],
        average_percentage=_round(totals["avg"]),
        by_location=await groups("location_id", "location_name"),
        by_checklist=await groups("checklist_id", "checklist_name"),
        top_failed=[
            FailedQuestion(
                question_id=r["id"],
                text=r["text"] or "",
                checklist_name=r["cl"] or "",
                count=r["n"],
            )
            for r in failed
        ],
    )


async def action_summary(
    ctx: ReportsContext, f: _Filters, status: str | None, priority: str | None
) -> ActionSummary:
    where = _action_where(ctx, f, status, priority)
    overdue = sql.SQL("(t.status <> 'closed' AND t.due_at < {})").format(sql.Literal(ctx.now))
    [totals] = await _fetch(
        ctx,
        sql.SQL(
            "SELECT count(*) AS n, count(*) FILTER (WHERE {o}) AS overdue"
            " FROM reports.action_facts t WHERE {w}"
        ).format(o=overdue, w=where),
    )

    async def counts(column: str) -> list[Count]:
        rows = await _fetch(
            ctx,
            sql.SQL(
                "SELECT coalesce(t.{c}, '') AS key, count(*) AS n FROM reports.action_facts t"
                " WHERE {w} GROUP BY 1 ORDER BY count(*) DESC, 1"
            ).format(c=sql.Identifier(column), w=where),
        )
        return [Count(key=r["key"], count=r["n"]) for r in rows]

    locations = await _fetch(
        ctx,
        sql.SQL(
            "SELECT t.location_id AS id, max(t.data->>'location_name') AS name, count(*) AS n,"
            " count(*) FILTER (WHERE {o}) AS overdue FROM reports.action_facts t WHERE {w}"
            " GROUP BY t.location_id ORDER BY count(*) DESC, 2"
        ).format(o=overdue, w=where),
    )
    return ActionSummary(
        total=totals["n"],
        overdue=totals["overdue"],
        by_status=await counts("status"),
        by_priority=await counts("priority"),
        by_location=[
            LocationCount(id=r["id"], name=r["name"] or "", count=r["n"], overdue=r["overdue"])
            for r in locations
        ],
    )


Status = Annotated[str | None, Query(pattern=r"^(open|in_progress|submitted|rejected|closed)$")]
Priority = Annotated[str | None, Query(max_length=100)]


def _pct(value: float | None) -> str:
    return "" if value is None else f"{_number(value)}%"


def _csv(columns: list[tuple[str, str]], rows: list[dict], name: str) -> StreamingResponse:
    if len(rows) > MAX_ROWS:
        raise ApiError(422, "too_many_rows", str(TooManyRows()))
    lines: Iterator[str] = csv_text(columns, rows)
    return StreamingResponse(
        (line.encode("utf-8") for line in lines),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{name}.csv"'},
    )


def _pdf(data: bytes, name: str) -> Response:
    return Response(
        data,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{name}.pdf"'},
    )


@router.get(
    "/summaries/audits",
    response_model=AuditSummary,
    response_model_by_alias=True,
    summary="Audit summary: totals, scores by location and checklist, top failed (FR-006-28)",
)
async def audits_summary(ctx: Context, f: Filters) -> AuditSummary:
    return await audit_summary(ctx, f)


@router.get(
    "/summaries/audits/csv",
    response_class=StreamingResponse,
    responses={200: {"content": {"text/csv": {}}, "description": "One line per audit"}},
    summary="The audits of the summary as CSV",
)
async def audits_csv(ctx: Context, f: Filters) -> StreamingResponse:
    rows = await _fetch(
        ctx,
        sql.SQL(
            "SELECT t.report_no, t.audit_date, t.data->>'checklist_name' AS checklist,"
            " t.data->>'company_name' AS company, t.data->>'location_name' AS location,"
            " t.data->>'auditor_name' AS auditor, t.percentage::float AS percentage, t.rating,"
            " t.failed_count FROM reports.audit_results t WHERE {}"
            " ORDER BY t.audit_date DESC, t.report_no LIMIT {}"
        ).format(_audit_where(ctx, f), sql.Literal(MAX_ROWS + 1)),
    )
    columns = [
        ("report_no", "Report"),
        ("audit_date", "Audit date"),
        ("checklist", "Checklist"),
        ("company", "Company"),
        ("location", "Location"),
        ("auditor", "Auditor"),
        ("percentage", "Score %"),
        ("rating", "Rating"),
        ("failed_count", "Failed answers"),
    ]
    return _csv(columns, rows, "audit-summary")


@router.get(
    "/summaries/audits/pdf",
    response_class=Response,
    responses={200: {"content": {"application/pdf": {}}, "description": "The summary as PDF"}},
    summary="The audit summary as PDF",
)
async def audits_pdf(ctx: Context, f: Filters) -> Response:
    s = await audit_summary(ctx, f)
    lines = [f"Audits: {s.total}", f"Average score: {_pct(s.average_percentage) or 'none'}"]
    tables = [
        (
            "By location",
            ["Location", "Audits", "Average"],
            [[g.name, g.count, _pct(g.average_percentage)] for g in s.by_location],
        ),
        (
            "By checklist",
            ["Checklist", "Audits", "Average"],
            [[g.name, g.count, _pct(g.average_percentage)] for g in s.by_checklist],
        ),
        (
            "Most failed questions",
            ["Question", "Checklist", "Failed"],
            [[q.text, q.checklist_name, q.count] for q in s.top_failed],
        ),
    ]
    data = await asyncio.to_thread(render_tables, "Audit summary", lines, tables)
    return _pdf(data, "audit-summary")


@router.get(
    "/summaries/actions",
    response_model=ActionSummary,
    response_model_by_alias=True,
    summary="Action summary: totals, overdue, by status, priority and location (FR-006-28)",
)
async def actions_summary(
    ctx: Context, f: Filters, status: Status = None, priority: Priority = None
) -> ActionSummary:
    return await action_summary(ctx, f, status, priority)


@router.get(
    "/summaries/actions/csv",
    response_class=StreamingResponse,
    responses={200: {"content": {"text/csv": {}}, "description": "One line per action"}},
    summary="The actions of the summary as CSV",
)
async def actions_csv(
    ctx: Context, f: Filters, status: Status = None, priority: Priority = None
) -> StreamingResponse:
    rows = await _fetch(
        ctx,
        sql.SQL(
            "SELECT t.number, t.data->>'title' AS title, t.status, t.priority,"
            " t.data->>'location_name' AS location, t.data->>'checklist_name' AS checklist,"
            " t.data->>'report_no' AS report_no, t.due_at, t.closed_at,"
            " (t.status <> 'closed' AND t.due_at < {now}) AS overdue"
            " FROM reports.action_facts t WHERE {w} ORDER BY t.number LIMIT {n}"
        ).format(
            now=sql.Literal(ctx.now),
            w=_action_where(ctx, f, status, priority),
            n=sql.Literal(MAX_ROWS + 1),
        ),
    )
    for row in rows:
        for key in ("due_at", "closed_at"):
            row[key] = row[key].isoformat() if row[key] else None
    columns = [
        ("number", "Action"),
        ("title", "Title"),
        ("status", "Status"),
        ("priority", "Priority"),
        ("location", "Location"),
        ("checklist", "Checklist"),
        ("report_no", "Report"),
        ("due_at", "Due (UTC)"),
        ("closed_at", "Closed (UTC)"),
        ("overdue", "Overdue"),
    ]
    return _csv(columns, rows, "action-summary")


@router.get(
    "/summaries/actions/pdf",
    response_class=Response,
    responses={200: {"content": {"application/pdf": {}}, "description": "The summary as PDF"}},
    summary="The action summary as PDF",
)
async def actions_pdf(
    ctx: Context, f: Filters, status: Status = None, priority: Priority = None
) -> Response:
    s = await action_summary(ctx, f, status, priority)
    tables = [
        ("By status", ["Status", "Actions"], [[c.key, c.count] for c in s.by_status]),
        (
            "By priority",
            ["Priority", "Actions"],
            [[c.key or "None", c.count] for c in s.by_priority],
        ),
        (
            "By location",
            ["Location", "Actions", "Overdue"],
            [[g.name, g.count, g.overdue] for g in s.by_location],
        ),
    ]
    lines = [f"Actions: {s.total}", f"Overdue: {s.overdue}"]
    data = await asyncio.to_thread(render_tables, "Action summary", lines, tables)
    return _pdf(data, "action-summary")


class Named(_Camel):
    id: str
    name: str


class LocationOption(_Camel):
    id: str
    name: str
    company_id: str


class SummaryOptions(_Camel):
    """What the summary filters can offer, from the copies in the caller's scope (T22)."""

    companies: list[Named]
    locations: list[LocationOption]
    checklists: list[Named]
    priorities: list[str]
    department_ids: list[str]


@router.get(
    "/summaries/options",
    response_model=SummaryOptions,
    response_model_by_alias=True,
    summary="Companies, locations, checklists and priorities the summaries can filter by",
)
async def summary_options(ctx: Context) -> SummaryOptions:
    audits = _audit_where(ctx, _Filters())
    actions = _action_where(ctx, _Filters(), None, None)

    async def named(column: str, name: str, extra: str = "") -> list[dict]:
        return await _fetch(
            ctx,
            sql.SQL(
                "SELECT id, max(name) AS name, max(extra) AS extra FROM ("
                " SELECT t.{c} AS id, t.data->>{n} AS name, {x} AS extra"
                " FROM reports.audit_results t WHERE {a}"
                " UNION ALL SELECT t.{c}, t.data->>{n}, {x} FROM reports.action_facts t"
                " WHERE {b} AND t.{c} IS NOT NULL) s GROUP BY id ORDER BY max(name), id"
            ).format(
                c=sql.Identifier(column),
                n=sql.Literal(name),
                x=sql.SQL(extra or "NULL::text"),
                a=audits,
                b=actions,
            ),
        )

    companies = await named("company_id", "company_name")
    locations = await named("location_id", "location_name", "t.company_id::text")
    checklists = await named("checklist_id", "checklist_name")
    priorities = await _fetch(
        ctx,
        sql.SQL(
            "SELECT DISTINCT t.priority FROM reports.action_facts t"
            " WHERE {} AND t.priority IS NOT NULL ORDER BY 1"
        ).format(actions),
    )
    departments = await _fetch(
        ctx,
        sql.SQL(
            "SELECT DISTINCT d FROM reports.audit_results t,"
            " unnest(t.department_ids::text[]) d WHERE {} ORDER BY 1"
        ).format(audits),
    )
    return SummaryOptions(
        companies=[Named(id=r["id"], name=r["name"] or "") for r in companies],
        locations=[
            LocationOption(id=r["id"], name=r["name"] or "", company_id=r["extra"] or "")
            for r in locations
        ],
        checklists=[Named(id=r["id"], name=r["name"] or "") for r in checklists],
        priorities=[r["priority"] for r in priorities],
        department_ids=[r["d"] for r in departments],
    )
