"""Due date extensions (006 T9; FR-006-12, 13; AC-006-04).

Someone who may work an action asks for a later due date with a reason, when its
configuration allows requests; an action has at most one pending request. The configuration's
listed approvers decide; when it lists nobody, people granted `approve_extension` for the
place decide. Nobody decides their own request. Approval moves the action's due date;
rejection needs a reason and leaves the date. The review list shows requests the caller may
see or decide, by tab, with search over the action number and title, the reason and the
people involved.
"""

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Query
from getaudits_shared.errors import ApiError
from getaudits_shared.ids import new_id
from getaudits_shared.pagination import PageParams
from psycopg import sql

from getaudits_actions.access import (
    APPROVE_EXTENSION,
    VIEW,
    ActionsContext,
    Context,
    capsule_sql,
    path_id,
)
from getaudits_actions.routes.actions import load
from getaudits_actions.routes.common import like
from getaudits_actions.routes.lifecycle import (
    WORKABLE,
    change,
    covered,
    for_work,
    in_status,
    locked,
    not_archived,
    refuse,
    settings_of,
)
from getaudits_actions.schemas import (
    ApproveIn,
    ExtensionIn,
    ExtensionOut,
    ExtensionPage,
    RejectExtensionIn,
    Settings,
)

router = APIRouter(tags=["extensions"])

TABS = ("pending", "approved", "rejected")
JOINED = sql.SQL(
    "FROM actions.extensions e JOIN actions.actions x ON x.id = e.action_id"
    " JOIN actions.configuration_versions cv"
    " ON cv.configuration_id = x.configuration_id AND cv.version = x.configuration_version"
)
SELECTED = sql.SQL(
    "SELECT e.*, x.number AS action_number, x.title AS action_title,"
    " x.location_name, x.time_zone, x.due_at AS action_due_at "
)


def extension_out(row: dict[str, Any]) -> ExtensionOut:
    return ExtensionOut(
        id=row["id"],
        action_id=row["action_id"],
        action_number=row["action_number"],
        action_title=row["action_title"],
        location_name=row["location_name"],
        time_zone=row["time_zone"],
        due_at=row["action_due_at"],
        requested_due_at=row["requested_due_at"],
        reason=row["reason"],
        status=row["status"],
        requested_by=row["requested_by"],
        requested_by_email=row["requested_by_email"],
        requested_by_name=row["requested_by_name"],
        decided_by=row["decided_by"],
        decided_by_name=row["decided_by_name"],
        decided_at=row["decided_at"],
        decision_note=row["decision_note"],
        created_at=row["created_at"],
        can_decide=bool(row.get("can_decide", False)),
    )


async def _one(ctx: ActionsContext, extension_id: str, *, lock: bool = False) -> dict[str, Any]:
    await ctx.cur.execute(
        sql.SQL("{selected}{joined} WHERE e.id = %s{lock}").format(
            selected=SELECTED,
            joined=JOINED,
            lock=sql.SQL(" FOR UPDATE OF e" if lock else ""),
        ),
        (path_id(extension_id, "Extension request"),),
    )
    row = await ctx.cur.fetchone()
    if row is None:
        raise ApiError(404, "not_found", "Extension request not found")
    return row


def may_decide(ctx: ActionsContext, action: dict[str, Any], settings: Settings) -> bool:
    if settings.extension_approvers:
        return ctx.user_id in settings.extension_approvers
    return covered(ctx, APPROVE_EXTENSION, action)


def _event(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "extension_id": row["id"],
        "requested_due_at": row["requested_due_at"].isoformat(),
        "reason": row["reason"],
        "requested_by": row["requested_by"],
        "requested_by_name": row["requested_by_name"],
    }


@router.post(
    "/actions/{action_id}/extensions",
    status_code=201,
    response_model=ExtensionOut,
    summary="Ask for a later due date (FR-006-12)",
)
async def request_extension(ctx: Context, action_id: str, body: ExtensionIn) -> ExtensionOut:
    return await request_on(ctx, await for_work(ctx, action_id), body)


