"""Working and closing actions (006 T8; FR-006-08 to 11, 14, 15; BR-006-03; AC-006-02, 03).

Who may do what (BR-006-03):
- work (start, resolution, evidence, submit): a current assignee with `edit`, or anyone whose
  grant has `others` and `edit` for the action's place;
- review (close, reject): someone granted `review` for the place, or the raiser when the
  configuration lets raisers review; never the person who submitted it;
- reopen: as the configuration says (`granted` means the `reopen` grant, `raiser` the raiser);
- archive and restore: the `archive` grant. Archived actions are read only.

Someone who cannot see an action gets 404, someone who can see it but may not do this gets 403.
Every change bumps `revision`, writes the activity log and sends `action.changed`.
"""

from datetime import timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Query, Response
from getaudits_shared.errors import ApiError
from getaudits_shared.pagination import Page, PageParams
from psycopg import AsyncCursor, sql
from psycopg.types.json import Jsonb

from getaudits_actions.access import (
    ARCHIVE,
    EDIT,
    OTHERS,
    REOPEN,
    REVIEW,
    VIEW,
    ActionsContext,
    Context,
    covers,
    path_id,
)
from getaudits_actions.raising import (
    CLOSED,
    IN_PROGRESS,
    OPEN,
    REJECTED,
    STATUS_NAMES,
    SUBMITTED,
    Actor,
    send_changed,
)
from getaudits_actions.routes.actions import action_out, assignees_of, load
from getaudits_actions.routes.common import activity_page, log
from getaudits_actions.schemas import (
    ActionOut,
    ActivityOut,
    NoteIn,
    ReasonIn,
    ResolutionIn,
    Settings,
)

router = APIRouter(tags=["actions"])

WORKABLE = (OPEN, IN_PROGRESS, REJECTED)
NAMES = {
    "photo": "a photo",
    "file": "a PDF file",
    "note": "a note",
    "root_cause": "the root cause",
    "resolution_summary": "the resolution summary",
    "corrective_action": "the corrective action",
    "preventive_action": "the preventive action",
    "estimated_cost": "the estimated cost",
}


def covered(ctx: ActionsContext, verb: str, row: dict[str, Any]) -> bool:
    """Some capsule granting the verb covers the action's place and checklist."""
    return any(
        covers(c, row["company_id"], row["location_id"], row["checklist_id"], row["department_ids"])
        for c in ctx.capsules(verb)
    )


async def locked(ctx: ActionsContext, action_id: str, *, lock: bool = True) -> dict[str, Any]:
    """The action, with `can_view` (the caller may see it); 404 when it does not exist."""
    query = sql.SQL(
        "SELECT x.*, {visible} AS can_view FROM actions.actions x WHERE x.id = %s{lock}"
    ).format(visible=ctx.visible_sql(VIEW, "x"), lock=sql.SQL(" FOR UPDATE" if lock else ""))
    await ctx.cur.execute(query, (path_id(action_id),))
    row = await ctx.cur.fetchone()
    if row is None:
        raise ApiError(404, "not_found", "Action not found")
    return row


def refuse(row: dict[str, Any], message: str, code: str = "forbidden") -> ApiError:
    """403 for someone who can see the action, 404 for anyone else."""
    if not row["can_view"]:
        return ApiError(404, "not_found", "Action not found")
    return ApiError(403, code, message)


def not_archived(row: dict[str, Any]) -> None:
    if row["archived"]:
        raise ApiError(409, "archived", "This action is archived; restore it first")


def in_status(row: dict[str, Any], *allowed: int) -> None:
    if row["status"] not in allowed:
        raise ApiError(
            409,
            "wrong_status",
            f"Not possible while the action is {STATUS_NAMES[row['status']].replace('_', ' ')}",
            {"status": STATUS_NAMES[row["status"]]},
        )


