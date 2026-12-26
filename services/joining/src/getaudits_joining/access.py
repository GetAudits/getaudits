"""Who is calling, and one tenant transaction at a time (feature 033; ADR-005).

Sending invitations saves first and emails after, so a route opens its own transactions instead of
holding one for the whole request.
"""

from __future__ import annotations

from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from datetime import datetime
from typing import Annotated, Any

from fastapi import Depends, Request
from getaudits_shared.access_grant import GrantClaims, current_grant
from getaudits_shared.activity import write_activity
from getaudits_shared.db import tenant_transaction
from getaudits_shared.errors import ApiError
from getaudits_shared.ids import new_id, normalize_id
from getaudits_shared.mail import EmailTransport
from psycopg import AsyncCursor
from psycopg_pool import AsyncConnectionPool

from getaudits_joining.links import Links
from getaudits_joining.platform import Platform

USERS = "feat:users"
INVITE = "user:portal:create"
EDIT = "user:portal:edit"


@dataclass(frozen=True)
class Tools:
    """What the app is built with; the daily job uses the same."""

    links: Links
    mail: EmailTransport | None


@dataclass
class Caller:
    grant: GrantClaims
    pool: AsyncConnectionPool
    platform: Platform
    tools: Tools
    request_id: str
    now: datetime

    @property
    def tenant_id(self) -> str:
        return self.grant.tenant_id

    @property
    def user_id(self) -> str:
        return self.grant.user_id

    def tx(self) -> AbstractAsyncContextManager[AsyncCursor]:
        return tenant_transaction(self.pool, self.tenant_id)

    def may(self, action: str) -> bool:
        return any(action in c.grants.get(USERS, ()) for c in self.grant.capsules)

    def require(self, action: str) -> None:
        if not self.may(action):
            raise ApiError(403, "forbidden", f"Not allowed: {action}")

    async def ask(self, op: str, **args: Any) -> Any:
        """The platform's answer about this caller."""
        return await self.platform.call(op, self.tenant_id, user_id=self.user_id, **args)

    async def log(
        self,
        cur: AsyncCursor,
        action: str,
        entity_id: str,
        before: dict[str, Any] | None,
        after: dict[str, Any] | None,
        entity_type: str = "invitation",
    ) -> None:
        await write_activity(
            cur,
            tenant_id=self.tenant_id,
            user_id=self.user_id,
            user_name=self.grant.user_name,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            before=before,
            after=after,
            request_id=self.request_id,
            schema="joining",
        )


def request_id_of(request: Request) -> str:
    """The id the error body also reports, so a log row and an error can be matched."""
    rid = getattr(request.state, "request_id", None) or request.headers.get("x-request-id")
    request.state.request_id = rid or new_id()
    return request.state.request_id


def caller(request: Request, grant: Annotated[GrantClaims, Depends(current_grant)]) -> Caller:
    state = request.app.state
    return Caller(
        grant, state.pool, state.platform, state.tools, request_id_of(request), state.clock()
    )


CallerDep = Annotated[Caller, Depends(caller)]


def path_id(value: str) -> str:
    try:
        return normalize_id(value)
    except ValueError as exc:
        raise ApiError(404, "not_found", "Invitation not found") from exc
