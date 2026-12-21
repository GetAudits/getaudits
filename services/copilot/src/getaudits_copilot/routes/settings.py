"""AI settings: the tenant's switch, the notice and the month's usage (feature 010 T2; FR-010-01,
02, 04; AC-010-01, 07; plan A9, A10).

`GET /ai-status` tells any signed-in person whether AI is on, so the remotes show or hide the AI
tiles and menu item. The settings page reads and changes the switch with configuration access
(`feat:ai_settings`). Turning AI on needs the notice version the administrator was shown;
acceptance and every change are written to the activity log, which feeds the audit trail.
Turning AI off stops every AI route at once (`ensure_ai_on`); nothing already saved changes.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi import APIRouter, Request
from getaudits_shared import outbox
from getaudits_shared.activity import write_activity
from getaudits_shared.ai import SETTING_CHANGED
from getaudits_shared.errors import ApiError
from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel

from getaudits_copilot import notice
from getaudits_copilot.access import (
    AI_SETTINGS,
    SETTINGS_EDIT,
    SETTINGS_VIEW,
    Context,
    CopilotContext,
)
from getaudits_copilot.usage import read_usage

router = APIRouter(tags=["ai settings"])


class Camel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class AiStatusOut(Camel):
    enabled: bool


class UsageOut(Camel):
    used: int
    allowance: int
    remaining: int
    resets_at: datetime


class AiSettingsOut(Camel):
    enabled: bool
    provider: str
    region: str
    notice_version: str
    notice: list[str]
    accepted_version: str | None = None
    accepted_by: str | None = None
    accepted_at: datetime | None = None
    usage: UsageOut


class AiSettingsIn(Camel):
    enabled: bool
    # The notice version shown to the administrator; required to turn AI on.
    notice_version: str | None = None


async def _row(ctx: CopilotContext) -> dict[str, Any] | None:
    await ctx.cur.execute(
        "SELECT enabled, notice_version, accepted_by, accepted_at FROM copilot.ai_settings"
    )
    return await ctx.cur.fetchone()


def _on(row: dict | None) -> bool:
    """AI is on only while the notice accepted is the current one: a changed notice must be
    accepted again (FR-010-01; CodeAnt on #427)."""
    return bool(row and row["enabled"] and row["notice_version"] == notice.VERSION)


async def ai_enabled(ctx: CopilotContext) -> bool:
    return _on(await _row(ctx))


async def ensure_ai_on(ctx: CopilotContext) -> None:
    """FR-010-02: every route that uses a model answers 403 `ai_disabled` while AI is off."""
    if not await ai_enabled(ctx):
        raise ApiError(403, "ai_disabled", "AI features are turned off for this organisation.")


def _region(request: Request) -> str:
    return request.app.state.ai_region


async def _settings_out(ctx: CopilotContext, request: Request) -> AiSettingsOut:
    row = await _row(ctx)
    usage = await read_usage(ctx.cur, ctx.now, request.app.state.monthly_tokens)
    region = _region(request)
    return AiSettingsOut(
        enabled=_on(row),
        provider="Amazon Bedrock (models by Anthropic)",
        region=region,
        notice_version=notice.VERSION,
        notice=notice.notice_text(region),
        accepted_version=row["notice_version"] if row else None,
        accepted_by=row["accepted_by"] if row else None,
        accepted_at=row["accepted_at"] if row else None,
        usage=UsageOut(
            used=usage.used,
            allowance=usage.allowance,
            remaining=usage.remaining,
            resets_at=usage.resets_at,
        ),
    )


@router.get(
    "/ai-status",
    response_model=AiStatusOut,
    response_model_by_alias=True,
    summary="Whether AI features are on for the caller's organisation",
)
async def ai_status(ctx: Context) -> AiStatusOut:
    return AiStatusOut(enabled=await ai_enabled(ctx))


@router.get(
    "/ai-settings",
    response_model=AiSettingsOut,
    response_model_by_alias=True,
    summary="The AI switch, the notice to accept and this month's usage",
)
async def get_ai_settings(ctx: Context, request: Request) -> AiSettingsOut:
    ctx.require(AI_SETTINGS, SETTINGS_VIEW)
    return await _settings_out(ctx, request)


@router.put(
    "/ai-settings",
    response_model=AiSettingsOut,
    response_model_by_alias=True,
    summary="Turn AI on (accepting the notice) or off",
)
async def put_ai_settings(body: AiSettingsIn, ctx: Context, request: Request) -> AiSettingsOut:
    ctx.require(AI_SETTINGS, SETTINGS_EDIT)
    if body.enabled and body.notice_version != notice.VERSION:
        raise ApiError(
            409,
            "notice_not_accepted",
            "Read and accept the current AI notice to turn AI on.",
        )
    await ctx.cur.execute(
        "SELECT enabled, notice_version, accepted_by, accepted_at FROM copilot.ai_settings"
        " FOR UPDATE"
    )
    before = await ctx.cur.fetchone()
    # Nothing to do only when the state asked for is already in place: on means the current
    # notice was accepted, so a newer notice is recorded even while AI is on.
    unchanged = _on(before) if body.enabled else not (before and before["enabled"])
    if unchanged:
        return await _settings_out(ctx, request)
    user = ctx.grant.user_id
    if body.enabled:
        await ctx.cur.execute(
            "INSERT INTO copilot.ai_settings (tenant_id, enabled, notice_version, accepted_by,"
            " accepted_at, updated_by, updated_at) VALUES (%s, true, %s, %s, %s, %s, %s)"
            " ON CONFLICT (tenant_id) DO UPDATE SET enabled = true,"
            " notice_version = EXCLUDED.notice_version, accepted_by = EXCLUDED.accepted_by,"
            " accepted_at = EXCLUDED.accepted_at, updated_by = EXCLUDED.updated_by,"
            " updated_at = EXCLUDED.updated_at",
            (ctx.tenant_id, notice.VERSION, user, ctx.now, user, ctx.now),
        )
    else:
        await ctx.cur.execute(
            "INSERT INTO copilot.ai_settings (tenant_id, enabled, updated_by, updated_at)"
            " VALUES (%s, false, %s, %s) ON CONFLICT (tenant_id) DO UPDATE SET enabled = false,"
            " updated_by = EXCLUDED.updated_by, updated_at = EXCLUDED.updated_at",
            (ctx.tenant_id, user, ctx.now),
        )
    after: dict[str, Any] = {"enabled": body.enabled}
    if body.enabled:
        after |= {"noticeVersion": notice.VERSION, "acceptedAt": ctx.now.isoformat()}
    await write_activity(
        ctx.cur,
        tenant_id=ctx.tenant_id,
        user_id=user,
        user_name=ctx.grant.user_name,
        action="update",
        entity_type="ai_setting",
        entity_id=ctx.tenant_id,
        before={
            "enabled": _on(before),
            "noticeVersion": before["notice_version"] if before else None,
        },
        after=after,
        request_id=ctx.request_id,
        schema="copilot",
    )
    # Platform keeps the switch for `/me` (T9, FR-010-02), in the same transaction.
    await outbox.enqueue(
        ctx.cur,
        "copilot",
        SETTING_CHANGED,
        {
            "enabled": body.enabled,
            "notice_version": notice.VERSION if body.enabled else None,
            "changed_at": ctx.now.isoformat(),
        },
        producer="copilot",
        at=ctx.now,
    )
    return await _settings_out(ctx, request)
