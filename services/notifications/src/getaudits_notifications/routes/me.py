"""The signed-in person's own notifications (006 T25; FR-006-36, 39, 40; AC-006-13).

No action is needed: every person reads and changes only their own rows (the grant's user id).

- In-app list, newest first, unread marked; items older than 90 days are not shown (the sweeper
  removes them); mark one or all read; the unread count the host polls (plan A21).
- Preferences: the system notifications an administrator left on and marked user controlled;
  a person turns them off or on again for themselves.
- Broadcasts: the banners due now for this person. A `once` broadcast shows until the person
  acknowledges it; a `daily` one shows again each day (UTC) until it ends, and acknowledging
  hides it for that day. Audiences by role or location are checked with the platform; while the
  platform cannot be reached those banners are left out rather than shown to the wrong people.
"""

from datetime import datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from getaudits_shared.errors import ApiError
from getaudits_shared.pagination import Page, PageParams
from psycopg import sql

from getaudits_notifications.access import Context, path_id
from getaudits_notifications.internal import Platform
from getaudits_notifications.notices import SYSTEM, system_setting
from getaudits_notifications.routes.common import Camel, CamelIn

router = APIRouter(prefix="/me", tags=["my notifications"])
KEPT = timedelta(days=90)


class ItemOut(Camel):
    id: str
    key: str
    title: str
    body: str | None
    link: str | None
    read: bool
    created_at: datetime


class CountOut(Camel):
    count: int


class UpdatedOut(Camel):
    updated: int


class PreferenceOut(Camel):
    key: str
    feature: str
    name: str
    when: str
    on: bool


class PreferenceList(Camel):
    items: list[PreferenceOut]


class PreferenceIn(CamelIn):
    on: bool


class BannerOut(Camel):
    id: str
    message: str
    frequency: str
    starts_at: datetime
    ends_at: datetime


class BannerList(Camel):
    items: list[BannerOut]


def _item(row: dict) -> ItemOut:
    return ItemOut.model_validate({**row, "read": row["read_at"] is not None})


@router.get("/notifications", response_model=Page[ItemOut], response_model_by_alias=True)
async def my_notifications(
    ctx: Context, params: Annotated[PageParams, Depends()], unread: bool = False
) -> Page[ItemOut]:
    parts = [sql.SQL("user_id = %s AND created_at >= %s")]
    if unread:
        parts.append(sql.SQL("read_at IS NULL"))
    where = sql.SQL(" AND ").join(parts)
    args = (ctx.user_id, ctx.now - KEPT)
    await ctx.cur.execute(
        sql.SQL("SELECT count(*) AS n FROM notifications.items WHERE {}").format(where), args
    )
    total = (await ctx.cur.fetchone())["n"]
    await ctx.cur.execute(
        sql.SQL(
            "SELECT id, key, title, body, link, read_at, created_at FROM notifications.items"
            " WHERE {} ORDER BY created_at DESC, id DESC LIMIT %s OFFSET %s"
        ).format(where),
        (*args, params.size, params.offset),
    )
    return Page.build([_item(r) for r in await ctx.cur.fetchall()], total, params)


@router.get("/unread-count", response_model=CountOut, response_model_by_alias=True)
async def unread_count(ctx: Context) -> CountOut:
    await ctx.cur.execute(
        "SELECT count(*) AS n FROM notifications.items"
        " WHERE user_id = %s AND read_at IS NULL AND created_at >= %s",
        (ctx.user_id, ctx.now - KEPT),
    )
    return CountOut(count=(await ctx.cur.fetchone())["n"])


@router.post("/notifications/{item_id}/read", response_model=ItemOut, response_model_by_alias=True)
async def mark_read(ctx: Context, item_id: str) -> ItemOut:
    item_id = path_id(item_id, "Notification")
    await ctx.cur.execute(
        "UPDATE notifications.items SET read_at = COALESCE(read_at, %s)"
        " WHERE id = %s AND user_id = %s"
        " RETURNING id, key, title, body, link, read_at, created_at",
        (ctx.now, item_id, ctx.user_id),
    )
    row = await ctx.cur.fetchone()
    if row is None:
        raise ApiError(404, "not_found", "Notification not found")
    return _item(row)


@router.post("/notifications/read-all", response_model=UpdatedOut, response_model_by_alias=True)
async def mark_all_read(ctx: Context) -> UpdatedOut:
    await ctx.cur.execute(
        "UPDATE notifications.items SET read_at = %s"
        " WHERE user_id = %s AND read_at IS NULL AND created_at >= %s",
        (ctx.now, ctx.user_id, ctx.now - KEPT),
    )
    return UpdatedOut(updated=ctx.cur.rowcount or 0)


