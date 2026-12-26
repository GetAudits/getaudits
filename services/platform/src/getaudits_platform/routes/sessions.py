"""Who is signed in (feature 031 T1; FR-031-01 to 05, 14; AC-031-01 to 03, 06).

- `GET /me/sessions`, `POST /me/sessions/{id}/end`, `POST /me/sessions/end-others`: a person's own,
  whatever their role.
- `GET /sessions`, `POST /sessions/{id}/end`, `POST /users/{id}/sessions/end`: everyone's, for
  people who may see or change governance. Only an Owner ends an Owner's.

Ending takes effect on the platform at once; other services stop when the access they were last
given runs out, 5 minutes at most. Every end is in the activity log.
"""

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query, Request
from getaudits_shared.activity import write_activity
from getaudits_shared.auth import Claims, current_claims
from getaudits_shared.errors import ApiError
from getaudits_shared.pagination import Page, PageParams

from getaudits_platform.access import granting, require_action
from getaudits_platform.context import RequestContext, request_context
from getaudits_platform.schemas.sessions import SessionOut, SessionsEnded
from getaudits_platform.sessions import ACTIVE_SQL

router = APIRouter(tags=["sessions"])
ClaimsDep = Annotated[Claims, Depends(current_claims)]
FEATURE = "feat:governance"
FROM = (
    " FROM platform.user_sessions s"
    " JOIN platform.users u ON u.tenant_id = s.tenant_id AND u.id = s.user_id"
)
SELECT = (
    "SELECT s.id, s.user_id, s.device, s.country, s.started_at, s.last_seen_at,"
    f" {ACTIVE_SQL} AS active, u.name, u.email, u.is_owner"
)


def _out(ctx: RequestContext, row: dict[str, Any], *, may_end: bool) -> SessionOut:
    return SessionOut(
        **{
            k: row[k]
            for k in ("id", "user_id", "name", "email", "device", "started_at", "last_seen_at")
        },
        is_owner=bool(row["is_owner"]),
        country=row["country"],
        status="active" if row["active"] else "ended",
        current=row["id"] == ctx.session_id,
        can_end=bool(row["active"]) and may_end and _allowed(ctx, row),
    )


def _may_end(ctx: RequestContext) -> bool:
    # An Owner may always end a session, also once the plan has run out and editing has stopped.
    return bool(ctx.user["is_owner"]) or bool(
        granting(ctx.access, FEATURE, "governance:portal:edit")
    )


def _require_end(ctx: RequestContext) -> None:
    if not _may_end(ctx):
        raise ApiError(403, "forbidden", "Not allowed: governance:portal:edit")


def _allowed(ctx: RequestContext, row: dict[str, Any]) -> bool:
    return bool(ctx.user["is_owner"]) or not row["is_owner"] or row["user_id"] == ctx.user["id"]


async def _end(ctx: RequestContext, rows: list[dict[str, Any]]) -> SessionsEnded:
    for row in rows:
        await ctx.cur.execute(
            "UPDATE platform.user_sessions SET ended_at = now(), ended_by = %s,"
            " end_reason = 'ended' WHERE id = %s",
            (ctx.user["id"], row["id"]),
        )
        await write_activity(
            ctx.cur,
            tenant_id=ctx.tenant_id,
            user_id=ctx.user["id"],
            action="end",
            entity_type="session",
            entity_id=row["id"],
            before={"status": "active"},
            after={"status": "ended", "user_id": row["user_id"], "device": row["device"]},
            request_id=ctx.request_id,
        )
    return SessionsEnded(ended=len(rows))


async def _live(ctx: RequestContext, where: str, value: str) -> list[dict[str, Any]]:
    """Sessions still usable, held until the end of the request so two people cannot end one."""
    await ctx.cur.execute(
        f"{SELECT}{FROM} WHERE {ACTIVE_SQL} AND {where} ORDER BY s.id FOR UPDATE OF s", (value,)
    )
    return await ctx.cur.fetchall()


async def _exists(ctx: RequestContext, session_id: str, *, own: bool) -> None:
    await ctx.cur.execute("SELECT user_id FROM platform.user_sessions WHERE id = %s", (session_id,))
    row = await ctx.cur.fetchone()
    if row is None or (own and row["user_id"] != ctx.user["id"]):
        raise ApiError(404, "not_found", "No such session")


