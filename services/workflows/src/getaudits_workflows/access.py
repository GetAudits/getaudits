"""Workflows access from the platform's access grant (ADR-005; 009 T1, T2).

The grant carries, per usable capsule, the actions on `feat:workflows` (set up workflows, Full
users) and `feat:approvals` (decide approvals, Full and Lite), with the companies, locations and
checklists the capsule covers. Capsules combine as a union; an empty dimension means no
restriction (002 plan A6).

A workflow is in a capsule's reach when the capsule covers its whole scope: a capsule limited to
some companies reaches a workflow only if the workflow names companies, all of them inside the
capsule's; the same for locations and for checklists. So a person whose access is limited never
sees or sets up a workflow that reaches past it, and one that applies to everything needs an
unrestricted capsule. A capsule limited by checklist tags reaches an approval whose audit's
checklist carries one of its tags; workflows name no tags, so it sets up none.
"""

from collections.abc import AsyncIterator, Callable, Iterable
from dataclasses import dataclass
from datetime import datetime
from typing import Annotated

from fastapi import Depends, Request
from getaudits_shared.access_grant import GrantCapsule, GrantClaims, current_grant
from getaudits_shared.db import tenant_transaction
from getaudits_shared.errors import ApiError
from getaudits_shared.ids import new_id, normalize_id
from psycopg import AsyncCursor

WORKFLOWS = "feat:workflows"
APPROVALS = "feat:approvals"
VIEW = "workflow:portal:view"
CREATE = "workflow:portal:create"
EDIT = "workflow:portal:edit"
ARCHIVE = "workflow:portal:archive"
DECIDE_VIEW = "approval:portal:view"
DECIDE = "approval:portal:edit"


def _within(limit: Iterable[str], wanted: Iterable[str]) -> bool:
    """An empty limit allows anything; otherwise the wanted ids must be named and inside it."""
    allowed = set(limit)
    if not allowed:
        return True
    want = set(wanted)
    return bool(want) and want <= allowed


def reaches(capsule: GrantCapsule, scope: "Scope") -> bool:
    if not _within(capsule.entity_ids, scope.company_ids):
        return False
    if not _within(capsule.location_ids, scope.location_ids):
        return False
    if not capsule.limits_checklists:
        return True
    by_id = bool(capsule.checklist_ids) and _within(capsule.checklist_ids, scope.checklist_ids)
    by_department = bool(capsule.department_ids) and _within(
        capsule.department_ids, scope.department_ids
    )
    # A tag limit reaches what carries its tags: an approval of an audit knows the checklist's
    # tags; a workflow names checklists, not tags, so set up needs a capsule not limited by tags
    # (CodeAnt on #404).
    by_tag = bool(capsule.checklist_tag_ids) and bool(
        set(scope.checklist_tag_ids) & set(capsule.checklist_tag_ids)
    )
    return by_id or by_department or by_tag


@dataclass(frozen=True)
class Scope:
    company_ids: tuple[str, ...] = ()
    location_ids: tuple[str, ...] = ()
    checklist_ids: tuple[str, ...] = ()
    department_ids: tuple[str, ...] = ()
    checklist_tag_ids: tuple[str, ...] = ()


@dataclass
class WorkflowsContext:
    """One request: the grant, an open tenant transaction, the request id and the time."""

    grant: GrantClaims
    cur: AsyncCursor
    request_id: str
    now: datetime

    @property
    def tenant_id(self) -> str:
        return self.grant.tenant_id

    def capsules(self, action: str, feature: str = WORKFLOWS) -> list[GrantCapsule]:
        return [c for c in self.grant.capsules if action in c.grants.get(feature, ())]

    def require(self, action: str, feature: str = WORKFLOWS) -> list[GrantCapsule]:
        """403 `forbidden` unless some capsule grants the action; the capsules that do."""
        capsules = self.capsules(action, feature)
        if not capsules:
            raise ApiError(403, "forbidden", f"Not allowed: {action}")
        return capsules

    def can_reach(self, action: str, scope: Scope, feature: str = WORKFLOWS) -> bool:
        return any(reaches(c, scope) for c in self.capsules(action, feature))

    def require_reach(self, action: str, scope: Scope) -> None:
        if not any(reaches(c, scope) for c in self.require(action)):
            raise ApiError(
                403, "out_of_scope", "This workflow reaches companies or locations outside yours"
            )


def request_id_of(request: Request) -> str:
    """The id the error body also reports, so a log row and an error can be matched."""
    rid = getattr(request.state, "request_id", None) or request.headers.get("x-request-id")
    request.state.request_id = rid or new_id()
    return request.state.request_id


async def workflows_context(
    request: Request, grant: Annotated[GrantClaims, Depends(current_grant)]
) -> AsyncIterator[WorkflowsContext]:
    """FastAPI dependency: verify the grant, then open a tenant transaction for the request."""
    clock: Callable[[], datetime] = request.app.state.clock
    async with tenant_transaction(request.app.state.pool, grant.tenant_id) as cur:
        yield WorkflowsContext(grant, cur, request_id_of(request), clock())


# `scope="function"`: the transaction commits before the response is sent (#236).
Context = Annotated[WorkflowsContext, Depends(workflows_context, scope="function")]


def path_id(value: str, what: str = "Workflow") -> str:
    """A path id that is not a 32-character hex id cannot exist: 404."""
    try:
        return normalize_id(value)
    except ValueError as exc:
        raise ApiError(404, "not_found", f"{what} not found") from exc