async def _preferences(ctx) -> list[PreferenceOut]:
    await ctx.cur.execute(
        "SELECT key FROM notifications.preferences WHERE user_id = %s AND off", (ctx.user_id,)
    )
    off = {r["key"] for r in await ctx.cur.fetchall()}
    out = []
    for key, (feature, name, when) in SYSTEM.items():
        setting = await system_setting(ctx.cur, key)
        if setting.enabled and setting.channels and setting.user_controlled:
            out.append(
                PreferenceOut(key=key, feature=feature, name=name, when=when, on=key not in off)
            )
    return out


@router.get("/preferences", response_model=PreferenceList, response_model_by_alias=True)
async def my_preferences(ctx: Context) -> PreferenceList:
    return PreferenceList(items=await _preferences(ctx))


@router.put("/preferences/{key}", response_model=PreferenceOut, response_model_by_alias=True)
async def set_preference(ctx: Context, key: str, body: PreferenceIn) -> PreferenceOut:
    if key not in SYSTEM:
        raise ApiError(404, "not_found", "Notification not found")
    setting = await system_setting(ctx.cur, key)
    if not setting.user_controlled:
        raise ApiError(409, "not_user_controlled", "Your administrator decides this notification")
    await ctx.cur.execute(
        "INSERT INTO notifications.preferences (tenant_id, user_id, key, off, updated_at)"
        " VALUES (%s, %s, %s, %s, %s) ON CONFLICT (tenant_id, user_id, key)"
        " DO UPDATE SET off = EXCLUDED.off, updated_at = EXCLUDED.updated_at",
        (ctx.tenant_id, ctx.user_id, key, not body.on, ctx.now),
    )
    feature, name, when = SYSTEM[key]
    return PreferenceOut(key=key, feature=feature, name=name, when=when, on=body.on)


def _due(row: dict, now: datetime) -> bool:
    acked = row["acknowledged_at"]
    if acked is None:
        return True
    return row["frequency"] == "daily" and acked.date() < now.date()


@router.get("/broadcasts", response_model=BannerList, response_model_by_alias=True)
async def my_broadcasts(ctx: Context, request: Request) -> BannerList:
    await ctx.cur.execute(
        "SELECT b.id, b.message, b.frequency, b.starts_at, b.ends_at, b.audience,"
        " k.acknowledged_at FROM notifications.broadcasts b"
        " LEFT JOIN notifications.broadcast_acks k"
        "   ON k.broadcast_id = b.id AND k.user_id = %s"
        " WHERE NOT b.archived AND b.starts_at <= %s AND b.ends_at > %s"
        " ORDER BY b.starts_at, b.id",
        (ctx.user_id, ctx.now, ctx.now),
    )
    platform: Platform = request.app.state.platform
    out = []
    for row in await ctx.cur.fetchall():
        if not _due(row, ctx.now):
            continue
        audience = row["audience"] or {}
        roles, locations = audience.get("roles") or [], audience.get("location_ids") or []
        if roles or locations:
            try:
                member = await platform.audience(
                    ctx.tenant_id, roles=roles, location_ids=locations, user_id=ctx.user_id
                )
            except ApiError:
                continue
            if ctx.user_id not in member:
                continue
        out.append(BannerOut.model_validate(row))
    return BannerList(items=out)


@router.post("/broadcasts/{broadcast_id}/acknowledge", status_code=204)
async def acknowledge(ctx: Context, broadcast_id: str) -> None:
    broadcast_id = path_id(broadcast_id, "Broadcast")
    await ctx.cur.execute(
        "SELECT archived FROM notifications.broadcasts WHERE id = %s", (broadcast_id,)
    )
    row = await ctx.cur.fetchone()
    if row is None or row["archived"]:
        raise ApiError(404, "not_found", "Broadcast not found")
    await ctx.cur.execute(
        "INSERT INTO notifications.broadcast_acks (tenant_id, broadcast_id, user_id,"
        " acknowledged_at) VALUES (%s, %s, %s, %s) ON CONFLICT (tenant_id, broadcast_id, user_id)"
        " DO UPDATE SET acknowledged_at = EXCLUDED.acknowledged_at",
        (ctx.tenant_id, broadcast_id, ctx.user_id, ctx.now),
    )
