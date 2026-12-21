"""Export page: audit results, answers, actions or incidents for the filter (007 T13; FR-007-23,
24; plan A11; AC-007-08).

`GET /export` shows the first 100 rows as JSON with the total (analytics view); `GET /export/csv`
downloads the whole filter as CSV (analytics export), at most `MAX_EXPORT_ROWS` rows, refused
above that with 422 `export_too_large` before anything is sent. CSV follows 006's rules through
the shared helper: UTF-8 with a byte order mark, values that a spreadsheet would read as a
formula made safe. Times are ISO with the location's time zone (the action's zone for actions).
Each download writes the activity log with the type, the row count and the filter.

Which rows: audit results follow the tenant's in progress setting (as volume figures do);
answers come from submitted audits; incidents show both statuses (as the incident dashboard);
actions need action access and follow the action plan's scope and period (plan A21).
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
from decimal import Decimal
from typing import Annotated, Any
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Query, Request
from fastapi.responses import StreamingResponse
from getaudits_shared.activity import write_activity
from getaudits_shared.csvexport import csv_text
from getaudits_shared.errors import ApiError
from getaudits_shared.ids import new_id
from psycopg import sql

from getaudits_analytics.access import (
    ACTIONS_FEATURE,
    ACTIONS_VIEW,
    EXPORT,
    VIEW,
    AnalyticsContext,
    Context,
)
from getaudits_analytics.filters import FilterQuery, Filters
from getaudits_analytics.routes.actions import ACTIONS_FROM, action_where
from getaudits_analytics.routes.common import Camel, any_status_where, one_of
from getaudits_analytics.scope import resolve_where

router = APIRouter(tags=["export"])

MAX_EXPORT_ROWS = 50_000
VIEW_ROWS = 100
TYPES = ("audits", "answers", "actions", "incidents")


def _iso_local(zone_key: str) -> Callable[[dict], Callable[[Any], str | None]]:
    """Formats a time in the row's time zone (`zone_key` names the row's zone column)."""

    def for_row(row: dict) -> Callable[[Any], str | None]:
        def fmt(value: Any) -> str | None:
            if value is None:
                return None
            zone = ZoneInfo(row.get(zone_key) or "UTC")
            return value.astimezone(zone).isoformat()

        return fmt

    return for_row


def _plain(value: Any) -> Any:
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, list):
        return "; ".join(str(v) for v in value)
    return value


# Per type: columns (key, header, result column, local time?) in screen order.
COLUMNS: dict[str, list[tuple[str, str, str, bool]]] = {
    "audits": [
        ("reportNo", "Report number", "report_no", False),
        ("auditDate", "Audit date", "audit_date", False),
        ("company", "Company", "company_name", False),
        ("location", "Location", "location_name", False),
        ("checklist", "Checklist", "checklist_name", False),
        ("version", "Version", "version_number", False),
        ("auditor", "Auditor", "auditor_name", False),
        ("status", "Status", "status", False),
        ("startedAt", "Started", "started_at", True),
        ("submittedAt", "Submitted", "submitted_at", True),
        ("score", "Score", "percentage", False),
        ("rating", "Rating", "rating", False),
        ("failedAnswers", "Failed answers", "failed_count", False),
    ],
    "answers": [
        ("reportNo", "Report number", "report_no", False),
        ("auditDate", "Audit date", "audit_date", False),
        ("location", "Location", "location_name", False),
        ("checklist", "Checklist", "checklist_name", False),
        ("section", "Section", "section_title", False),
        ("question", "Question", "question_text", False),
        ("answer", "Answer", "answer", False),
        ("score", "Score", "score", False),
        ("maxScore", "Maximum score", "max_score", False),
        ("failed", "Failed", "failed", False),
        ("notApplicable", "Not applicable", "not_applicable", False),
        ("comment", "Comment", "comment", False),
    ],
    "actions": [
        ("number", "Number", "number", False),
        ("title", "Title", "title", False),
        ("status", "Status", "status", False),
        ("priority", "Priority", "priority", False),
        ("company", "Company", "company_name", False),
        ("location", "Location", "location_name", False),
        ("checklist", "Checklist", "checklist_name", False),
        ("reportNo", "Report number", "report_no", False),
        ("assignees", "Assignees", "assignee_names", False),
        ("raisedAt", "Raised", "raised_at", True),
        ("dueAt", "Due", "due_at", True),
        ("closedAt", "Closed", "closed_at", True),
    ],
    "incidents": [
        ("reportNo", "Report number", "report_no", False),
        ("auditDate", "Date", "audit_date", False),
        ("location", "Location", "location_name", False),
        ("checklist", "Incident form", "checklist_name", False),
        ("category", "Category", "incident_category", False),
        ("severity", "Severity", "incident_severity", False),
        ("classification", "Classification", "incident_classification", False),
        ("reporter", "Reporter", "auditor_name", False),
        ("status", "Status", "status", False),
        ("submittedAt", "Submitted", "submitted_at", True),
    ],
}


class Column(Camel):
    key: str
    label: str


class ExportView(Camel):
    type: str
    columns: list[Column]
    rows: list[dict[str, Any]]
    total: int


async def _query(
    ctx: AnalyticsContext,
    request: Request,
    kind: str,
    filters: Filters,
    capsules: list,
) -> tuple[sql.Composable, sql.Composable, str]:
    """(FROM and WHERE, ORDER BY, time zone column) for the type."""
    if kind == "actions":
        action_capsules = ctx.require(ACTIONS_VIEW, ACTIONS_FEATURE)
        where = await action_where(ctx, request, action_capsules, filters, [], [])
        return (
            sql.SQL("{} WHERE {}").format(ACTIONS_FROM, where),
            sql.SQL("f.raised_at, f.number, f.action_id"),
            "time_zone",
        )
    if kind == "answers":
        where = await resolve_where(
            ctx.cur, request.app.state.platform, ctx.tenant_id, capsules, filters, scores=True
        )
        return (
            sql.SQL(
                "analytics.answer_facts f JOIN analytics.audit_facts a"
                " ON a.tenant_id = f.tenant_id AND a.audit_id = f.audit_id WHERE {}"
            ).format(where),
            sql.SQL("a.audit_date, a.report_no, f.section_id, f.question_id"),
            "time_zone",
        )
    if kind == "incidents":
        where = await any_status_where(ctx, request, capsules, filters)
        return (
            sql.SQL("analytics.audit_facts a WHERE {} AND a.checklist_kind = 'incident'").format(
                where
            ),
            sql.SQL("a.audit_date, a.report_no, a.audit_id"),
            "time_zone",
        )
    where = await resolve_where(
        ctx.cur, request.app.state.platform, ctx.tenant_id, capsules, filters
    )
    return (
        sql.SQL("analytics.audit_facts a WHERE {}").format(where),
        sql.SQL("a.audit_date, a.report_no, a.audit_id"),
        "time_zone",
    )


_SELECT = {
    "audits": "a.*",
    "incidents": "a.*",
    "answers": (
        "a.report_no, a.audit_date, a.location_name, a.checklist_name, a.time_zone,"
        " f.section_title, f.question_text, coalesce(nullif(array_to_string(f.option_labels,"
        " '; '), ''), f.value_text, f.value_number::text) AS answer, f.score, f.max_score,"
        " f.failed, f.not_applicable, f.comment"
    ),
    "actions": "f.*",
}


async def _rows(
    ctx: AnalyticsContext, request: Request, kind: str, filters: Filters, capsules: list, limit: int
) -> tuple[list[dict[str, Any]], int]:
    source, ordering, zone = await _query(ctx, request, kind, filters, capsules)
    await ctx.cur.execute(sql.SQL("SELECT count(*) AS n FROM {}").format(source))
    total = (await ctx.cur.fetchone())["n"]
    await ctx.cur.execute(
        sql.SQL("SELECT {} FROM {} ORDER BY {} LIMIT {}").format(
            sql.SQL(_SELECT[kind]), source, ordering, sql.Literal(limit)
        )
    )
    local = _iso_local(zone)
    rows = []
    for r in await ctx.cur.fetchall():
        fmt = local(r)
        rows.append(
            {
                key: fmt(r[column]) if is_time else _plain(r[column])
                for key, _, column, is_time in COLUMNS[kind]
            }
        )
    return rows, total


def _filters_record(filters: Filters) -> dict[str, Any]:
    return {
        "from": filters.date_from.isoformat(),
        "to": filters.date_to.isoformat(),
        "company": list(filters.company_ids),
        "checklist": list(filters.checklist_ids),
        "location": list(filters.location_ids),
        "locationTag": list(filters.location_tag_ids),
        "field": [{"id": f.field_id, "values": list(f.values)} for f in filters.fields],
        "failedOnly": filters.failed_only,
        "personSeen": list(filters.person_seen_ids),
    }


TypeQuery = Annotated[str | None, Query(alias="type", max_length=16)]


@router.get(
    "/export",
    response_model=ExportView,
    response_model_by_alias=True,
    summary="The first 100 rows of an export and the total for the filter (FR-007-23)",
)
async def export_view(
    ctx: Context, filters: FilterQuery, request: Request, kind: TypeQuery = None
) -> ExportView:
    capsules = ctx.require(VIEW)
    chosen = one_of(kind, TYPES, "type")
    rows, total = await _rows(ctx, request, chosen, filters, capsules, VIEW_ROWS)
    return ExportView(
        type=chosen,
        columns=[Column(key=k, label=label) for k, label, _, _ in COLUMNS[chosen]],
        rows=rows,
        total=total,
    )


@router.get(
    "/export/csv",
    response_class=StreamingResponse,
    responses={200: {"content": {"text/csv": {}}, "description": "The whole filter as CSV"}},
    summary="Download an export as CSV, at most 50,000 rows (FR-007-23, 24; export permission)",
)
async def export_csv(
    ctx: Context, filters: FilterQuery, request: Request, kind: TypeQuery = None
) -> StreamingResponse:
    ctx.require(VIEW)
    capsules = ctx.require(EXPORT)
    chosen = one_of(kind, TYPES, "type")
    limit = MAX_EXPORT_ROWS
    rows, total = await _rows(ctx, request, chosen, filters, capsules, limit + 1)
    if total > limit:
        raise ApiError(
            422,
            "export_too_large",
            f"An export holds at most {limit:,} rows and this filter has {total:,}. "
            "Narrow the filter.",
        )
    await write_activity(
        ctx.cur,
        tenant_id=ctx.tenant_id,
        user_id=ctx.user_id,
        user_name=ctx.grant.user_name or "",
        action="export",
        entity_type="analytics_export",
        entity_id=new_id(),
        before=None,
        after={"type": chosen, "rows": len(rows), "filters": _filters_record(filters)},
        request_id=ctx.request_id,
        schema="analytics",
    )
    columns = [(k, label) for k, label, _, _ in COLUMNS[chosen]]
    lines = csv_text(columns, rows, limit=limit)
    return StreamingResponse(
        (line.encode("utf-8") for line in lines),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="analytics-{chosen}.csv"'},
    )
