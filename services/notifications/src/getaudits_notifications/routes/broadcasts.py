"""Broadcasts (006 T25; FR-006-39; AC-006-13).

An administrator posts a header message with a start and end time, a frequency (`once`: shown
until acknowledged; `daily`: shown again each day until it ends) and an audience (everyone, or
people holding chosen roles or at chosen locations). The list shows each broadcast's status and
the percentage of its audience that acknowledged it; the audience size comes from the platform,
and while the platform cannot be reached the percentage is left empty rather than guessed.
Reading needs `notification_setting:portal:view`, creating `...:create`, editing `...:edit`,
archiving and restoring `...:archive`; every change writes the activity log.
"""

from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Query, Request
from getaudits_shared.errors import ApiError
from getaudits_shared.ids import new_id
from psycopg import sql
from psycopg.types.json import Jsonb
from pydantic import AwareDatetime, Field, StringConstraints

from getaudits_notifications.access import (
    ARCHIVE,
    CREATE,
    EDIT,
    VIEW,
    Context,
    NotificationsContext,
    path_id,
)
from getaudits_notifications.internal import Platform
from getaudits_notifications.routes.common import MAX_PEOPLE, Camel, CamelIn, HexId, log

router = APIRouter(prefix="/broadcasts", tags=["broadcasts"])

COLUMNS = sql.SQL(
    "b.id, b.message, b.starts_at, b.ends_at, b.frequency, b.audience, b.archived,"
    " b.created_at, b.updated_at,"
    " (SELECT count(*) FROM notifications.broadcast_acks k WHERE k.broadcast_id = b.id)"
    " AS acknowledged"
)


class AudienceIn(CamelIn):
    """No roles and no locations: everyone."""

    roles: list[HexId] = Field(default_factory=list, max_length=MAX_PEOPLE)
    location_ids: list[HexId] = Field(default_factory=list, max_length=MAX_PEOPLE)


class BroadcastIn(CamelIn):
    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
    starts_at: AwareDatetime
    ends_at: AwareDatetime
    frequency: Literal["once", "daily"] = "once"
    audience: AudienceIn = Field(default_factory=AudienceIn)


class AudienceOut(Camel):
    roles: list[str] = Field(default_factory=list)
    location_ids: list[str] = Field(default_factory=list)


class BroadcastOut(Camel):
    id: str
    message: str
    starts_at: datetime
    ends_at: datetime
    frequency: str
    audience: AudienceOut
    archived: bool
    status: Literal["scheduled", "active", "ended", "archived"]
    acknowledged: int
    audience_size: int | None
    acknowledged_percent: float | None
    created_at: datetime
    updated_at: datetime


class BroadcastList(Camel):
    items: list[BroadcastOut]


def _status(row: dict, now: datetime) -> str:
    if row["archived"]:
        return "archived"
    if now < row["starts_at"]:
        return "scheduled"
    return "active" if now < row["ends_at"] else "ended"


class _Sizes:
    """Audience sizes for one request, one platform call per distinct audience."""

    def __init__(self, platform: Platform, tenant_id: str) -> None:
        self.platform, self.tenant_id, self.known = platform, tenant_id, {}

    async def of(self, audience: dict) -> int | None:
        roles = tuple(sorted(audience.get("roles") or []))
        locations = tuple(sorted(audience.get("location_ids") or []))
        key = (roles, locations)
        if key not in self.known:
            try:
                people = await self.platform.audience(
                    self.tenant_id, roles=list(roles), location_ids=list(locations)
                )
                self.known[key] = len(people)
            except ApiError:
                self.known[key] = None
        return self.known[key]


async def _out(row: dict, now: datetime, sizes: _Sizes) -> BroadcastOut:
    audience = row["audience"] or {}
    size = await sizes.of(audience)
    if size is None:
        percent = None
    else:
        percent = round(100 * min(row["acknowledged"], size) / size, 1) if size else 0.0
    return BroadcastOut.model_validate(
        {
            **row,
            "audience": AudienceOut(**audience),
            "status": _status(row, now),
            "audience_size": size,
            "acknowledged_percent": percent,
        }
    )


def _summary(row: dict) -> dict:
    return {
        "message": row["message"],
        "startsAt": row["starts_at"].isoformat(),
        "endsAt": row["ends_at"].isoformat(),
        "frequency": row["frequency"],
        "audience": row["audience"],
        "archived": row["archived"],
    }


def _values(body: BroadcastIn) -> tuple:
    if body.ends_at <= body.starts_at:
        raise ApiError(422, "ends_before_start", "The end must be after the start")
    audience = {
        "roles": list(dict.fromkeys(body.audience.roles)),
        "location_ids": list(dict.fromkeys(body.audience.location_ids)),
    }
    return body.message, body.starts_at, body.ends_at, body.frequency, Jsonb(audience)


