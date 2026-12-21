"""Checks before any model call (feature 010 T2, T3; FR-010-02, 04; AC-010-01, 07).

Every route that calls a model runs `before_model` first, inside the request's tenant
transaction: AI must be on for the organisation (403 `ai_disabled`), and the month's allowance
must not be used up (429 `ai_allowance_used`, with the time it resets), and the person may make
at most 20 AI requests a minute (429 `ai_rate_limited`). `after_model` adds the tokens the call
used (plan A9).
"""

from __future__ import annotations

from fastapi import Request
from fastapi.responses import JSONResponse
from getaudits_shared.errors import ApiError, error_body

from getaudits_copilot.access import CopilotContext, request_id_of
from getaudits_copilot.model import ModelReply
from getaudits_copilot.routes.settings import ensure_ai_on
from getaudits_copilot.usage import Usage, read_usage, record_usage

PER_MINUTE = 20


async def before_model(ctx: CopilotContext, request: Request) -> None:
    await ensure_ai_on(ctx)
    usage = await read_usage(ctx.cur, ctx.now, request.app.state.monthly_tokens)
    if usage.remaining <= 0:
        resets = usage.resets_at
        raise ApiError(
            429,
            "ai_allowance_used",
            f"This month's AI allowance is used up. It resets on {resets:%d %B %Y}.",
            {"resetsAt": resets.isoformat()},
        )
    await _count_request(ctx)


async def _count_request(ctx: CopilotContext) -> None:
    """FR-010-04: at most 20 AI requests a minute per person, counted per calendar minute."""
    minute = ctx.now.replace(second=0, microsecond=0)
    user = ctx.grant.user_id
    # Earlier minutes are no longer needed (plan A9); they are counters, not records.
    await ctx.cur.execute(
        "DELETE FROM copilot.ai_usage_minute WHERE user_id = %s AND minute < %s", (user, minute)
    )
    await ctx.cur.execute(
        "INSERT INTO copilot.ai_usage_minute (tenant_id, user_id, minute, count)"
        " VALUES (current_setting('app.tenant_id'), %s, %s, 1)"
        " ON CONFLICT (tenant_id, user_id, minute) DO UPDATE"
        " SET count = copilot.ai_usage_minute.count + 1 RETURNING count",
        (user, minute),
    )
    if (await ctx.cur.fetchone())["count"] > PER_MINUTE:
        raise ApiError(
            429,
            "ai_rate_limited",
            f"You can make {PER_MINUTE} AI requests a minute. Try again in a minute.",
        )


async def after_model(ctx: CopilotContext, request: Request, reply: ModelReply) -> Usage:
    """Add the call's tokens to the month, in the request's transaction."""
    return await record_usage(
        ctx.cur,
        ctx.now,
        request.app.state.monthly_tokens,
        input_tokens=reply.input_tokens,
        output_tokens=reply.output_tokens,
    )


def refuse(request: Request, status: int, code: str, message: str) -> JSONResponse:
    """An error answer that keeps the request's transaction: the tokens a refused call used
    are still counted (FR-010-17). Same body as a raised ApiError."""
    rid = request_id_of(request)
    return JSONResponse(
        status_code=status,
        content=error_body(code, message, None, rid),
        headers={"x-request-id": rid},
    )
