"""Notifications access from the platform's access grant (ADR-005; 006 plan A22).

The grant carries, per usable capsule, the actions on `feat:notifications_admin` (templates,
system and custom notifications, broadcasts) and on `feat:distribution` (distribution rules,
T24): view for reading; create, edit and archive for changing (Full users). Capsules combine as
a union. Every person may read and change their own in-app notifications and
preferences without any action (FR-006-36, 40); those routes come with T25.
"""

from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Annotated

from fastapi import Depends, Request
from getaudits_shared.access_grant import GrantCapsule, GrantClaims, current_grant
from getaudits_shared.db import tenant_transaction
from getaudits_shared.errors import ApiError
from getaudits_shared.ids import new_id, normalize_id
from psycopg import AsyncCursor

FEATURE = "feat:notifications_admin"
VIEW = "notification_setting:portal:view"
CREATE = "notification_setting:portal:create"
EDIT = "notification_setting:portal:edit"
ARCHIVE = "notification_setting:portal:archive"
DISTRIBUTION = "feat:distribution"
RULE_VIEW = "distribution:portal:view"
RULE_CREATE = "distribution:portal:create"
RULE_EDIT = "distribution:portal:edit"
RULE_ARCHIVE = "distribution:portal:archive"


@dataclass
class NotificationsContext:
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

    def require(self, action: str, feature: str = FEATURE) -> None:
        """403 `forbidden` unless some capsule grants the action on the feature."""
        if not self.capsules(action, feature):
            raise ApiError(403, "forbidden", f"Not allowed: {action}")


def request_id_of(request: Request) -> str:
    """The id the error body also reports, so a log row and an error can be matched."""
    rid = getattr(request.state, "request_id", None) or request.headers.get("x-request-id")
    request.state.request_id = rid or new_id()
    return request.state.request_id


async def notifications_context(
    request: Request, grant: Annotated[GrantClaims, Depends(current_grant)]
) -> AsyncIterator[NotificationsContext]:
    """FastAPI dependency: verify the grant, then open a tenant transaction for the request."""
    clock: Callable[[], datetime] = request.app.state.clock
    async with tenant_transaction(request.app.state.pool, grant.tenant_id) as cur:
        yield NotificationsContext(grant, cur, request_id_of(request), clock())


# `scope="function"`: the transaction commits before the response is sent (#236).
Context = Annotated[NotificationsContext, Depends(notifications_context, scope="function")]


def path_id(value: str, what: str) -> str:
    """A path id that is not a 32-character hex id cannot exist: 404."""
    try:
        return normalize_id(value)
    except ValueError as exc:
        raise ApiError(404, "not_found", f"{what} not found") from exc
