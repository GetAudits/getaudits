"""Copilot access from the platform's access grant (ADR-005; 010 T1; plan A10).

The grant carries, per usable capsule, the actions on `feat:copilot` (asking Copilot) and
`feat:ai_settings` (the tenant's AI switch). Capsules combine as a union. The tenant's AI switch
is checked after the grant on every route that uses a model (FR-010-02, T2).
"""

from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Annotated

from fastapi import Depends, Request
from getaudits_shared.access_grant import GrantCapsule, GrantClaims, current_grant
from getaudits_shared.db import tenant_transaction
from getaudits_shared.errors import ApiError
from getaudits_shared.ids import new_id
from psycopg import AsyncCursor

COPILOT = "feat:copilot"
AI_SETTINGS = "feat:ai_settings"
USE = "copilot:portal:view"
SETTINGS_VIEW = "ai_setting:portal:view"
SETTINGS_EDIT = "ai_setting:portal:edit"
# 010 T4 (FR-010-05): Create with AI and Convert document need forms create access.
CHECKLISTS = "feat:checklists"
CREATE_CHECKLIST = "checklist:portal:create"


@dataclass
class CopilotContext:
    """One request: the grant, an open tenant transaction, the request id and the time."""

    grant: GrantClaims
    cur: AsyncCursor
    request_id: str
    now: datetime

    @property
    def tenant_id(self) -> str:
        return self.grant.tenant_id

    def capsules(self, feature: str, action: str) -> list[GrantCapsule]:
        return [c for c in self.grant.capsules if action in c.grants.get(feature, ())]

    def require(self, feature: str, action: str) -> list[GrantCapsule]:
        """403 `forbidden` unless some capsule grants the action; the capsules that do."""
        capsules = self.capsules(feature, action)
        if not capsules:
            raise ApiError(403, "forbidden", f"Not allowed: {action}")
        return capsules


def request_id_of(request: Request) -> str:
    """The id the error body also reports, so a log row and an error can be matched."""
    rid = getattr(request.state, "request_id", None) or request.headers.get("x-request-id")
    request.state.request_id = rid or new_id()
    return request.state.request_id


async def copilot_context(
    request: Request, grant: Annotated[GrantClaims, Depends(current_grant)]
) -> AsyncIterator[CopilotContext]:
    """FastAPI dependency: verify the grant, then open a tenant transaction for the request."""
    clock: Callable[[], datetime] = request.app.state.clock
    async with tenant_transaction(request.app.state.pool, grant.tenant_id) as cur:
        yield CopilotContext(grant, cur, request_id_of(request), clock())


# `scope="function"`: the transaction commits before the response is sent (#236).
Context = Annotated[CopilotContext, Depends(copilot_context, scope="function")]
