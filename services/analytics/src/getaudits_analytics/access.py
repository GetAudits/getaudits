"""Analytics access from the platform's access grant (ADR-005; 007 FR-007-39, 40; plan A13).

The grant carries, per usable capsule, the actions on `feat:analytics` (view for every tier,
full and `export` for Full users), and on `feat:actions` and `feat:schedules`, which decide
whether action and schedule figures may be shown. Capsules combine as a union; an empty
dimension means no restriction (002 plan A6). The scope SQL over fact rows comes in T9.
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

FEATURE = "feat:analytics"
VIEW = "analytics:portal:view"
EDIT = "analytics:portal:edit"
EXPORT = "analytics:portal:export"
# Only the full level carries `archive` (platform LEVEL_VERBS); analytics settings need full
# access (FR-007-29), so this verb is the settings permission.
FULL = "analytics:portal:archive"
ACTIONS_FEATURE = "feat:actions"
ACTIONS_VIEW = "action:portal:view"
SCHEDULES_FEATURE = "feat:schedules"
SCHEDULES_VIEW = "schedule:portal:view"


@dataclass
class AnalyticsContext:
    """One request: the grant, an open tenant transaction, the request id and the time."""

    grant: GrantClaims
    cur: AsyncCursor
    request_id: str
    now: datetime

    @property
    def tenant_id(self) -> str:
        return self.grant.tenant_id

    @property
    def user_id(self) -> str:
        return self.grant.user_id

    def capsules(self, action: str, feature: str = FEATURE) -> list[GrantCapsule]:
        return [c for c in self.grant.capsules if action in c.grants.get(feature, ())]

    def require(self, action: str, feature: str = FEATURE) -> list[GrantCapsule]:
        """403 `forbidden` unless some capsule grants the action; the capsules that do."""
        capsules = self.capsules(action, feature)
        if not capsules:
            raise ApiError(403, "forbidden", f"Not allowed: {action}")
        return capsules

    @property
    def sees_actions(self) -> bool:
        return bool(self.capsules(ACTIONS_VIEW, ACTIONS_FEATURE))

    @property
    def sees_schedules(self) -> bool:
        return bool(self.capsules(SCHEDULES_VIEW, SCHEDULES_FEATURE))


def request_id_of(request: Request) -> str:
    """The id the error body also reports, so a log row and an error can be matched."""
    rid = getattr(request.state, "request_id", None) or request.headers.get("x-request-id")
    request.state.request_id = rid or new_id()
    return request.state.request_id


async def analytics_context(
    request: Request, grant: Annotated[GrantClaims, Depends(current_grant)]
) -> AsyncIterator[AnalyticsContext]:
    """FastAPI dependency: verify the grant, then open a tenant transaction for the request."""
    clock: Callable[[], datetime] = request.app.state.clock
    async with tenant_transaction(request.app.state.pool, grant.tenant_id) as cur:
        yield AnalyticsContext(grant, cur, request_id_of(request), clock())


# `scope="function"`: the transaction commits before the response is sent (#236).
Context = Annotated[AnalyticsContext, Depends(analytics_context, scope="function")]
