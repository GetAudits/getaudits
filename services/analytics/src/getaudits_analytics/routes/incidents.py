"""Incident dashboard and incident summary (007 T13; FR-007-18 to 20; AC-007-05).

Incidents are audits of checklists marked as incident forms (`checklist_kind = 'incident'`):
the reporter is the auditor, the form is the checklist, the status is the audit's status. Both
statuses show unless `status` picks one (an incident being reported has no category yet and
counts under "not set", id and label null). Counts by category, severity, classification and
location describe the whole filter; `category`, `severity`, `classification` (by option id) and
the location filter narrow the list only, as selecting a bar does on the screen. "Not set" is
always listed last.

The summary groups the same counts by company or by location tag (the recording's Sector and
Region); a location's tags come from the platform, an incident counts once under each tag of
its location, and locations without a tag form one group with id and name null.
"""

from __future__ import annotations

from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, Query, Request
from getaudits_shared.errors import ApiError
from getaudits_shared.pagination import PageParams
from psycopg import sql

from getaudits_analytics.access import VIEW, Context
from getaudits_analytics.filters import FilterQuery
from getaudits_analytics.internal import call
from getaudits_analytics.routes.common import Camel, any_status_where, ids_param, one_of
from getaudits_analytics.scope import LOCATIONS_PAGE

router = APIRouter(tags=["incidents"])

STATUSES = ("all", "submitted", "in_progress")
SUMMARY_GROUPS = ("company", "locationTag")
DIMENSIONS = {
    "category": ("incident_category_id", "incident_category"),
    "severity": ("incident_severity_id", "incident_severity"),
    "classification": ("incident_classification_id", "incident_classification"),
}
MAX_SUMMARY_GROUPS = 5000

OptionId = Annotated[str | None, Query(max_length=64)]


class Count(Camel):
    id: str | None
    label: str | None
    count: int


class IncidentRow(Camel):
    audit_id: str
    report_no: str
    audit_date: date
    location_name: str | None
    checklist_name: str | None
    category: str | None
    severity: str | None
    classification: str | None
    reporter: str | None
    status: str


class IncidentsOut(Camel):
    by_category: list[Count]
    by_severity: list[Count]
    by_classification: list[Count]
    by_location: list[Count]
    items: list[IncidentRow]
    total: int
    total_pages: int
    page: int
    size: int


class SummaryGroup(Camel):
    id: str | None
    name: str | None
    total: int
    by_category: list[Count]
    by_severity: list[Count]


class IncidentSummaryOut(Camel):
    group_by: str
    items: list[SummaryGroup]


async def _base(
    ctx, request: Request, filters, status: str | None, reporter: list[str] | None
) -> sql.Composable:
    capsules = ctx.require(VIEW)
    chosen = one_of(status, STATUSES, "status")
    reporters = ids_param(reporter, "reporter")
    parts = [
        await any_status_where(ctx, request, capsules, filters),
        sql.SQL("a.checklist_kind = 'incident'"),
    ]
    if chosen != "all":
        parts.append(sql.SQL("a.status = {}").format(sql.Literal(chosen)))
    if reporters:
        parts.append(sql.SQL("a.auditor_id = ANY({}::text[])").format(sql.Literal(reporters)))
    return sql.SQL(" AND ").join(parts)


async def _counts(cur, where: sql.Composable, id_col: str, label_col: str) -> list[Count]:
    """Counts per value, "not set" last; the label is the newest one for each id."""
    await cur.execute(
        sql.SQL(
            "SELECT a.{id} AS id,"
            " (array_agg(a.{label} ORDER BY a.audit_date DESC, a.audit_id))[1] AS label,"
            " count(*) AS n FROM analytics.audit_facts a WHERE {where}"
            " GROUP BY a.{id} ORDER BY (a.{id} IS NULL), n DESC, label, a.{id}"
        ).format(id=sql.Identifier(id_col), label=sql.Identifier(label_col), where=where)
    )
    return [Count(id=r["id"], label=r["label"], count=r["n"]) for r in await cur.fetchall()]


