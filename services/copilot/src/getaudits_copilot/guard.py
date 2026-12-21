"""Checks before any model call (feature 010 T2, T3; FR-010-02, 04; AC-010-01, 07).

Every route that calls a model runs `before_model` first, inside the request's tenant
transaction: AI must be on for the organisation (403 `ai_disabled`), and the month's allowance
must not be used up (429 `ai_allowance_used`, with the time it resets). T3 adds the per person
limit and records the tokens each call used.
"""

from __future__ import annotations

from fastapi import Request
from getaudits_shared.errors import ApiError

from getaudits_copilot.access import CopilotContext
from getaudits_copilot.routes.settings import ensure_ai_on
from getaudits_copilot.usage import read_usage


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
