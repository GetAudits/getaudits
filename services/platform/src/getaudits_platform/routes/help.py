"""Help: a customer's people ask GetAudits and read the answers (feature 027; FR-027-01 to 04).

Anyone signed in may ask, whatever their role and even when the plan has run out. A person sees
their own requests; the Owner sees all of the organisation's.
"""

import logging
from typing import Annotated, Any

from fastapi import APIRouter, BackgroundTasks, Depends, Request
from getaudits_shared.activity import write_activity
from getaudits_shared.auth import Claims, current_claims
from getaudits_shared.errors import ApiError
from getaudits_shared.ids import new_id
from getaudits_shared.mail import Email
from psycopg import AsyncCursor

from getaudits_platform.context import RequestContext, request_context
from getaudits_platform.schemas.help import (
    HelpMessageOut,
    HelpReplyIn,
    HelpRequestDetail,
    HelpRequestIn,
    HelpRequestOut,
    HelpRequestPage,
    MeAnnouncement,
)

log = logging.getLogger(__name__)
router = APIRouter(prefix="/help", tags=["help"])
ClaimsDep = Annotated[Claims, Depends(current_claims)]
STAFF_LABEL = "from GetAudits"
# One person's new requests in a day, so a stuck button or a bot cannot fill the inbox.
A_DAY = 20

SELECT = (
    "SELECT h.id, h.number, h.kind, h.title, h.status, h.page, h.user_id, h.created_at,"
    " h.updated_at, u.name AS asked_by, u.email AS asked_by_email"
    " FROM platform.help_requests h"
    " JOIN platform.users u ON u.tenant_id = h.tenant_id AND u.id = h.user_id"
)


def request_out(row: dict[str, Any]) -> HelpRequestOut:
    return HelpRequestOut(**{k: row[k] for k in HelpRequestOut.model_fields})


async def read_messages(cur: AsyncCursor, request_id: str) -> list[HelpMessageOut]:
    await cur.execute(
        "SELECT m.id, m.body, m.at, m.staff_name, u.name FROM platform.help_messages m"
        " LEFT JOIN platform.users u ON u.tenant_id = m.tenant_id AND u.id = m.user_id"
        " WHERE m.request_id = %s ORDER BY m.at, m.id",
        (request_id,),
    )
    return [
        HelpMessageOut(
            id=m["id"],
            author=f"{m['staff_name']} {STAFF_LABEL}" if m["staff_name"] else (m["name"] or ""),
            from_staff=m["staff_name"] is not None,
            body=m["body"],
            at=m["at"],
        )
        for m in await cur.fetchall()
    ]


def send_later(background: BackgroundTasks, request: Request, to: str | None, **email: Any) -> None:
    """Sends after the answer has gone out; a failure is logged and never undoes the request."""
    mail = request.app.state.mail
    if mail is None or not to:
        return

    def send() -> None:
        try:
            mail.send(Email(to=to, tags={"kind": "help"}, **email))
        except Exception:
            log.exception("a help email was not sent")

    background.add_task(send)


def _tell_support(
    background: BackgroundTasks, request: Request, ctx: RequestContext, number: int, text: str
) -> None:
    origin = request.app.state.public_origin
    send_later(
        background,
        request,
        request.app.state.support_email,
        subject=f"GetAudits help request HR-{number}",
        text=f"{ctx.user['name']} wrote:\n\n{text}\n\n{origin}/support/inbox\n",
    )


async def _load(ctx: RequestContext, request_id: str) -> dict[str, Any]:
    await ctx.cur.execute(SELECT + " WHERE h.id = %s FOR UPDATE OF h", (request_id,))
    row = await ctx.cur.fetchone()
    if row is None or not (ctx.user["is_owner"] or row["user_id"] == ctx.user["id"]):
        raise ApiError(404, "not_found", "No such request")
    return row


async def _detail(ctx: RequestContext, request_id: str) -> HelpRequestDetail:
    row = await _load(ctx, request_id)
    return HelpRequestDetail(
        **request_out(row).model_dump(),
        page=row["page"],
        messages=await read_messages(ctx.cur, request_id),
    )


async def _log(ctx: RequestContext, action: str, request_id: str, after: dict[str, Any]) -> None:
    await write_activity(
        ctx.cur,
        tenant_id=ctx.tenant_id,
        user_id=ctx.user["id"],
        action=action,
        entity_type="help_request",
        entity_id=request_id,
        before=None,
        after=after,
        request_id=ctx.request_id,
    )


async def _say(ctx: RequestContext, request_id: str, body: str) -> None:
    await ctx.cur.execute(
        "INSERT INTO platform.help_messages (id, tenant_id, request_id, user_id, body)"
        " VALUES (%s, %s, %s, %s, %s)",
        (new_id(), ctx.tenant_id, request_id, ctx.user["id"], body),
    )


