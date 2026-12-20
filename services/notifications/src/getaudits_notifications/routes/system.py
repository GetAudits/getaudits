"""System notifications (006 T24; FR-006-34).

Every system notification is listed with its feature, when it fires, channels, status and
whether people may turn it off for themselves. A tenant that never changed one gets the
default: on, in-app and email, user controlled. Reading needs `notification_setting:portal:view`;
changing needs `...:edit` and writes the activity log.
"""

from typing import Literal

from fastapi import APIRouter
from getaudits_shared.errors import ApiError
from pydantic import Field

from getaudits_notifications.access import EDIT, VIEW, Context
from getaudits_notifications.notices import SYSTEM, system_setting
from getaudits_notifications.routes.common import Camel, CamelIn, log

router = APIRouter(prefix="/system-notifications", tags=["system notifications"])

Channel = Literal["in_app", "email"]


class SystemIn(CamelIn):
    enabled: bool
    channels: list[Channel] = Field(max_length=2)
    user_controlled: bool


class SystemOut(Camel):
    key: str
    feature: str
    name: str
    when: str
    enabled: bool
    channels: list[str]
    user_controlled: bool


class SystemList(Camel):
    items: list[SystemOut]


async def _out(cur, key: str) -> SystemOut:
    feature, name, when = SYSTEM[key]
    setting = await system_setting(cur, key)
    return SystemOut(
        key=key,
        feature=feature,
        name=name,
        when=when,
        enabled=setting.enabled,
        channels=list(setting.channels),
        user_controlled=setting.user_controlled,
    )


@router.get("", response_model=SystemList, response_model_by_alias=True)
async def list_system(ctx: Context) -> SystemList:
    ctx.require(VIEW)
    return SystemList(items=[await _out(ctx.cur, key) for key in SYSTEM])


@router.put("/{key}", response_model=SystemOut, response_model_by_alias=True)
async def set_system(ctx: Context, key: str, body: SystemIn) -> SystemOut:
    ctx.require(EDIT)
    if key not in SYSTEM:
        raise ApiError(404, "not_found", "System notification not found")
    channels = list(dict.fromkeys(body.channels))
    if body.enabled and not channels:
        raise ApiError(422, "no_channels", "Choose at least one channel")
    before = await _out(ctx.cur, key)
    await ctx.cur.execute(
        "INSERT INTO notifications.system_settings (tenant_id, key, enabled, channels,"
        " user_controlled, updated_by, updated_at) VALUES (%s, %s, %s, %s, %s, %s, %s)"
        " ON CONFLICT (tenant_id, key) DO UPDATE SET enabled = EXCLUDED.enabled,"
        " channels = EXCLUDED.channels, user_controlled = EXCLUDED.user_controlled,"
        " updated_by = EXCLUDED.updated_by, updated_at = EXCLUDED.updated_at",
        (ctx.tenant_id, key, body.enabled, channels, body.user_controlled, ctx.user_id, ctx.now),
    )
    after = await _out(ctx.cur, key)
    fields = ("enabled", "channels", "user_controlled")
    await log(
        ctx,
        "update",
        "system_notification",
        key,
        before.model_dump(include=set(fields)),
        after.model_dump(include=set(fields)),
    )
    return after
