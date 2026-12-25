"""Home layout per user (007 T10; FR-007-07; plan A12; AC-007-07).

A layout is an ordered list of visible panels and a list of hidden ones, kept per user and
tenant. Panels the user may not see (action or schedule figures without that access) are never
offered: they are left out on read and refused on write. A panel added in a later release, which
the saved layout does not name, shows at the end of the visible list.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter
from getaudits_shared.errors import ApiError
from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

from getaudits_analytics.access import VIEW, AnalyticsContext, Context

router = APIRouter(tags=["home"])

# The default order (023): the year's charts, then what needs attention, then the breakdowns.
PANELS = (
    "score_trend",
    "locations_attention",
    "my_actions",
    "my_upcoming",
    "top_failures",
    "checklist_scores",
    "score_summary",
    "audits_summary",
    "start",
)
PanelId = Annotated[str, Field(min_length=1, max_length=40)]


class _Camel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class LayoutIn(_Camel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")

    visible: list[PanelId] = Field(max_length=len(PANELS))
    hidden: list[PanelId] = Field(default_factory=list, max_length=len(PANELS))


class LayoutOut(_Camel):
    visible: list[str]
    hidden: list[str]
    available: list[str]


def available_panels(ctx: AnalyticsContext) -> list[str]:
    """The panels this user may see, in the default order."""
    out = []
    for panel in PANELS:
        if panel == "my_upcoming" and not ctx.sees_schedules:
            continue
        if panel == "my_actions" and not ctx.sees_actions:
            continue
        out.append(panel)
    return out


def arrange(visible: list[str], hidden: list[str], available: list[str]) -> LayoutOut:
    """A stored layout cut to what the user may see; panels it does not name are shown last."""
    shown = [p for p in dict.fromkeys(visible) if p in available]
    kept_hidden = [p for p in dict.fromkeys(hidden) if p in available and p not in shown]
    named = set(shown) | set(kept_hidden)
    shown += [p for p in available if p not in named]
    return LayoutOut(visible=shown, hidden=kept_hidden, available=available)


async def read_layout(ctx: AnalyticsContext) -> LayoutOut:
    available = available_panels(ctx)
    await ctx.cur.execute(
        "SELECT visible, hidden FROM analytics.dashboard_layouts WHERE user_id = %s",
        (ctx.user_id,),
    )
    row = await ctx.cur.fetchone()
    if row is None:
        return arrange(available, [], available)
    return arrange(list(row["visible"]), list(row["hidden"]), available)


async def store(ctx: AnalyticsContext, visible: list[str], hidden: list[str]) -> None:
    await ctx.cur.execute(
        "INSERT INTO analytics.dashboard_layouts (tenant_id, user_id, visible, hidden, updated_at)"
        " VALUES (%s, %s, %s, %s, %s) ON CONFLICT (tenant_id, user_id) DO UPDATE"
        " SET visible = excluded.visible, hidden = excluded.hidden,"
        " updated_at = excluded.updated_at",
        (ctx.tenant_id, ctx.user_id, visible, hidden, ctx.now),
    )


@router.get(
    "/layout",
    response_model=LayoutOut,
    response_model_by_alias=True,
    summary="The caller's home layout",
)
async def get_layout(ctx: Context) -> LayoutOut:
    ctx.require(VIEW)
    return await read_layout(ctx)


@router.put(
    "/layout",
    response_model=LayoutOut,
    response_model_by_alias=True,
    summary="Save the caller's home layout (hide, show and order panels)",
)
async def put_layout(body: LayoutIn, ctx: Context) -> LayoutOut:
    ctx.require(VIEW)
    available = available_panels(ctx)
    named = body.visible + body.hidden
    unknown = sorted({p for p in named if p not in available})
    if unknown:
        raise ApiError(
            422, "invalid_layout", f"Unknown or unavailable panels: {', '.join(unknown)}"
        )
    if len(set(named)) != len(named):
        raise ApiError(422, "invalid_layout", "A panel can appear only once.")
    await store(ctx, body.visible, body.hidden)
    return arrange(body.visible, body.hidden, available)


@router.post(
    "/layout/reset",
    response_model=LayoutOut,
    response_model_by_alias=True,
    summary="Restore the default home layout",
)
async def reset_layout(ctx: Context) -> LayoutOut:
    ctx.require(VIEW)
    available = available_panels(ctx)
    await store(ctx, list(PANELS), [])
    return arrange(list(PANELS), [], available)