async def _one(ctx: NotificationsContext, broadcast_id: str, *, lock: bool = False) -> dict:
    query = sql.SQL("SELECT {} FROM notifications.broadcasts b WHERE b.id = %s{}").format(
        COLUMNS, sql.SQL(" FOR UPDATE OF b") if lock else sql.SQL("")
    )
    await ctx.cur.execute(query, (broadcast_id,))
    row = await ctx.cur.fetchone()
    if row is None:
        raise ApiError(404, "not_found", "Broadcast not found")
    return row


def _sizes(ctx: NotificationsContext, request: Request) -> _Sizes:
    return _Sizes(request.app.state.platform, ctx.tenant_id)


@router.get("", response_model=BroadcastList, response_model_by_alias=True)
async def list_broadcasts(
    ctx: Context, request: Request, archived: Annotated[bool, Query()] = False
) -> BroadcastList:
    ctx.require(VIEW)
    await ctx.cur.execute(
        sql.SQL(
            "SELECT {} FROM notifications.broadcasts b WHERE b.archived = %s"
            " ORDER BY b.starts_at DESC, b.id LIMIT 200"
        ).format(COLUMNS),
        (archived,),
    )
    sizes = _sizes(ctx, request)
    return BroadcastList(items=[await _out(r, ctx.now, sizes) for r in await ctx.cur.fetchall()])


@router.get("/{broadcast_id}", response_model=BroadcastOut, response_model_by_alias=True)
async def get_broadcast(ctx: Context, request: Request, broadcast_id: str) -> BroadcastOut:
    ctx.require(VIEW)
    row = await _one(ctx, path_id(broadcast_id, "Broadcast"))
    return await _out(row, ctx.now, _sizes(ctx, request))


@router.post("", status_code=201, response_model=BroadcastOut, response_model_by_alias=True)
async def create_broadcast(ctx: Context, request: Request, body: BroadcastIn) -> BroadcastOut:
    ctx.require(CREATE)
    values = _values(body)
    broadcast_id = new_id()
    await ctx.cur.execute(
        "INSERT INTO notifications.broadcasts (tenant_id, id, message, starts_at, ends_at,"
        " frequency, audience, created_by, updated_by, created_at, updated_at)"
        " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
        (ctx.tenant_id, broadcast_id, *values, ctx.user_id, ctx.user_id, ctx.now, ctx.now),
    )
    row = await _one(ctx, broadcast_id)
    await log(ctx, "create", "broadcast", broadcast_id, None, _summary(row))
    return await _out(row, ctx.now, _sizes(ctx, request))


@router.put("/{broadcast_id}", response_model=BroadcastOut, response_model_by_alias=True)
async def edit_broadcast(
    ctx: Context, request: Request, broadcast_id: str, body: BroadcastIn
) -> BroadcastOut:
    ctx.require(EDIT)
    broadcast_id = path_id(broadcast_id, "Broadcast")
    before = await _one(ctx, broadcast_id, lock=True)
    if before["archived"]:
        raise ApiError(409, "archived", "Restore the broadcast before editing it")
    values = _values(body)
    await ctx.cur.execute(
        "UPDATE notifications.broadcasts SET message = %s, starts_at = %s, ends_at = %s,"
        " frequency = %s, audience = %s, updated_by = %s, updated_at = %s WHERE id = %s",
        (*values, ctx.user_id, ctx.now, broadcast_id),
    )
    row = await _one(ctx, broadcast_id)
    await log(ctx, "update", "broadcast", broadcast_id, _summary(before), _summary(row))
    return await _out(row, ctx.now, _sizes(ctx, request))


async def _set_archived(
    ctx: NotificationsContext, request: Request, broadcast_id: str, archived: bool
) -> BroadcastOut:
    ctx.require(ARCHIVE)
    broadcast_id = path_id(broadcast_id, "Broadcast")
    before = await _one(ctx, broadcast_id, lock=True)
    if before["archived"] != archived:
        await ctx.cur.execute(
            "UPDATE notifications.broadcasts SET archived = %s, updated_by = %s, updated_at = %s"
            " WHERE id = %s",
            (archived, ctx.user_id, ctx.now, broadcast_id),
        )
        row = await _one(ctx, broadcast_id)
        action = "archive" if archived else "restore"
        await log(ctx, action, "broadcast", broadcast_id, _summary(before), _summary(row))
    else:
        row = before
    return await _out(row, ctx.now, _sizes(ctx, request))


@router.post("/{broadcast_id}/archive", response_model=BroadcastOut, response_model_by_alias=True)
async def archive_broadcast(ctx: Context, request: Request, broadcast_id: str) -> BroadcastOut:
    return await _set_archived(ctx, request, broadcast_id, True)


@router.post("/{broadcast_id}/restore", response_model=BroadcastOut, response_model_by_alias=True)
async def restore_broadcast(ctx: Context, request: Request, broadcast_id: str) -> BroadcastOut:
    return await _set_archived(ctx, request, broadcast_id, False)