async def request_on(
    ctx: ActionsContext, action: dict[str, Any], body: ExtensionIn, *, third_party: bool = False
) -> ExtensionOut:
    """Ask for a later due date on an action the caller may work (staff or a third party,
    who also needs the configuration's third-party setting)."""
    in_status(action, *WORKABLE)
    settings = await settings_of(ctx.cur, action)
    allowed = settings.allow_extension_requests and (
        not third_party or settings.allow_third_party_extensions
    )
    if not allowed:
        raise ApiError(409, "extensions_off", "This action's configuration does not allow it")
    if action["due_at"] is None:
        raise ApiError(409, "no_due_date", "This action has no due date to extend")
    if body.requested_due_at <= max(action["due_at"], ctx.now):
        raise ApiError(
            422,
            "date_not_later",
            "Choose a date after the current due date",
            {"dueAt": action["due_at"].isoformat()},
        )
    await ctx.cur.execute(
        "SELECT 1 FROM actions.extensions WHERE action_id = %s AND status = 'pending'",
        (action["id"],),
    )
    if await ctx.cur.fetchone() is not None:
        raise ApiError(409, "extension_pending", "A request is already waiting for a decision")
    extension_id = new_id()
    await ctx.cur.execute(
        "INSERT INTO actions.extensions (id, tenant_id, action_id, requested_by,"
        " requested_by_email, requested_by_name, requested_due_at, reason, created_at)"
        " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
        (
            extension_id,
            ctx.tenant_id,
            action["id"],
            ctx.user_id,
            getattr(ctx, "email", None),
            ctx.user_name,
            body.requested_due_at,
            body.reason,
            ctx.now,
        ),
    )
    row = await _one(ctx, extension_id)
    await change(
        ctx,
        action,
        "",
        {},
        activity="extension_request",
        event="extension_requested",
        after={"requestedDueAt": row["requested_due_at"].isoformat(), "reason": row["reason"]},
        extra=_event(row),
    )
    return extension_out(row)


async def for_decision(ctx: ActionsContext, extension_id: str) -> tuple[dict, dict]:
    """The pending request and its action, both locked, if the caller may decide it."""
    found = await _one(ctx, extension_id)
    action = await locked(ctx, found["action_id"])
    row = await _one(ctx, extension_id, lock=True)
    settings = await settings_of(ctx.cur, action)
    if not may_decide(ctx, action, settings):
        raise refuse(action, "Not allowed: decide extension requests for this action")
    if row["requested_by"] == ctx.user_id:
        raise ApiError(403, "own_request", "Someone else must decide your request")
    if row["status"] != "pending":
        raise ApiError(409, "decided", f"This request was already {row['status']}")
    not_archived(action)
    in_status(action, *WORKABLE)
    return row, action


async def _decide(
    ctx: ActionsContext, row: dict[str, Any], status: str, note: str | None
) -> dict[str, Any]:
    await ctx.cur.execute(
        "UPDATE actions.extensions SET status = %s, decided_by = %s, decided_by_name = %s,"
        " decided_at = %s, decision_note = %s WHERE id = %s",
        (status, ctx.user_id, ctx.user_name, ctx.now, note, row["id"]),
    )
    return await _one(ctx, row["id"])


@router.post(
    "/extensions/{extension_id}/approve",
    response_model=ExtensionOut,
    summary="Approve: the action's due date moves to the requested date",
)
async def approve(ctx: Context, extension_id: str, body: ApproveIn) -> ExtensionOut:
    row, action = await for_decision(ctx, extension_id)
    decided = await _decide(ctx, row, "approved", body.note or None)
    await change(
        ctx,
        action,
        "due_at = %(due)s",
        {"due": row["requested_due_at"]},
        activity="extension_approve",
        event="extension_approved",
        after={
            "dueAt": row["requested_due_at"].isoformat(),
            "previousDueAt": action["due_at"].isoformat() if action["due_at"] else None,
            "note": body.note or None,
        },
        extra={**_event(row), "previous_due_at": action["due_at"].isoformat()},
    )
    decided["action_due_at"] = row["requested_due_at"]
    return extension_out(decided)


@router.post(
    "/extensions/{extension_id}/reject",
    response_model=ExtensionOut,
    summary="Reject with a reason; the due date stays",
)
async def reject(ctx: Context, extension_id: str, body: RejectExtensionIn) -> ExtensionOut:
    row, action = await for_decision(ctx, extension_id)
    decided = await _decide(ctx, row, "rejected", body.reason)
    await change(
        ctx,
        action,
        "",
        {},
        activity="extension_reject",
        event="extension_rejected",
        after={"requestedDueAt": row["requested_due_at"].isoformat(), "reason": body.reason},
        extra={**_event(row), "decision_note": body.reason},
    )
    return extension_out(decided)


