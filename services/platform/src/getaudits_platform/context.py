"""Per-request flow (plan "Request flow"): token, BEGIN + SET LOCAL tenant, user, entitlement.

Routes call `async with request_context(request, claims) as ctx:` and do all their work inside,
so the work and its activity log rows commit or roll back together.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any

from fastapi import Request
from getaudits_shared.activity import write_activity
from getaudits_shared.auth import Claims
from getaudits_shared.db import tenant_transaction
from getaudits_shared.errors import ApiError
from getaudits_shared.ids import new_id
from getaudits_shared.timeutil import utc_now
from psycopg import AsyncCursor

from getaudits_platform import second_step, sessions
from getaudits_platform.entitlements import UserEntitlement, load_user, load_user_entitlement

ACTIVE, ARCHIVED, INVITED = 1, 2, 3  # users.status (plan A7)


@dataclass
class RequestContext:
    cur: AsyncCursor
    tenant_id: str
    user: dict[str, Any]
    access: UserEntitlement
    request_id: str
    session_id: str | None = None


def request_id_of(request: Request) -> str:
    existing = getattr(request.state, "request_id", None)
    if existing:
        return existing
    rid = request.headers.get("x-request-id") or new_id()
    request.state.request_id = rid
    return rid


@asynccontextmanager
async def request_context(
    request: Request, claims: Claims, *, before_second_step: bool = False
) -> AsyncIterator[RequestContext]:
    """`before_second_step` is only for what a person needs to set up the second step their
    organisation asks for (FR-031-09); everything else is refused until they have."""
    pool = request.app.state.pool
    if pool is None:
        raise ApiError(503, "no_database", "Database is not configured")
    async with tenant_transaction(pool, claims.tenant_id) as cur:
        user = await load_user(cur, claims.sub)
        if user is None:
            raise ApiError(403, "unknown_user", "No user for this sign-in in this tenant")
        if user["status"] == ARCHIVED:
            raise ApiError(403, "user_inactive", "User is archived")
        expires = user["licence_expires_at"]
        if expires is not None and expires <= utc_now():
            raise ApiError(403, "licence_expired", "This licence has expired")
        session_id = await sessions.check(cur, claims, user["id"], request.headers)
        if not before_second_step:
            second_step.refuse_if_needed(user)
        if user["status"] == INVITED:
            # A valid token proves the first sign-in is complete (plan A6, A7).
            await cur.execute(
                "UPDATE platform.users SET status = %s, updated_at = now() WHERE id = %s",
                (ACTIVE, user["id"]),
            )
            await write_activity(
                cur,
                tenant_id=claims.tenant_id,
                user_id=user["id"],
                action="activate",
                entity_type="user",
                entity_id=user["id"],
                before={"status": INVITED},
                after={"status": ACTIVE},
                request_id=request_id_of(request),
            )
            user = {**user, "status": ACTIVE}
        access = await load_user_entitlement(cur, user)
        yield RequestContext(
            cur=cur,
            tenant_id=claims.tenant_id,
            user=user,
            access=access,
            request_id=request_id_of(request),
            session_id=session_id,
        )
