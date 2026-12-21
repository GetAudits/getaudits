"""Media reports: ask for one, list them, read one and download it (009 T9; FR-009-12;
AC-009-05; plan A8).

Asking needs `media:portal:create`, and every chosen item must be in the gallery and in the
caller's scope; at most 200 items. The report is queued and the media consumer makes it. Each
person lists their own reports: a report shows items from its maker's scope, which may reach
further than another person's. A ready report downloads through a 5 minute link for 30 days
from when it was asked for.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Query, Request
from getaudits_shared import outbox
from getaudits_shared.activity import write_activity
from getaudits_shared.blobs import BlobStore
from getaudits_shared.errors import ApiError
from getaudits_shared.ids import new_id
from psycopg import sql
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator
from pydantic.alias_generators import to_camel

from getaudits_media.access import CREATE, VIEW, Context, MediaContext, path_id

router = APIRouter(tags=["media reports"])

MAX_ITEMS = 200
KEEP_DAYS = 30
LINK_SECONDS = 300
PRODUCER = "media"
Hex = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{32}$")]
Status = Literal["queued", "ready", "failed", "expired"]


class _Camel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class FilterUsed(_Camel):
    label: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
    value: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]


class ReportIn(_Camel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")

    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    item_ids: list[Hex] = Field(min_length=1, description=f"1 to {MAX_ITEMS} gallery items")
    filters: list[FilterUsed] = Field(
        default_factory=list, max_length=30, description="The filters shown, for the cover"
    )

    @field_validator("item_ids")
    @classmethod
    def _unique(cls, value: list[str]) -> list[str]:
        if len(set(value)) != len(value):
            raise ValueError("an item is chosen twice")
        return value


class ReportOut(_Camel):
    id: str
    title: str
    status: Status
    item_count: int = Field(description="Items asked for, or items in the PDF once made")
    pages: int | None
    size: int | None
    error: str | None
    filters: list[FilterUsed]
    created_by_name: str | None
    created_at: datetime
    finished_at: datetime | None
    expires_at: datetime


class ReportPage(_Camel):
    items: list[ReportOut]
    total: int


class ReportLink(_Camel):
    url: str
    expires_in: int = Field(description="Seconds the link stays valid")


def _out(row: dict[str, Any], now: datetime) -> ReportOut:
    status = "expired" if row["expires_at"] <= now else row["status"]
    return ReportOut(
        id=row["id"],
        title=row["title"],
        status=status,
        item_count=row["item_count"] if row["item_count"] is not None else len(row["item_ids"]),
        pages=row["pages"],
        size=row["size"],
        error=row["error"],
        filters=[FilterUsed(**f) for f in row["filters"]],
        created_by_name=row["created_by_name"],
        created_at=row["created_at"],
        finished_at=row["finished_at"],
        expires_at=row["expires_at"],
    )


async def _own(ctx: MediaContext, report_id: str) -> dict[str, Any]:
    ctx.require(VIEW)
    await ctx.cur.execute(
        "SELECT * FROM media.reports WHERE id = %s AND created_by = %s",
        (path_id(report_id, "Media report"), ctx.grant.user_id),
    )
    row = await ctx.cur.fetchone()
    if row is None:
        raise ApiError(404, "not_found", "Media report not found")
    return row


@router.post(
    "/reports",
    status_code=202,
    response_model=ReportOut,
    response_model_by_alias=True,
    summary="Ask for a media report of up to 200 chosen items (FR-009-12)",
)
async def create_report(ctx: Context, body: ReportIn) -> ReportOut:
    ctx.require(CREATE)
    if len(body.item_ids) > MAX_ITEMS:
        raise ApiError(
            422, "too_many_items", f"Choose at most {MAX_ITEMS} items for one media report"
        )
    await ctx.cur.execute(
        sql.SQL(
            "SELECT m.id FROM media.items m WHERE m.id = ANY({ids}) AND m.removed_at IS NULL"
            " AND {visible}"
        ).format(ids=sql.Literal(body.item_ids), visible=ctx.visible_sql(VIEW))
    )
    found = {r["id"] for r in await ctx.cur.fetchall()}
    missing = [i for i in body.item_ids if i not in found]
    if missing:
        raise ApiError(
            422,
            "items_unavailable",
            f"{len(missing)} chosen item{'s are' if len(missing) != 1 else ' is'}"
            " no longer in the gallery or not in your scope",
        )
    report_id = new_id()
    filters = [f.model_dump() for f in body.filters]
    row = {
        "tenant_id": ctx.tenant_id,
        "id": report_id,
        "title": body.title,
        "item_ids": body.item_ids,
        "filters": Jsonb(filters),
        "created_by": ctx.grant.user_id,
        "created_by_name": ctx.grant.user_name,
        "created_at": ctx.now,
        "expires_at": ctx.now + timedelta(days=KEEP_DAYS),
    }
    await ctx.cur.execute(
        "INSERT INTO media.reports (tenant_id, id, title, item_ids, filters, created_by,"
        " created_by_name, created_at, expires_at) VALUES (%(tenant_id)s, %(id)s, %(title)s,"
        " %(item_ids)s, %(filters)s, %(created_by)s, %(created_by_name)s, %(created_at)s,"
        " %(expires_at)s) RETURNING *",
        row,
    )
    saved = await ctx.cur.fetchone()
    await write_activity(
        ctx.cur,
        tenant_id=ctx.tenant_id,
        user_id=ctx.grant.user_id,
        user_name=ctx.grant.user_name,
        action="create",
        entity_type="media_report",
        entity_id=report_id,
        before=None,
        after={"title": body.title, "item_ids": body.item_ids, "filters": filters},
        request_id=ctx.request_id,
        schema="media",
    )
    await outbox.enqueue(
        ctx.cur,
        "media",
        "media.report_requested",
        {"report_id": report_id},
        producer=PRODUCER,
    )
    return _out(saved, ctx.now)


@router.get(
    "/reports",
    response_model=ReportPage,
    response_model_by_alias=True,
    summary="The caller's media reports, newest first (FR-009-12)",
)
async def list_reports(
    ctx: Context,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(alias="pageSize", ge=1, le=100)] = 25,
) -> ReportPage:
    ctx.require(VIEW)
    await ctx.cur.execute(
        "SELECT count(*) AS n FROM media.reports WHERE created_by = %s", (ctx.grant.user_id,)
    )
    total = (await ctx.cur.fetchone())["n"]
    await ctx.cur.execute(
        "SELECT * FROM media.reports WHERE created_by = %s ORDER BY created_at DESC, id DESC"
        " LIMIT %s OFFSET %s",
        (ctx.grant.user_id, page_size, (page - 1) * page_size),
    )
    rows = await ctx.cur.fetchall()
    return ReportPage(items=[_out(r, ctx.now) for r in rows], total=total)


@router.get(
    "/reports/{report_id}",
    response_model=ReportOut,
    response_model_by_alias=True,
    summary="One of the caller's media reports",
)
async def get_report(ctx: Context, report_id: str) -> ReportOut:
    return _out(await _own(ctx, report_id), ctx.now)


@router.get(
    "/reports/{report_id}/link",
    response_model=ReportLink,
    response_model_by_alias=True,
    summary="A 5 minute link to a ready media report's PDF",
)
async def report_link(ctx: Context, report_id: str, request: Request) -> ReportLink:
    row = await _own(ctx, report_id)
    if row["expires_at"] <= ctx.now:
        raise ApiError(410, "expired", "This media report is older than 30 days; make it again")
    if row["status"] != "ready":
        raise ApiError(409, "not_ready", "This media report is not ready")
    store: BlobStore | None = request.app.state.files
    if store is None:
        raise ApiError(503, "storage_unavailable", "The media report store is not configured")
    name = f"{row['title'][:80]}.pdf".replace("/", "-").replace("\\", "-")
    return ReportLink(
        url=store.link(row["storage_key"], name, "application/pdf"), expires_in=LINK_SECONDS
    )