@router.get(
    "/incidents",
    response_model=IncidentsOut,
    response_model_by_alias=True,
    summary="Incident counts by category, severity, classification and location, and the list "
    "(FR-007-19)",
)
async def incidents(
    ctx: Context,
    filters: FilterQuery,
    request: Request,
    status: Annotated[str | None, Query(max_length=16)] = None,
    reporter: Annotated[list[str] | None, Query()] = None,
    category: OptionId = None,
    severity: OptionId = None,
    classification: OptionId = None,
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 25,
) -> IncidentsOut:
    where = await _base(ctx, request, filters, status, reporter)
    params = PageParams(page=page, size=size)
    figures = {
        name: await _counts(ctx.cur, where, *columns) for name, columns in DIMENSIONS.items()
    }
    by_location = await _counts(ctx.cur, where, "location_id", "location_name")

    selected = [where]
    for name, value in (
        ("category", category),
        ("severity", severity),
        ("classification", classification),
    ):
        if value:
            selected.append(
                sql.SQL("a.{} = {}").format(sql.Identifier(DIMENSIONS[name][0]), sql.Literal(value))
            )
    list_where = sql.SQL(" AND ").join(selected)
    await ctx.cur.execute(
        sql.SQL("SELECT count(*) AS n FROM analytics.audit_facts a WHERE {}").format(list_where)
    )
    total = (await ctx.cur.fetchone())["n"]
    await ctx.cur.execute(
        sql.SQL(
            "SELECT a.audit_id, a.report_no, a.audit_date, a.location_name, a.checklist_name,"
            " a.incident_category AS category, a.incident_severity AS severity,"
            " a.incident_classification AS classification, a.auditor_name AS reporter, a.status"
            " FROM analytics.audit_facts a WHERE {} ORDER BY a.audit_date DESC, a.report_no DESC,"
            " a.audit_id LIMIT {} OFFSET {}"
        ).format(list_where, sql.Literal(params.size), sql.Literal(params.offset))
    )
    items = [IncidentRow(**r) for r in await ctx.cur.fetchall()]
    return IncidentsOut(
        by_category=figures["category"],
        by_severity=figures["severity"],
        by_classification=figures["classification"],
        by_location=by_location,
        items=items,
        total=total,
        total_pages=-(-total // params.size) if total else 0,
        page=page,
        size=params.size,
    )


async def _location_tags(transport, tenant_id: str) -> dict[str, list[dict[str, Any]]]:
    """Every location's tags (archived locations too: their incidents still count)."""
    tags: dict[str, list[dict[str, Any]]] = {}
    after = None
    while True:
        page = await call(
            transport,
            "platform",
            "locations",
            tenant_id,
            status="all",
            after=after,
            limit=LOCATIONS_PAGE,
        )
        for loc in page["locations"]:
            tags[loc["id"]] = loc.get("tags") or []
        after = page.get("next")
        if not after:
            return tags


def _add(counts: dict[str | None, list], value_id: str | None, label: str | None, n: int) -> None:
    """Count by option id; the first label seen for an id is kept (rows are per location)."""
    entry = counts.setdefault(value_id, [label, 0])
    entry[1] += n


def _merge(counts: dict[str | None, list]) -> list[Count]:
    items = [Count(id=k, label=v[0], count=v[1]) for k, v in counts.items()]
    return sorted(items, key=lambda c: (c.id is None, -c.count, c.label or "", c.id or ""))


@router.get(
    "/incidents/summary",
    response_model=IncidentSummaryOut,
    response_model_by_alias=True,
    summary="Incident counts by category and severity, grouped by company or location tag "
    "(FR-007-20)",
)
async def incident_summary(
    ctx: Context,
    filters: FilterQuery,
    request: Request,
    group_by: Annotated[str | None, Query(alias="groupBy", max_length=16)] = None,
    status: Annotated[str | None, Query(max_length=16)] = None,
    reporter: Annotated[list[str] | None, Query()] = None,
) -> IncidentSummaryOut:
    chosen = one_of(group_by, SUMMARY_GROUPS, "groupBy")
    where = await _base(ctx, request, filters, status, reporter)
    # One row per location, company and category or severity value; grouped below.
    await ctx.cur.execute(
        sql.SQL(
            "SELECT a.location_id, a.company_id,"
            " (array_agg(a.company_name ORDER BY a.audit_date DESC, a.audit_id))[1]"
            " AS company_name, a.incident_category_id AS cat_id,"
            " (array_agg(a.incident_category ORDER BY a.audit_date DESC))[1] AS cat,"
            " a.incident_severity_id AS sev_id,"
            " (array_agg(a.incident_severity ORDER BY a.audit_date DESC))[1] AS sev,"
            " count(*) AS n FROM analytics.audit_facts a WHERE {}"
            " GROUP BY a.location_id, a.company_id, a.incident_category_id,"
            " a.incident_severity_id"
        ).format(where)
    )
    rows = await ctx.cur.fetchall()
    tags = (
        await _location_tags(request.app.state.platform, ctx.tenant_id)
        if chosen == "locationTag"
        else {}
    )
    groups: dict[tuple[str | None, str | None], dict[str, Any]] = {}
    for r in rows:
        if chosen == "company":
            keys = [(r["company_id"], r["company_name"])]
        else:
            keys = [(t["id"], t["label"]) for t in tags.get(r["location_id"], [])] or [(None, None)]
        for key in keys:
            group = groups.setdefault(key, {"total": 0, "cat": {}, "sev": {}})
            group["total"] += r["n"]
            _add(group["cat"], r["cat_id"], r["cat"], r["n"])
            _add(group["sev"], r["sev_id"], r["sev"], r["n"])
    if len(groups) > MAX_SUMMARY_GROUPS:
        raise ApiError(422, "too_many_rows", "Too many groups. Narrow the filters.")
    ordered = sorted(groups.items(), key=lambda g: (g[0][0] is None, g[0][1] or "", g[0][0] or ""))
    return IncidentSummaryOut(
        group_by=chosen,
        items=[
            SummaryGroup(
                id=key[0],
                name=key[1],
                total=group["total"],
                by_category=_merge(group["cat"]),
                by_severity=_merge(group["sev"]),
            )
            for key, group in ordered
        ],
    )
