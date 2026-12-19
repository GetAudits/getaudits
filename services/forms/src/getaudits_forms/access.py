"""Access checks from the platform's access grant (ADR-005; plan A2, A9; FR-003-41, 42).

The grant carries, per usable capsule, the actions on `feat:checklists` and the checklist ids it
is limited to. Capsules combine as a union; an empty id list means no restriction (002 plan A6).
"""

from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Request
from getaudits_shared.access_grant import GrantClaims, current_grant, grants_action, scope_ids
from getaudits_shared.db import tenant_transaction
from getaudits_shared.errors import ApiError
from getaudits_shared.ids import new_id, normalize_id
from psycopg import AsyncCursor

FEATURE = "feat:checklists"
VIEW, CREATE, EDIT, ARCHIVE = (
    f"checklist:portal:{v}" for v in ("view", "create", "edit", "archive")
)


@dataclass
class FormsContext:
    """One request: the grant, an open tenant transaction and the request id."""

    grant: GrantClaims
    cur: AsyncCursor
    request_id: str

    @property
    def tenant_id(self) -> str:
        return self.grant.tenant_id

    @property
    def user_id(self) -> str:
        return self.grant.user_id

    def require(self, action: str) -> None:
        """403 `forbidden` unless some capsule grants the action."""
        if not grants_action(self.grant, FEATURE, action):
            raise ApiError(403, "forbidden", f"Not allowed: {action}")

    def scope(self, action: str) -> set[str] | None:
        """Checklist ids reachable with the action; None means every checklist."""
        self.require(action)
        return scope_ids(self.grant, FEATURE, action)

    def require_unscoped(self, action: str) -> None:
        """For creating checklists: a user limited to some checklists cannot add new ones."""
        if self.scope(action) is not None:
            raise ApiError(403, "out_of_scope", "Your access is limited to specific checklists")

    def require_checklist(self, action: str, checklist_id: str) -> None:
        scope = self.scope(action)
        if scope is not None and checklist_id not in scope:
            raise ApiError(403, "out_of_scope", "Checklist is outside your access")


def request_id_of(request: Request) -> str:
    """The id the error body also reports, so a log row and an error can be matched."""
    rid = getattr(request.state, "request_id", None) or request.headers.get("x-request-id")
    request.state.request_id = rid or new_id()
    return request.state.request_id


async def forms_context(
    request: Request, grant: Annotated[GrantClaims, Depends(current_grant)]
) -> AsyncIterator[FormsContext]:
    """FastAPI dependency: verify the grant, then open a tenant transaction for the request."""
    async with tenant_transaction(request.app.state.pool, grant.tenant_id) as cur:
        yield FormsContext(grant, cur, request_id_of(request))


Context = Annotated[FormsContext, Depends(forms_context)]


def path_id(value: str, what: str = "Checklist") -> str:
    """A path id that is not a 32-character hex id cannot exist: 404."""
    try:
        return normalize_id(value)
    except ValueError as exc:
        raise ApiError(404, "not_found", f"{what} not found") from exc
