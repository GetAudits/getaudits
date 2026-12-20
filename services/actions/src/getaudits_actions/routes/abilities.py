"""What the caller may do with one action, for the action page (006 T13; FR-006-17).

The answer applies the same rules as the routes that do the work (BR-006-03), so the page shows
only buttons that will work; each route still checks again when used.
"""

from fastapi import APIRouter

from getaudits_actions.access import ARCHIVE, EDIT, OTHERS, REOPEN, REVIEW, VIEW, Context
from getaudits_actions.raising import CLOSED, OPEN, REJECTED, SUBMITTED
from getaudits_actions.routes.extensions import may_decide
from getaudits_actions.routes.lifecycle import (
    WORKABLE,
    covered,
    is_assignee,
    locked,
    refuse,
    settings_of,
)
from getaudits_actions.schemas import AbilitiesOut

router = APIRouter(tags=["actions"])


@router.get(
    "/actions/{action_id}/abilities",
    response_model=AbilitiesOut,
    summary="What the caller may do with this action, and what submitting needs",
)
async def abilities(ctx: Context, action_id: str) -> AbilitiesOut:
    ctx.require(VIEW)
    row = await locked(ctx, action_id, lock=False)
    if not row["can_view"]:
        raise refuse(row, "")
    settings = await settings_of(ctx.cur, row)
    live = not row["archived"]
    status = row["status"]
    work = (
        live
        and covered(ctx, EDIT, row)
        and (covered(ctx, OTHERS, row) or await is_assignee(ctx.cur, row["id"], ctx.user_id))
    )
    workable = work and status in WORKABLE
    raiser = row["raised_by"] == ctx.user_id
    review = (
        live
        and status == SUBMITTED
        and row["submitted_by"] != ctx.user_id
        and row["approval_status"] != "pending"
        and (covered(ctx, REVIEW, row) or (settings.raisers_may_review and raiser))
    )
    reopen = (
        live
        and status == CLOSED
        and settings.allow_reopen
        and (
            ("granted" in settings.reopen_permissions and covered(ctx, REOPEN, row))
            or ("raiser" in settings.reopen_permissions and raiser)
        )
    )
    await ctx.cur.execute(
        "SELECT 1 FROM actions.extensions WHERE action_id = %s AND status = 'pending'",
        (row["id"],),
    )
    pending = await ctx.cur.fetchone() is not None
    archive = covered(ctx, ARCHIVE, row)
    return AbilitiesOut(
        work=workable,
        start=work and status in (OPEN, REJECTED),
        submit=workable,
        review=review,
        reopen=reopen,
        archive=archive and live,
        restore=archive and not live,
        request_extension=workable
        and settings.allow_extension_requests
        and row["due_at"] is not None
        and not pending,
        pending_extension=pending,
        decide_extensions=live and may_decide(ctx, row, settings),
        evidence_requirements=list(settings.evidence_requirements),
        resolution_requirements=list(settings.resolution_requirements),
    )
