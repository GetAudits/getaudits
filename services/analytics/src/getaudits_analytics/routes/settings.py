"""Analytics settings (007 T14; FR-007-29; plan A19; AC-007-12).

One row per tenant: whether audits in progress count in volume figures (default off; never in
scores). Everyone with analytics access reads it (pages need it to label figures); changing it
needs the full level. A change writes the activity log and applies on the next page load.
With 009 approvals (FR-009-04, 08): an audit pending approval never counts in scores and
counts in volume figures only with audits in progress; an approved audit counts as submitted;
a rejected audit is reopened and counts as in progress.
"""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter
from getaudits_shared.activity import write_activity
from pydantic import BaseModel, ConfigDict, Field

from getaudits_analytics.access import FULL, VIEW, AnalyticsContext, Context
from getaudits_analytics.routes.common import Camel

router = APIRouter(tags=["settings"])


class SettingsOut(Camel):
    include_in_progress: bool
    updated_at: datetime | None
    updated_by: str | None


class SettingsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    include_in_progress: bool = Field(alias="includeInProgress")


async def _read(ctx: AnalyticsContext) -> SettingsOut:
    await ctx.cur.execute(
        "SELECT include_in_progress, updated_at, updated_by FROM analytics.settings"
    )
    row = await ctx.cur.fetchone()
    if row is None:
        return SettingsOut(include_in_progress=False, updated_at=None, updated_by=None)
    return SettingsOut(**row)


@router.get(
    "/settings",
    response_model=SettingsOut,
    response_model_by_alias=True,
    summary="The tenant's analytics settings (FR-007-29)",
)
async def get_settings(ctx: Context) -> SettingsOut:
    ctx.require(VIEW)
    return await _read(ctx)


@router.put(
    "/settings",
    response_model=SettingsOut,
    response_model_by_alias=True,
    summary="Change the analytics settings (FR-007-29; full access)",
)
async def put_settings(ctx: Context, body: SettingsIn) -> SettingsOut:
    ctx.require(FULL)
    before = await _read(ctx)
    await ctx.cur.execute(
        "INSERT INTO analytics.settings (tenant_id, include_in_progress, updated_by, updated_at)"
        " VALUES (%(t)s, %(v)s, %(u)s, %(at)s) ON CONFLICT (tenant_id) DO UPDATE SET"
        " include_in_progress = excluded.include_in_progress,"
        " updated_by = excluded.updated_by, updated_at = excluded.updated_at",
        {"t": ctx.tenant_id, "v": body.include_in_progress, "u": ctx.user_id, "at": ctx.now},
    )
    if before.include_in_progress != body.include_in_progress:
        await write_activity(
            ctx.cur,
            tenant_id=ctx.tenant_id,
            user_id=ctx.user_id,
            user_name=ctx.grant.user_name or "",
            action="update",
            entity_type="analytics_settings",
            entity_id=ctx.tenant_id,
            before={"includeInProgress": before.include_in_progress},
            after={"includeInProgress": body.include_in_progress},
            request_id=ctx.request_id,
            schema="analytics",
        )
    return await _read(ctx)