@router.get(
    "/actions/{action_id}/extensions",
    response_model=list[ExtensionOut],
    summary="The action's extension requests, newest first",
)
async def action_extensions(ctx: Context, action_id: str) -> list[ExtensionOut]:
    action = await load(ctx, action_id, VIEW)
    await ctx.cur.execute(
        sql.SQL(
            "{selected}{joined} WHERE e.action_id = %s ORDER BY e.created_at DESC, e.id"
        ).format(selected=SELECTED, joined=JOINED),
        (action["id"],),
    )
    return [extension_out(r) for r in await ctx.cur.fetchall()]


def _approver_sql(ctx: ActionsContext) -> sql.Composable:
    """`may_decide` in SQL: listed approvers, or the grant when the configuration lists nobody."""
    granted = ctx.capsules(APPROVE_EXTENSION)
    approve = (
        sql.SQL("(jsonb_array_length(cv.payload->'extension_approvers') = 0 AND ({}))").format(
            sql.SQL(" OR ").join(capsule_sql(c, "x") for c in granted)
        )
        if granted
        else sql.SQL("FALSE")
    )
    return sql.SQL("({approve} OR cv.payload->'extension_approvers' ? {me})").format(
        approve=approve, me=sql.Literal(ctx.user_id)
    )


def _scope(ctx: ActionsContext) -> sql.Composable:
    """Requests on actions the caller may see, or may decide (FR-006-13)."""
    return sql.SQL("({visible} OR {approver})").format(
        visible=ctx.visible_sql(VIEW, "x"), approver=_approver_sql(ctx)
    )


def _can_decide(ctx: ActionsContext) -> sql.Composable:
    """The same checks as `for_decision`, so the screen offers only what the service allows."""
    return sql.SQL(
        "(e.status = 'pending' AND e.requested_by IS DISTINCT FROM {me} AND NOT x.archived"
        " AND x.status IN ({workable}) AND {approver})"
    ).format(
        me=sql.Literal(ctx.user_id),
        workable=sql.SQL(", ").join(sql.Literal(v) for v in WORKABLE),
        approver=_approver_sql(ctx),
    )


def _search(text: str | None) -> sql.Composable:
    if not text or not text.strip():
        return sql.SQL("TRUE")
    pattern = sql.Literal(f"%{like(text.strip())}%")
    return sql.SQL(
        "(x.number ILIKE {q} OR x.title ILIKE {q} OR e.reason ILIKE {q}"
        " OR e.requested_by_name ILIKE {q} OR e.requested_by_email ILIKE {q}"
        " OR EXISTS (SELECT 1 FROM actions.action_assignees aa WHERE aa.action_id = x.id"
        " AND aa.removed_at IS NULL AND (aa.name ILIKE {q} OR aa.email ILIKE {q})))"
    ).format(q=pattern)


@router.get(
    "/extensions",
    response_model=ExtensionPage,
    summary="Extension review: requests by tab, with search (FR-006-13)",
)
async def review_list(
    ctx: Context,
    tab: Literal["all", "pending", "approved", "rejected"] = "all",
    search: Annotated[str | None, Query(max_length=200)] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 25,
) -> ExtensionPage:
    params = PageParams(page=page, size=size)
    where = sql.SQL("{} AND {}").format(_scope(ctx), _search(search))
    await ctx.cur.execute(
        sql.SQL("SELECT e.status, count(*) AS n {joined} WHERE {where} GROUP BY e.status").format(
            joined=JOINED, where=where
        )
    )
    by_status = {r["status"]: r["n"] for r in await ctx.cur.fetchall()}
    counts = {"all": sum(by_status.values()), **{t: by_status.get(t, 0) for t in TABS}}
    if tab != "all":
        where = sql.SQL("{} AND e.status = {}").format(where, sql.Literal(tab))
    await ctx.cur.execute(
        sql.SQL(
            "{selected}, {decide} AS can_decide {joined} WHERE {where}"
            " ORDER BY e.created_at DESC, e.id LIMIT {limit} OFFSET {offset}"
        ).format(
            selected=SELECTED,
            decide=_can_decide(ctx),
            joined=JOINED,
            where=where,
            limit=sql.Literal(params.size),
            offset=sql.Literal(params.offset),
        ),
        # No parameters: the search pattern is a literal whose `%` must not read as one.
    )
    rows = await ctx.cur.fetchall()
    total = counts[tab]
    return ExtensionPage(
        items=[extension_out(r) for r in rows],
        total=total,
        total_pages=-(-total // params.size) if total else 0,
        page=params.page,
        size=params.size,
        counts=counts,
    )