async def is_assignee(cur: AsyncCursor, action_id: str, user_id: str) -> bool:
    await cur.execute(
        "SELECT 1 FROM actions.action_assignees"
        " WHERE action_id = %s AND user_id = %s AND removed_at IS NULL",
        (action_id, user_id),
    )
    return await cur.fetchone() is not None


async def for_work(ctx: ActionsContext, action_id: str) -> dict[str, Any]:
    """The action, locked, if the caller may work it (BR-006-03) and it is not archived."""
    row = await locked(ctx, action_id)
    if not row["can_view"]:
        raise ApiError(404, "not_found", "Action not found")
    if not covered(ctx, EDIT, row):
        raise ApiError(403, "forbidden", "Not allowed: work on this action")
    if not covered(ctx, OTHERS, row) and not await is_assignee(ctx.cur, row["id"], ctx.user_id):
        raise ApiError(403, "not_assignee", "Only the people assigned work on this action")
    not_archived(row)
    return row


async def settings_of(cur: AsyncCursor, row: dict[str, Any]) -> Settings:
    """The configuration version the action was raised under."""
    await cur.execute(
        "SELECT payload FROM actions.configuration_versions"
        " WHERE configuration_id = %s AND version = %s",
        (row["configuration_id"], row["configuration_version"]),
    )
    return Settings.model_validate((await cur.fetchone())["payload"])


async def change(
    ctx: ActionsContext,
    row: dict[str, Any],
    assignments: str,
    params: dict[str, Any],
    *,
    activity: str,
    event: str | None,
    after: dict[str, Any] | None = None,
    extra: dict[str, Any] | None = None,
) -> ActionOut:
    """Apply `assignments` (SQL with named params), log it, send the event, answer the action."""
    await ctx.cur.execute(
        sql.SQL(
            "UPDATE actions.actions SET {assignments}revision = revision + 1,"
            " updated_at = %(now)s WHERE id = %(id)s RETURNING *"
        ).format(
            # Constants from the routes only; empty when only the revision moves.
            assignments=sql.SQL(f"{assignments}, " if assignments else "")
        ),
        {**params, "now": ctx.now, "id": row["id"]},
    )
    new = await ctx.cur.fetchone()
    await log(
        ctx,
        activity,
        "action",
        new["id"],
        {"status": STATUS_NAMES[new["status"]], **(after or {})},
        {"status": STATUS_NAMES[row["status"]]},
    )
    assignees = (await assignees_of(ctx.cur, [new["id"]]))[new["id"]]
    if event is not None:
        actor = Actor(user_id=ctx.user_id, name=ctx.user_name, request_id=ctx.request_id)
        await send_changed(ctx.cur, new, assignees, event, actor, extra)
    return action_out(new, assignees, ctx.now)


@router.post("/actions/{action_id}/start", response_model=ActionOut, summary="Start work")
async def start(ctx: Context, action_id: str) -> ActionOut:
    row = await for_work(ctx, action_id)
    in_status(row, OPEN, REJECTED)
    return await change(
        ctx,
        row,
        "status = %(status)s, started_at = coalesce(started_at, %(now)s)",
        {"status": IN_PROGRESS},
        activity="start",
        event="started",
    )


@router.put(
    "/actions/{action_id}/resolution",
    response_model=ActionOut,
    summary="Save the resolution fields (FR-006-09)",
)
async def save_resolution(ctx: Context, action_id: str, body: ResolutionIn) -> ActionOut:
    row = await for_work(ctx, action_id)
    in_status(row, *WORKABLE)
    resolution = body.stored()
    return await change(
        ctx,
        row,
        "resolution = %(resolution)s",
        {"resolution": Jsonb(resolution)},
        activity="resolution",
        event=None,
        after={"resolution": resolution},
    )