@router.get("/me/sessions", response_model=list[SessionOut], summary="Where I am signed in")
async def my_sessions(request: Request, claims: ClaimsDep) -> list[SessionOut]:
    async with request_context(request, claims) as ctx:
        await ctx.cur.execute(
            f"{SELECT}{FROM} WHERE {ACTIVE_SQL} AND s.user_id = %s"
            " ORDER BY s.last_seen_at DESC, s.id LIMIT 100",
            (ctx.user["id"],),
        )
        rows = await ctx.cur.fetchall()
        return [_out(ctx, row, may_end=True) for row in rows]


@router.post(
    "/me/sessions/end-others", response_model=SessionsEnded, summary="End my other sessions"
)
async def end_my_others(request: Request, claims: ClaimsDep) -> SessionsEnded:
    async with request_context(request, claims) as ctx:
        rows = await _live(ctx, "s.user_id = %s", ctx.user["id"])
        return await _end(ctx, [row for row in rows if row["id"] != ctx.session_id])


@router.post(
    "/me/sessions/{session_id}/end", response_model=SessionsEnded, summary="End one of my sessions"
)
async def end_my_session(session_id: str, request: Request, claims: ClaimsDep) -> SessionsEnded:
    async with request_context(request, claims) as ctx:
        await _exists(ctx, session_id, own=True)
        return await _end(ctx, await _live(ctx, "s.id = %s", session_id))


@router.get("/sessions", response_model=Page[SessionOut], summary="Who is signed in")
async def list_sessions(
    request: Request,
    claims: ClaimsDep,
    paging: Annotated[PageParams, Depends()],
    search: Annotated[str, Query(max_length=120)] = "",
    status: Literal["active", "ended", "all"] = "active",
) -> Page[SessionOut]:
    async with request_context(request, claims) as ctx:
        require_action(ctx.access, FEATURE, "governance:portal:view")
        may_end = _may_end(ctx)
        where = {"active": ACTIVE_SQL, "ended": f"NOT {ACTIVE_SQL}", "all": "true"}[status]
        # position() takes the words as they are, so % and _ mean themselves.
        where += (
            " AND (position(lower(%(q)s) in lower(u.name)) > 0"
            " OR position(lower(%(q)s) in lower(u.email)) > 0"
            " OR position(lower(%(q)s) in lower(s.device)) > 0)"
        )
        values = {"q": search.strip(), "limit": paging.size, "offset": paging.offset}
        await ctx.cur.execute(f"SELECT count(*) AS n{FROM} WHERE {where}", values)
        total = (await ctx.cur.fetchone())["n"]
        await ctx.cur.execute(
            f"{SELECT}{FROM} WHERE {where} ORDER BY s.last_seen_at DESC, s.id"
            " LIMIT %(limit)s OFFSET %(offset)s",
            values,
        )
        rows = await ctx.cur.fetchall()
        return Page[SessionOut].build([_out(ctx, r, may_end=may_end) for r in rows], total, paging)


async def end_all_of(ctx: RequestContext, user_id: str, *, but: str | None = None) -> None:
    """Ends every session of one person, or all but one; the caller has checked they may."""
    rows = await _live(ctx, "s.user_id = %s", user_id)
    await _end(ctx, [row for row in rows if row["id"] != but])


def _owner_only() -> ApiError:
    return ApiError(403, "owner_only", "Only an Owner can end an Owner's session")


@router.post(
    "/sessions/{session_id}/end", response_model=SessionsEnded, summary="End anyone's session"
)
async def end_session(session_id: str, request: Request, claims: ClaimsDep) -> SessionsEnded:
    async with request_context(request, claims) as ctx:
        _require_end(ctx)
        await _exists(ctx, session_id, own=False)
        rows = await _live(ctx, "s.id = %s", session_id)
        if not all(_allowed(ctx, row) for row in rows):
            raise _owner_only()
        return await _end(ctx, rows)


@router.post(
    "/users/{user_id}/sessions/end",
    response_model=SessionsEnded,
    summary="End all of one person's sessions",
)
async def end_user_sessions(user_id: str, request: Request, claims: ClaimsDep) -> SessionsEnded:
    async with request_context(request, claims) as ctx:
        _require_end(ctx)
        await ctx.cur.execute(
            "SELECT id AS user_id, is_owner FROM platform.users WHERE id = %s", (user_id,)
        )
        person = await ctx.cur.fetchone()
        if person is None:
            raise ApiError(404, "not_found", "No such person")
        if not _allowed(ctx, person):
            raise _owner_only()
        return await _end(ctx, await _live(ctx, "s.user_id = %s", user_id))