@router.get("/requests", response_model=HelpRequestPage, summary="My help requests")
async def list_requests(
    request: Request, claims: ClaimsDep, page: int = 1, size: int = 25
) -> HelpRequestPage:
    size, page = max(1, min(size, 100)), max(1, page)
    async with request_context(request, claims) as ctx:
        where, params = (
            " WHERE (%s OR h.user_id = %s)",
            (bool(ctx.user["is_owner"]), ctx.user["id"]),
        )
        await ctx.cur.execute(
            "SELECT count(*) AS n FROM platform.help_requests h WHERE (%s OR h.user_id = %s)",
            params,
        )
        total = (await ctx.cur.fetchone())["n"]
        await ctx.cur.execute(
            SELECT
            + where
            + " ORDER BY (h.status = 'closed'), h.updated_at DESC LIMIT %s OFFSET %s",
            (*params, size, (page - 1) * size),
        )
        rows = await ctx.cur.fetchall()
    return HelpRequestPage(items=[request_out(r) for r in rows], total=total)


@router.post(
    "/requests", response_model=HelpRequestDetail, status_code=201, summary="Ask GetAudits"
)
async def ask(
    body: HelpRequestIn, request: Request, claims: ClaimsDep, background: BackgroundTasks
) -> HelpRequestDetail:
    async with request_context(request, claims) as ctx:
        await ctx.cur.execute(
            "SELECT count(*) AS n FROM platform.help_requests"
            " WHERE user_id = %s AND created_at > now() - interval '1 day'",
            (ctx.user["id"],),
        )
        if (await ctx.cur.fetchone())["n"] >= A_DAY:
            raise ApiError(
                429, "too_many_requests", "You have asked many times today. Reply to one of them."
            )
        request_id = new_id()
        await ctx.cur.execute(
            "INSERT INTO platform.help_requests (id, tenant_id, user_id, kind, title, page)"
            " VALUES (%s, %s, %s, %s, %s, %s) RETURNING number",
            (request_id, ctx.tenant_id, ctx.user["id"], body.kind, body.title, body.page),
        )
        number = (await ctx.cur.fetchone())["number"]
        await _say(ctx, request_id, body.body)
        await _log(ctx, "create", request_id, {"kind": body.kind, "title": body.title})
        out = await _detail(ctx, request_id)
    _tell_support(background, request, ctx, number, f"{body.title}\n\n{body.body}")
    return out


@router.get("/requests/{request_id}", response_model=HelpRequestDetail, summary="One request")
async def get_request(request_id: str, request: Request, claims: ClaimsDep) -> HelpRequestDetail:
    async with request_context(request, claims) as ctx:
        return await _detail(ctx, request_id)


@router.post(
    "/requests/{request_id}/messages", response_model=HelpRequestDetail, summary="Reply to support"
)
async def reply(
    request_id: str,
    body: HelpReplyIn,
    request: Request,
    claims: ClaimsDep,
    background: BackgroundTasks,
) -> HelpRequestDetail:
    async with request_context(request, claims) as ctx:
        row = await _load(ctx, request_id)
        await _say(ctx, request_id, body.body)
        # Writing again opens a closed request: the person still needs help.
        await ctx.cur.execute(
            "UPDATE platform.help_requests SET status = 'open', closed_at = NULL,"
            " updated_at = now() WHERE id = %s",
            (request_id,),
        )
        await _log(ctx, "reply", request_id, {"status": "open"})
        out = await _detail(ctx, request_id)
    _tell_support(background, request, ctx, row["number"], body.body)
    return out


@router.post(
    "/requests/{request_id}/close", response_model=HelpRequestDetail, summary="It is solved"
)
async def close(request_id: str, request: Request, claims: ClaimsDep) -> HelpRequestDetail:
    async with request_context(request, claims) as ctx:
        await _load(ctx, request_id)
        await ctx.cur.execute(
            "UPDATE platform.help_requests SET status = 'closed',"
            " closed_at = coalesce(closed_at, now()), updated_at = now() WHERE id = %s",
            (request_id,),
        )
        await _log(ctx, "close", request_id, {"status": "closed"})
        return await _detail(ctx, request_id)


async def me_announcements(cur: AsyncCursor, *, owner: bool, trial: bool) -> list[MeAnnouncement]:
    """What `/me` shows now to this person (FR-027-12)."""
    await cur.execute(
        "SELECT id, kind, title, body FROM platform.announcements"
        " WHERE starts_at <= now() AND ends_at > now()"
        " AND (audience = 'everyone' OR (audience = 'owners' AND %s)"
        " OR (audience = 'trials' AND %s))"
        " ORDER BY (kind = 'problem') DESC, starts_at DESC LIMIT 3",
        (owner, trial),
    )
    return [MeAnnouncement(**row) for row in await cur.fetchall()]