async def missing_for_submit(ctx: ActionsContext, row: dict[str, Any]) -> list[str]:
    """Required evidence kinds without a stored item, then empty required resolution fields."""
    settings = await settings_of(ctx.cur, row)
    await ctx.cur.execute(
        "SELECT DISTINCT kind FROM actions.evidence WHERE action_id = %s AND state = 'stored'",
        (row["id"],),
    )
    kinds = {r["kind"] for r in await ctx.cur.fetchall()}
    resolution = row["resolution"] or {}
    return [k for k in settings.evidence_requirements if k not in kinds] + [
        k for k in settings.resolution_requirements if resolution.get(k) in (None, "")
    ]


@router.post(
    "/actions/{action_id}/submit",
    response_model=ActionOut,
    summary="Submit for review; refused while required items are missing (AC-006-02)",
)
async def submit(ctx: Context, action_id: str) -> ActionOut:
    row = await for_work(ctx, action_id)
    in_status(row, *WORKABLE)
    missing = await missing_for_submit(ctx, row)
    if missing:
        raise ApiError(
            422,
            "missing_items",
            "Add before submitting: " + ", ".join(NAMES[m] for m in missing),
            {"missing": missing},
        )
    return await change(
        ctx,
        row,
        "status = %(status)s, submitted_at = %(now)s, submitted_by = %(user)s,"
        " submitted_by_email = NULL, submitted_by_name = %(name)s,"
        # 009 T4: a new submission starts with no approval; workflows may hold it again.
        " approval_status = 'none', approval_id = NULL",
        {"status": SUBMITTED, "user": ctx.user_id, "name": ctx.user_name},
        activity="submit",
        event="submitted",
    )


async def for_review(ctx: ActionsContext, action_id: str) -> dict[str, Any]:
    """FR-006-10, BR-006-03: a reviewer, not the submitter, on a submitted action."""
    row = await locked(ctx, action_id)
    settings = await settings_of(ctx.cur, row)
    raiser = settings.raisers_may_review and row["raised_by"] == ctx.user_id
    if not (covered(ctx, REVIEW, row) or raiser):
        raise refuse(row, "Not allowed: review this action")
    not_archived(row)
    in_status(row, SUBMITTED)
    if row["submitted_by"] == ctx.user_id:
        raise ApiError(403, "own_submission", "Someone else must review what you submitted")
    if row["approval_status"] == "pending":
        # 009 FR-009-04: while an approval workflow holds it, its approvers decide.
        raise ApiError(409, "approval_pending", "This action is waiting for approval")
    return row


@router.post("/actions/{action_id}/close", response_model=ActionOut, summary="Close (review)")
async def close(ctx: Context, action_id: str) -> ActionOut:
    row = await for_review(ctx, action_id)
    return await change(
        ctx,
        row,
        "status = %(status)s, closed_at = %(now)s, closed_by = %(user)s, closed_by_name = %(name)s",
        {"status": CLOSED, "user": ctx.user_id, "name": ctx.user_name},
        activity="close",
        event="closed",
    )


@router.post(
    "/actions/{action_id}/reject",
    response_model=ActionOut,
    summary="Reject with a reason; it returns to its assignees (AC-006-03)",
)
async def reject(ctx: Context, action_id: str, body: ReasonIn) -> ActionOut:
    row = await for_review(ctx, action_id)
    return await change(
        ctx,
        row,
        "status = %(status)s, rejected_reason = %(reason)s",
        {"status": REJECTED, "reason": body.reason},
        activity="reject",
        event="rejected",
        after={"reason": body.reason},
        extra={"reason": body.reason},
    )


