"""Reports access and scope from the platform's access grant (ADR-005; 006 FR-006-44; plan A22).

The grant carries, per usable capsule, the actions on `feat:reports` (read for every tier, full
for Full users: report settings) and `feat:distribution`, with the companies and locations the
capsule covers and the checklists it reaches. Capsules combine as a union; an empty dimension
means no restriction (002 plan A6).

A report is in scope when one capsule granting the verb covers the audit's company and location
and reaches its checklist by id or department. The copy of a submitted audit has no checklist
tags, so a capsule limited only by tags reaches no report, as for actions (tasks.md log, T19).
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

FEATURE = "feat:reports"
VIEW = "report:portal:view"


def covers(
    capsule: GrantCapsule,
    company_id: str,
    location_id: str,
    checklist_id: str,
    department_ids: list[str],
) -> bool:
    if not capsule.covers_location(company_id, location_id):
        return False
    if not capsule.limits_checklists:
        return True
    return checklist_id in capsule.checklist_ids or bool(
        set(department_ids) & set(capsule.department_ids)
    )


@dataclass
class ReportsContext:
    """One request: the grant, an open tenant transaction, the request id and the time."""

    grant: GrantClaims
    cur: AsyncCursor
    request_id: str
    now: datetime

    @property
    def tenant_id(self) -> str:
        return self.grant.tenant_id

    def capsules(self, action: str) -> list[GrantCapsule]:
        return [c for c in self.grant.capsules if action in c.grants.get(FEATURE, ())]

    def require(self, action: str) -> list[GrantCapsule]:
        """403 `forbidden` unless some capsule grants the action; the capsules that do."""
        capsules = self.capsules(action)
        if not capsules:
            raise ApiError(403, "forbidden", f"Not allowed: {action}")
        return capsules

    def require_covered(
        self,
        action: str,
        company_id: str,
        location_id: str,
        checklist_id: str,
        department_ids: list[str],
    ) -> None:
        if not any(
            covers(c, company_id, location_id, checklist_id, department_ids)
            for c in self.require(action)
        ):
            raise ApiError(403, "out_of_scope", "This location or checklist is outside your access")


def request_id_of(request: Request) -> str:
    """The id the error body also reports, so a log row and an error can be matched."""
    rid = getattr(request.state, "request_id", None) or request.headers.get("x-request-id")
    request.state.request_id = rid or new_id()
    return request.state.request_id


async def reports_context(
    request: Request, grant: Annotated[GrantClaims, Depends(current_grant)]
) -> AsyncIterator[ReportsContext]:
    """FastAPI dependency: verify the grant, then open a tenant transaction for the request."""
    clock: Callable[[], datetime] = request.app.state.clock
    async with tenant_transaction(request.app.state.pool, grant.tenant_id) as cur:
        yield ReportsContext(grant, cur, request_id_of(request), clock())


# `scope="function"`: the transaction commits before the response is sent (#236).
Context = Annotated[ReportsContext, Depends(reports_context, scope="function")]


def path_id(value: str, what: str = "Report") -> str:
    """A path id that is not a 32-character hex id cannot exist: 404."""
    try:
        return normalize_id(value)
    except ValueError as exc:
        raise ApiError(404, "not_found", f"{what} not found") from exc
