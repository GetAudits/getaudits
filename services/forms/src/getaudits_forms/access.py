"""Access checks from the platform's access grant (ADR-005; plan A2, A9; FR-003-41, 42).

The grant carries, per usable capsule, the actions on `feat:checklists` and the checklists it is
limited to: specific ids, departments and checklist tag ids (002 plan A18). Capsules combine as a
union; a capsule with no checklist selection means no restriction (002 plan A6). Department and
tag selections are dynamic: a checklist given that department or tag later is included.
"""

from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Request
from getaudits_shared.access_grant import (
    ChecklistScope,
    GrantClaims,
    checklist_scope,
    current_grant,
    grants_action,
)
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

    def scope(self, action: str) -> ChecklistScope | None:
        """Checklists reachable with the action; None means every checklist."""
        self.require(action)
        return checklist_scope(self.grant, FEATURE, action)

    def require_unscoped(self, action: str) -> None:
        """For creating checklists: a user limited to some checklists cannot add new ones."""
        if self.scope(action) is not None:
            raise ApiError(403, "out_of_scope", "Your access is limited to specific checklists")

    async def require_checklist(self, action: str, checklist_id: str) -> None:
        """403 `out_of_scope` unless the checklist is in scope by id, department or tag. A
        checklist that does not exist passes here; the caller's load then answers 404."""
        scope = self.scope(action)
        if scope is None or checklist_id in scope.ids:
            return
        await self.cur.execute(
            "SELECT department_ids, tag_ids FROM forms.checklists WHERE id = %s", (checklist_id,)
        )
        row = await self.cur.fetchone()
        if row is not None and not scope.covers(
            checklist_id, row["department_ids"], row["tag_ids"]
        ):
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


# `scope="function"`: the transaction commits before the response is sent (#236).
Context = Annotated[FormsContext, Depends(forms_context, scope="function")]


def path_id(value: str, what: str = "Checklist") -> str:
    """A path id that is not a 32-character hex id cannot exist: 404."""
    try:
        return normalize_id(value)
    except ValueError as exc:
        raise ApiError(404, "not_found", f"{what} not found") from exc