@router.post(
    "/actions/{action_id}/reopen",
    response_model=ActionOut,
    summary="Reopen a closed action with a reason (FR-006-11)",
)
async def reopen(ctx: Context, action_id: str, body: ReasonIn) -> ActionOut:
    row = await locked(ctx, action_id)
    if not row["can_view"] and not covered(ctx, REOPEN, row):
        raise ApiError(404, "not_found", "Action not found")
    not_archived(row)
    in_status(row, CLOSED)
    settings = await settings_of(ctx.cur, row)
    if not settings.allow_reopen:
        raise ApiError(409, "reopen_off", "This action's configuration does not allow reopening")
    allowed = ("granted" in settings.reopen_permissions and covered(ctx, REOPEN, row)) or (
        "raiser" in settings.reopen_permissions and row["raised_by"] == ctx.user_id
    )
    if not allowed:
        raise refuse(row, "Not allowed: reopen this action")
    return await change(
        ctx,
        row,
        "status = %(status)s, closed_at = NULL, closed_by = NULL, closed_by_name = NULL,"
        " reopened_count = reopened_count + 1",
        {"status": OPEN},
        activity="reopen",
        event="reopened",
        after={"reason": body.reason},
        extra={"reason": body.reason},
    )


async def for_archive(ctx: ActionsContext, action_id: str) -> dict[str, Any]:
    row = await locked(ctx, action_id)
    if not covered(ctx, ARCHIVE, row):
        raise refuse(row, "Not allowed: archive actions")
    return row


@router.post("/actions/{action_id}/archive", response_model=ActionOut, summary="Archive")
async def archive(ctx: Context, action_id: str, body: NoteIn) -> ActionOut:
    row = await for_archive(ctx, action_id)
    not_archived(row)
    return await change(
        ctx,
        row,
        "archived = true, archive_reason = %(reason)s",
        {"reason": body.reason or None},
        activity="archive",
        event="archived",
        after={"archived": True, "reason": body.reason or None},
        extra={"reason": body.reason or None},
    )


@router.post("/actions/{action_id}/restore", response_model=ActionOut, summary="Restore")
async def restore(ctx: Context, action_id: str) -> ActionOut:
    row = await for_archive(ctx, action_id)
    if not row["archived"]:
        raise ApiError(409, "not_archived", "This action is not archived")
    return await change(
        ctx,
        row,
        "archived = false, archive_reason = NULL",
        {},
        activity="restore",
        event="restored",
        after={"archived": False},
    )


REMIND_EVERY = timedelta(hours=1)


@router.post(
    "/actions/{action_id}/remind",
    status_code=204,
    response_class=Response,
    summary="Remind the assignees (at most once an hour)",
)
async def remind(ctx: Context, action_id: str) -> Response:
    """007 plan A14: sends `action.changed` with change `reminder`; notifications email it."""
    row = await locked(ctx, action_id)
    if not covered(ctx, EDIT, row):
        raise refuse(row, "You cannot send reminders for this action")
    not_archived(row)
    if row["status"] == CLOSED:
        raise ApiError(409, "closed", "This action is closed")
    last = row["last_reminded_at"]
    if last is not None and ctx.now - last < REMIND_EVERY:
        raise ApiError(429, "reminder_too_soon", "A reminder was sent less than an hour ago")
    await ctx.cur.execute(
        "UPDATE actions.actions SET last_reminded_at = %s WHERE id = %s RETURNING *",
        (ctx.now, row["id"]),
    )
    new = await ctx.cur.fetchone()
    await log(ctx, "remind", "action", new["id"], {"reminded_at": ctx.now.isoformat()})
    assignees = (await assignees_of(ctx.cur, [new["id"]]))[new["id"]]
    actor = Actor(user_id=ctx.user_id, name=ctx.user_name, request_id=ctx.request_id)
    await send_changed(ctx.cur, new, assignees, "reminder", actor)
    return Response(status_code=204)


@router.get(
    "/actions/{action_id}/activity",
    response_model=Page[ActivityOut],
    summary="Who did what and when, newest first (FR-006-14)",
)
async def action_activity(
    ctx: Context,
    action_id: str,
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 25,
) -> Page[ActivityOut]:
    row = await load(ctx, action_id, VIEW)
    return await activity_page(ctx, "action", row["id"], PageParams(page=page, size=size))
