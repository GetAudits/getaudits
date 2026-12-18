"""Per-request flow (plan "Request flow"): token, BEGIN + SET LOCAL tenant, user, entitlement.

Routes call `async with request_context(request, claims) as ctx:` and do all their work inside,
so the work and its activity log rows commit or roll back together.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any

from fastapi import Request
from getaudits_shared.auth import Claims
from getaudits_shared.db import tenant_transaction
from getaudits_shared.errors import ApiError
from getaudits_shared.ids import new_id
from psycopg import AsyncCursor

from getaudits_platform.entitlements import UserEntitlement, load_user, load_user_entitlement


@dataclass
class RequestContext:
    cur: AsyncCursor
    tenant_id: str
    user: dict[str, Any]
    access: UserEntitlement
    request_id: str


def request_id_of(request: Request) -> str:
    existing = getattr(request.state, "request_id", None)
    if existing:
        return existing
    rid = request.headers.get("x-request-id") or new_id()
    request.state.request_id = rid
    return rid


@asynccontextmanager
async def request_context(request: Request, claims: Claims) -> AsyncIterator[RequestContext]:
    pool = request.app.state.pool
    if pool is None:
        raise ApiError(503, "no_database", "Database is not configured")
    async with tenant_transaction(pool, claims.tenant_id) as cur:
        user = await load_user(cur, claims.sub)
        if user is None:
            raise ApiError(403, "unknown_user", "No user for this sign-in in this tenant")
        if user["status"] != 1:
            raise ApiError(403, "user_inactive", "User is archived")
        access = await load_user_entitlement(cur, user)
        yield RequestContext(
            cur=cur,
            tenant_id=claims.tenant_id,
            user=user,
            access=access,
            request_id=request_id_of(request),
        )
