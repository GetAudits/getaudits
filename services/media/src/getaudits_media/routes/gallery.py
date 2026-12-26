"""The media gallery: list with tabs, sort, search and filters, facets, one item and its short
download link (009 T8; FR-009-09 to 11; AC-009-04; BR-009-03).

Everything shown follows the caller's scope: an item is listed only when a capsule granting
`media:portal:view` reaches its company, location and checklist. Dates filter on the day in the
location's time zone (constitution Article 7); times are returned in UTC with that time zone.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Query, Request
from getaudits_shared.errors import ApiError
from psycopg import sql
from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

from getaudits_media.access import VIEW, Context, MediaContext, path_id
from getaudits_media.index import SOURCES
from getaudits_media.owners import Owners

router = APIRouter(tags=["gallery"])

Kind = Literal["photo", "video", "document"]
Source = Literal["audit", "action"]
ActionStatus = Literal["open", "in_progress", "submitted", "rejected", "closed"]
LINK_SECONDS = 300
FACET_LIMIT = 500


class _Camel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class MediaItem(_Camel):
    id: str
    source: Source
    record_id: str
    audit_id: str | None
    kind: Kind
    content_type: str
    file_name: str
    size: int
    captured_by: str | None
    captured_by_name: str | None
    captured_at: datetime
    question_id: str | None
    question_text: str | None
    failed: bool
    has_comment: bool
    record_title: str | None
    report_no: str | None
    action_status: ActionStatus | None
    company_id: str | None
    company_name: str | None
    location_id: str | None
    location_name: str | None
    time_zone: str | None
    checklist_id: str | None
    checklist_name: str | None


class MediaDetail(MediaItem):
    answer: str | None
    comment: str | None
    percentage: float | None
    department_ids: list[str]
    tag_ids: list[str]
    audit_date: date | None
    auditor_id: str | None
    auditor_name: str | None
    submitted_at: datetime | None


class Counts(_Camel):
    all: int
    photo: int
    video: int
    document: int


class MediaPage(_Camel):
    items: list[MediaItem]
    total: int
    page: int
    page_size: int
    counts: Counts = Field(description="Matches per tab, with every other filter applied")


class Named(_Camel):
    id: str
    name: str


class Facets(_Camel):
    companies: list[Named]
    locations: list[Named]
    checklists: list[Named]
    people: list[Named] = Field(description="Who captured or uploaded files, and auditors")
    questions: list[Named]
    department_ids: list[str]
    tag_ids: list[str]


class MediaLink(_Camel):
    url: str
    expires_in: int = Field(description="Seconds the link stays valid")


_ITEM_COLUMNS = [*MediaItem.model_fields]
_DETAIL_COLUMNS = [*MediaDetail.model_fields]


def _columns(names: list[str]) -> sql.Composable:
    return sql.SQL(", ").join(sql.SQL("m.{}").format(sql.Identifier(n)) for n in names)


def _like(text: str) -> str:
    escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def _any(column: str, values: list[str]) -> sql.Composable:
    return sql.SQL("m.{}::text = ANY({})").format(sql.Identifier(column), sql.Literal(values))


def _overlap(column: str, values: list[str]) -> sql.Composable:
    return sql.SQL("m.{} && {}::text[]").format(sql.Identifier(column), sql.Literal(values))


def _ids(values: list[str], what: str) -> list[str]:
    out = []
    for value in values:
        v = value.strip().lower()
        if len(v) != 32 or any(ch not in "0123456789abcdef" for ch in v):
            raise ApiError(422, "invalid_filter", f"{what} must be 32-character ids")
        out.append(v)
    return out


def _local_day() -> sql.Composable:
    return sql.SQL("(m.captured_at AT TIME ZONE coalesce(m.time_zone, 'UTC'))::date")


def _filters(
    ctx: MediaContext,
    *,
    q: str | None,
    source: Source | None,
    date_from: date | None,
    date_to: date | None,
    report_no: str | None,
    company_ids: list[str],
    location_ids: list[str],
    checklist_ids: list[str],
    department_ids: list[str],
    question_ids: list[str],
    tag_ids: list[str],
    captured_by: list[str],
    auditor_ids: list[str],
    action_statuses: list[ActionStatus],
    failed_only: bool,
    has_comment: bool,
    score_min: float | None,
    score_max: float | None,
    answer: str | None,
) -> list[sql.Composable]:
    where: list[sql.Composable] = [sql.SQL("m.removed_at IS NULL"), ctx.visible_sql(VIEW)]
    if q and q.strip():
        pattern = sql.Literal(_like(q.strip()))
        where.append(
            sql.SQL(
                "(m.file_name ILIKE {p} OR m.question_text ILIKE {p} OR m.record_title ILIKE {p}"
                " OR m.report_no ILIKE {p} OR m.comment ILIKE {p})"
            ).format(p=pattern)
        )
    if source:
        where.append(sql.SQL("m.source = {}").format(sql.Literal(source)))
    if date_from and date_to and date_from > date_to:
        raise ApiError(422, "invalid_filter", "The start date is after the end date")
    if date_from:
        where.append(sql.SQL("{} >= {}").format(_local_day(), sql.Literal(date_from)))
    if date_to:
        where.append(sql.SQL("{} <= {}").format(_local_day(), sql.Literal(date_to)))
    if report_no and report_no.strip():
        where.append(sql.SQL("m.report_no ILIKE {}").format(sql.Literal(_like(report_no.strip()))))
    for column, values, what in (
        ("company_id", company_ids, "companyId"),
        ("location_id", location_ids, "locationId"),
        ("checklist_id", checklist_ids, "checklistId"),
        ("question_id", question_ids, "questionId"),
        ("captured_by", captured_by, "capturedBy"),
        ("auditor_id", auditor_ids, "auditorId"),
    ):
        if values:
            where.append(_any(column, _ids(values, what)))
    if department_ids:
        where.append(_overlap("department_ids", _ids(department_ids, "departmentId")))
    if tag_ids:
        where.append(_overlap("tag_ids", _ids(tag_ids, "tagId")))
    if action_statuses:
        where.append(_any("action_status", list(action_statuses)))
    if failed_only:
        where.append(sql.SQL("m.failed"))
    if has_comment:
        where.append(sql.SQL("m.has_comment"))
    if score_min is not None and score_max is not None and score_min > score_max:
        raise ApiError(422, "invalid_filter", "The lowest score is above the highest")
    if score_min is not None:
        where.append(sql.SQL("m.percentage >= {}").format(sql.Literal(score_min)))
    if score_max is not None:
        where.append(sql.SQL("m.percentage <= {}").format(sql.Literal(score_max)))
    if answer and answer.strip():
        where.append(sql.SQL("m.answer ILIKE {}").format(sql.Literal(_like(answer.strip()))))
    return where


@router.get(
    "/items",
    response_model=MediaPage,
    response_model_by_alias=True,
    summary="Gallery items in scope, with tabs, sort, search and filters (FR-009-09, 10)",
)
async def list_items(
    ctx: Context,
    tab: Literal["all", "photo", "video", "document"] = "all",
    sort: Literal["newest", "oldest"] = "newest",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(alias="pageSize", ge=1, le=100)] = 24,
    q: Annotated[
        str | None,
        Query(max_length=200, description="File name, question, comment, title or report"),
    ] = None,
    source: Source | None = None,
    date_from: Annotated[date | None, Query(alias="dateFrom")] = None,
    date_to: Annotated[date | None, Query(alias="dateTo")] = None,
    report_no: Annotated[str | None, Query(alias="reportNo", max_length=64)] = None,
    company_id: Annotated[list[str] | None, Query(alias="companyId", max_length=100)] = None,
    location_id: Annotated[list[str] | None, Query(alias="locationId", max_length=100)] = None,
    checklist_id: Annotated[list[str] | None, Query(alias="checklistId", max_length=100)] = None,
    department_id: Annotated[list[str] | None, Query(alias="departmentId", max_length=100)] = None,
    question_id: Annotated[list[str] | None, Query(alias="questionId", max_length=100)] = None,
    tag_id: Annotated[list[str] | None, Query(alias="tagId", max_length=100)] = None,
    captured_by: Annotated[list[str] | None, Query(alias="capturedBy", max_length=100)] = None,
    auditor_id: Annotated[list[str] | None, Query(alias="auditorId", max_length=100)] = None,
    action_status: Annotated[
        list[ActionStatus] | None, Query(alias="actionStatus", max_length=5)
    ] = None,
    failed_only: Annotated[bool, Query(alias="failedOnly")] = False,
    has_comment: Annotated[bool, Query(alias="hasComment")] = False,
    score_min: Annotated[float | None, Query(alias="scoreMin", ge=0, le=100)] = None,
    score_max: Annotated[float | None, Query(alias="scoreMax", ge=0, le=100)] = None,
    answer: Annotated[str | None, Query(max_length=200)] = None,
) -> MediaPage:
    where = _filters(
        ctx,
        q=q,
        source=source,
        date_from=date_from,
        date_to=date_to,
        report_no=report_no,
        company_ids=company_id or [],
        location_ids=location_id or [],
        checklist_ids=checklist_id or [],
        department_ids=department_id or [],
        question_ids=question_id or [],
        tag_ids=tag_id or [],
        captured_by=captured_by or [],
        auditor_ids=auditor_id or [],
        action_statuses=action_status or [],
        failed_only=failed_only,
        has_comment=has_comment,
        score_min=score_min,
        score_max=score_max,
        answer=answer,
    )
    condition = sql.SQL(" AND ").join(where)
    await ctx.cur.execute(
        sql.SQL(
            "SELECT count(*) AS all, count(*) FILTER (WHERE m.kind = 'photo') AS photo,"
            " count(*) FILTER (WHERE m.kind = 'video') AS video,"
            " count(*) FILTER (WHERE m.kind = 'document') AS document"
            " FROM media.items m WHERE {}"
        ).format(condition)
    )
    counts = Counts(**(await ctx.cur.fetchone()))
    if tab != "all":
        condition = sql.SQL("{} AND m.kind = {}").format(condition, sql.Literal(tab))
    order = sql.SQL("DESC" if sort == "newest" else "ASC")
    await ctx.cur.execute(
        sql.SQL(
            "SELECT {cols} FROM media.items m WHERE {where}"
            " ORDER BY m.captured_at {order}, m.id {order} LIMIT {limit} OFFSET {offset}"
        ).format(
            cols=_columns(_ITEM_COLUMNS),
            where=condition,
            order=order,
            limit=sql.Literal(page_size),
            offset=sql.Literal((page - 1) * page_size),
        )
    )
    rows = await ctx.cur.fetchall()
    return MediaPage(
        items=[MediaItem(**r) for r in rows],
        total=counts.all if tab == "all" else getattr(counts, tab),
        page=page,
        page_size=page_size,
        counts=counts,
    )


async def _named(ctx: MediaContext, id_col: str, name_col: str, where: sql.Composable) -> list:
    await ctx.cur.execute(
        sql.SQL(
            "SELECT DISTINCT ON (m.{i}) m.{i} AS id, m.{n} AS name FROM media.items m"
            " WHERE {w} AND m.{i} IS NOT NULL AND m.{n} IS NOT NULL"
            " ORDER BY m.{i}, m.event_at DESC LIMIT {limit}"
        ).format(
            i=sql.Identifier(id_col),
            n=sql.Identifier(name_col),
            w=where,
            limit=sql.Literal(FACET_LIMIT),
        )
    )
    rows = [Named(id=r["id"], name=r["name"]) for r in await ctx.cur.fetchall()]
    return sorted(rows, key=lambda r: (r.name.lower(), r.id))


async def _unnest(ctx: MediaContext, column: str, where: sql.Composable) -> list[str]:
    await ctx.cur.execute(
        sql.SQL(
            "SELECT DISTINCT unnest(m.{c}) AS id FROM media.items m WHERE {w}"
            " ORDER BY 1 LIMIT {limit}"
        ).format(c=sql.Identifier(column), w=where, limit=sql.Literal(FACET_LIMIT))
    )
    return [r["id"] for r in await ctx.cur.fetchall()]


@router.get(
    "/facets",
    response_model=Facets,
    response_model_by_alias=True,
    summary="Filter choices drawn from the gallery items in scope",
)
async def facets(ctx: Context) -> Facets:
    where = sql.SQL("m.removed_at IS NULL AND {}").format(ctx.visible_sql(VIEW))
    people = {
        p.id: p
        for p in [
            *await _named(ctx, "captured_by", "captured_by_name", where),
            *await _named(ctx, "auditor_id", "auditor_name", where),
        ]
    }
    return Facets(
        companies=await _named(ctx, "company_id", "company_name", where),
        locations=await _named(ctx, "location_id", "location_name", where),
        checklists=await _named(ctx, "checklist_id", "checklist_name", where),
        people=sorted(people.values(), key=lambda r: (r.name.lower(), r.id)),
        questions=await _named(ctx, "question_id", "question_text", where),
        department_ids=await _unnest(ctx, "department_ids", where),
        tag_ids=await _unnest(ctx, "tag_ids", where),
    )


async def _item(ctx: MediaContext, item_id: str) -> dict[str, Any]:
    await ctx.cur.execute(
        sql.SQL("SELECT {cols} FROM media.items m WHERE m.id = {id} AND {where}").format(
            cols=_columns(_DETAIL_COLUMNS),
            id=sql.Literal(path_id(item_id)),
            where=sql.SQL("m.removed_at IS NULL AND {}").format(ctx.visible_sql(VIEW)),
        )
    )
    row = await ctx.cur.fetchone()
    if row is None:
        raise ApiError(404, "not_found", "Media item not found")
    return row


@router.get(
    "/items/{item_id}",
    response_model=MediaDetail,
    response_model_by_alias=True,
    summary="One gallery item with its record, question, answer and comment (FR-009-11)",
)
async def get_item(ctx: Context, item_id: str) -> MediaDetail:
    row = await _item(ctx, item_id)
    pct = row["percentage"]
    return MediaDetail(**{**row, "percentage": None if pct is None else float(pct)})


@router.get(
    "/items/{item_id}/link",
    response_model=MediaLink,
    response_model_by_alias=True,
    summary="A 5 minute link to the file, from the service that keeps it (FR-009-11)",
)
async def item_link(ctx: Context, item_id: str, request: Request) -> MediaLink:
    row = await _item(ctx, item_id)
    owners: Owners = request.app.state.owners
    url = await owners.link(SOURCES[row["source"]], ctx.tenant_id, row["id"])
    if url is None:
        raise ApiError(404, "not_found", "This file is no longer available")
    return MediaLink(url=url, expires_in=LINK_SECONDS)
