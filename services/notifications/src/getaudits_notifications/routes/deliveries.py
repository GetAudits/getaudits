"""Delivery log and channels (006 T25; FR-006-37, 38).

The delivery log lists every notification sent (time, notification, recipient, channel, status
with the reason), filtered by feature, channel, status and period (last 7, 30 or 90 days),
searched by recipient or notification, newest first, with a CSV of the same rows. Channels show
email and in-app with how many enabled notifications use each and whether each is on for the
tenant (in-app always; email when the service has an email transport). Both need
`notification_setting:portal:view`.
"""

from datetime import datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request, Response
from getaudits_shared.csvexport import MAX_ROWS, csv_text
from getaudits_shared.errors import ApiError
from getaudits_shared.pagination import Page, PageParams
from psycopg import sql
from pydantic import BaseModel

from getaudits_notifications.access import VIEW, Context, NotificationsContext
from getaudits_notifications.notices import SYSTEM, system_setting
from getaudits_notifications.routes.common import Camel

router = APIRouter(tags=["delivery log"])

Feature = Literal["audits", "actions", "schedules", "reports", "webhooks"]
Channel = Literal["in_app", "email"]
Status = Literal["sent", "delivered", "bounced", "failed", "skipped"]
PERIODS = (7, 30, 90)
COLUMNS = sql.SQL(
    "id, created_at, key, feature, name, recipient, recipient_name, user_id, channel, status,"
    " reason"
)
EXPORT = [
    ("created_at", "Time (UTC)"),
    ("name", "Notification"),
    ("feature", "Feature"),
    ("recipient_name", "Recipient"),
    ("recipient", "Address or user"),
    ("channel", "Channel"),
    ("status", "Status"),
    ("reason", "Reason"),
]


class DeliveryFilters(BaseModel):
    feature: Feature | None = None
    channel: Channel | None = None
    status: Status | None = None
    period: int = 30
    search: Annotated[str | None, Query(max_length=200)] = None


class DeliveryOut(Camel):
    id: str
    created_at: datetime
    key: str
    feature: str
    name: str
    recipient: str
    recipient_name: str | None
    user_id: str | None
    channel: str
    status: str
    reason: str | None


class ChannelOut(Camel):
    channel: str
    enabled: bool
    notifications: int


class ChannelList(Camel):
    items: list[ChannelOut]


def _where(ctx: NotificationsContext, f: DeliveryFilters) -> tuple[sql.Composable, list]:
    if f.period not in PERIODS:
        raise ApiError(422, "invalid_period", "Choose the last 7, 30 or 90 days")
    parts = [sql.SQL("created_at >= %s")]
    args: list = [ctx.now - timedelta(days=f.period)]
    for column, value in (("feature", f.feature), ("channel", f.channel), ("status", f.status)):
        if value:
            parts.append(sql.SQL("{} = %s").format(sql.Identifier(column)))
            args.append(value)
    if f.search and f.search.strip():
        pattern = (
            "%"
            + f.search.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            + "%"
        )
        parts.append(sql.SQL("(recipient ILIKE %s OR recipient_name ILIKE %s OR name ILIKE %s)"))
        args += [pattern, pattern, pattern]
    return sql.SQL(" AND ").join(parts), args


@router.get("/deliveries", response_model=Page[DeliveryOut], response_model_by_alias=True)
async def list_deliveries(
    ctx: Context,
    filters: Annotated[DeliveryFilters, Depends()],
    params: Annotated[PageParams, Depends()],
) -> Page[DeliveryOut]:
    ctx.require(VIEW)
    where, args = _where(ctx, filters)
    await ctx.cur.execute(
        sql.SQL("SELECT count(*) AS n FROM notifications.deliveries WHERE {}").format(where), args
    )
    total = (await ctx.cur.fetchone())["n"]
    await ctx.cur.execute(
        sql.SQL(
            "SELECT {} FROM notifications.deliveries WHERE {}"
            " ORDER BY created_at DESC, id DESC LIMIT %s OFFSET %s"
        ).format(COLUMNS, where),
        [*args, params.size, params.offset],
    )
    rows = await ctx.cur.fetchall()
    return Page.build([DeliveryOut.model_validate(r) for r in rows], total, params)


@router.get(
    "/deliveries/export",
    response_class=Response,
    summary="CSV of the filtered delivery log (FR-006-37)",
    responses={200: {"content": {"text/csv": {}}}},
)
async def export_deliveries(
    ctx: Context, filters: Annotated[DeliveryFilters, Depends()]
) -> Response:
    ctx.require(VIEW)
    where, args = _where(ctx, filters)
    await ctx.cur.execute(
        sql.SQL(
            "SELECT {} FROM notifications.deliveries WHERE {}"
            " ORDER BY created_at DESC, id DESC LIMIT %s"
        ).format(COLUMNS, where),
        [*args, MAX_ROWS + 1],
    )
    rows = await ctx.cur.fetchall()
    if len(rows) > MAX_ROWS:
        raise ApiError(
            422, "too_many_rows", f"An export holds at most {MAX_ROWS} rows. Narrow the filters."
        )
    shown = ({**r, "created_at": r["created_at"].isoformat()} for r in rows)
    text = "".join(csv_text(EXPORT, shown, limit=MAX_ROWS))
    name = f"deliveries-{ctx.now:%Y%m%d}.csv"
    return Response(
        content=text.encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


@router.get("/channels", response_model=ChannelList, response_model_by_alias=True)
async def channels(ctx: Context, request: Request) -> ChannelList:
    ctx.require(VIEW)
    counts = {"in_app": 0, "email": 0}
    for key in SYSTEM:
        setting = await system_setting(ctx.cur, key)
        if setting.enabled:
            for channel in setting.channels:
                counts[channel] += 1
    await ctx.cur.execute(
        "SELECT channels FROM notifications.custom_notifications WHERE enabled AND NOT archived"
    )
    for row in await ctx.cur.fetchall():
        for channel in row["channels"]:
            counts[channel] += 1
    await ctx.cur.execute(
        "SELECT count(*) AS n FROM notifications.distribution_rules WHERE active AND NOT archived"
    )
    counts["email"] += (await ctx.cur.fetchone())["n"]
    email_on = request.app.state.mail is not None
    return ChannelList(
        items=[
            ChannelOut(channel="in_app", enabled=True, notifications=counts["in_app"]),
            ChannelOut(channel="email", enabled=email_on, notifications=counts["email"]),
        ]
    )
