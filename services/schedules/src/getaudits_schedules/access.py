"""Schedules actions and scope from the platform's access grant (ADR-005; 004 plan A5, A7, A8).

The grant carries, per usable capsule, the actions on `feat:schedules`, the companies and
locations it covers and the checklists it reaches. Capsules combine as a union; an empty
dimension means no restriction (002 plan A6). A schedule is in scope for an action when one
capsule granting that action covers every one of its locations and reaches every checklist.
Without `others`, a user sees and changes only what is assigned to them (plan A8).
"""

from collections.abc import AsyncIterator, Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Annotated

from fastapi import Depends, Request
from getaudits_shared.access_grant import GrantCapsule, GrantClaims, current_grant
from getaudits_shared.db import tenant_transaction
from getaudits_shared.errors import ApiError
from getaudits_shared.ids import new_id, normalize_id
from psycopg import AsyncCursor, sql

FEATURE = "feat:schedules"
VIEW, CREATE, EDIT, ARCHIVE = (
    f"schedule:portal:{v}" for v in ("view", "create", "edit", "archive")
)
# Extra capabilities on the row (004 plan A5).
SKIP, LOCK, REASSIGN, OTHERS = (
    f"schedule:portal:{v}" for v in ("skip", "lock", "reassign", "others")
)
ALL_ACTIONS = (VIEW, CREATE, EDIT, ARCHIVE, SKIP, LOCK, REASSIGN, OTHERS)


def reaches_checklist(
    capsule: GrantCapsule, checklist_id: str, department_ids: Sequence[str], tag_ids: Sequence[str]
) -> bool:
    if not capsule.limits_checklists:
        return True
    return (
        checklist_id in capsule.checklist_ids
        or bool(set(department_ids) & set(capsule.department_ids))
        or bool(set(tag_ids) & set(capsule.checklist_tag_ids))
    )


def covers(capsule: GrantCapsule, locations: Sequence, checklists: Sequence) -> bool:
    """Every location (with its company) and every checklist is within the capsule."""
    return all(capsule.covers_location(loc.company_id, loc.id) for loc in locations) and all(
        reaches_checklist(capsule, c.id, c.department_ids, c.tag_ids) for c in checklists
    )


def capsule_sql(capsule: GrantCapsule, alias: str = "s") -> sql.Composable:
    """The same rule as `covers`, as SQL over a schedules row (company, locations, resolved)."""
    t = sql.Identifier(alias)
    parts: list[sql.Composable] = []
    if capsule.entity_ids:
        parts.append(
            sql.SQL("{}.company_id::text = ANY({})").format(t, sql.Literal(capsule.entity_ids))
        )
    if capsule.location_ids:
        parts.append(
            sql.SQL("{}.location_ids <@ {}::text[]").format(t, sql.Literal(capsule.location_ids))
        )
    if capsule.limits_checklists:
        parts.append(
            sql.SQL(
                "NOT EXISTS (SELECT 1 FROM jsonb_array_elements({}.resolved -> 'checklists')"
                " AS c(v) WHERE NOT ((v ->> 'id') = ANY({}::text[])"
                " OR (v -> 'departmentIds') ?| {}::text[] OR (v -> 'tagIds') ?| {}::text[]))"
            ).format(
                t,
                sql.Literal(capsule.checklist_ids),
                sql.Literal(capsule.department_ids),
                sql.Literal(capsule.checklist_tag_ids),
            )
        )
    if not parts:
        return sql.SQL("TRUE")
    return sql.SQL("({})").format(sql.SQL(" AND ").join(parts))


def occurrence_capsule_sql(
    capsule: GrantCapsule, occ: str = "o", schedule: str = "s"
) -> sql.Composable:
    """`covers` for one occurrence: its company, location and checklist. The checklist's
    departments and tags come from the schedule's resolved list (plan A6)."""
    o, s = sql.Identifier(occ), sql.Identifier(schedule)
    parts: list[sql.Composable] = []
    if capsule.entity_ids:
        parts.append(
            sql.SQL("{}.company_id::text = ANY({}::text[])").format(
                o, sql.Literal(capsule.entity_ids)
            )
        )
    if capsule.location_ids:
        parts.append(
            sql.SQL("{}.location_id::text = ANY({}::text[])").format(
                o, sql.Literal(capsule.location_ids)
            )
        )
    if capsule.limits_checklists:
        parts.append(
            sql.SQL(
                "({o}.checklist_id::text = ANY({k}::text[]) OR EXISTS (SELECT 1 FROM"
                " jsonb_array_elements({s}.resolved -> 'checklists') AS c(v)"
                " WHERE (v ->> 'id') = {o}.checklist_id::text"
                " AND ((v -> 'departmentIds') ?| {kd}::text[] OR (v -> 'tagIds') ?| {kt}::text[])))"
            ).format(
                o=o,
                s=s,
                k=sql.Literal(capsule.checklist_ids),
                kd=sql.Literal(capsule.department_ids),
                kt=sql.Literal(capsule.checklist_tag_ids),
            )
        )
    if not parts:
        return sql.SQL("TRUE")
    return sql.SQL("({})").format(sql.SQL(" AND ").join(parts))


@dataclass
class SchedulesContext:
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

    @property
    def user_name(self) -> str:
        return self.grant.user_name

    def capsules(self, action: str) -> list[GrantCapsule]:
        return [c for c in self.grant.capsules if action in c.grants.get(FEATURE, ())]

    def has(self, action: str) -> bool:
        return bool(self.capsules(action))

    def require(self, action: str) -> list[GrantCapsule]:
        """403 `forbidden` unless some capsule grants the action; the capsules that do."""
        capsules = self.capsules(action)
        if not capsules:
            raise ApiError(403, "forbidden", f"Not allowed: {action}")
        return capsules

    def require_covered(self, action: str, locations: Sequence, checklists: Sequence) -> None:
        if not any(covers(c, locations, checklists) for c in self.require(action)):
            raise ApiError(403, "out_of_scope", "Locations or checklists are outside your access")

    def require_others(self, assignee_ids: Sequence[str]) -> None:
        """Plan A8: assigning anyone but yourself needs the others capability."""
        if any(a != self.user_id for a in assignee_ids) and not self.has(OTHERS):
            raise ApiError(403, "others_not_allowed", "You can only assign schedules to yourself")

    def visible_sql(self, action: str, alias: str = "s") -> sql.Composable:
        """Schedules the caller may act on with the action: in scope, and their own without
        `others`. No capsule for the action means nothing is visible."""
        capsules = self.capsules(action)
        if not capsules:
            return sql.SQL("FALSE")
        scope = sql.SQL("({})").format(
            sql.SQL(" OR ").join(capsule_sql(c, alias) for c in capsules)
        )
        if self.has(OTHERS):
            return scope
        return sql.SQL("({} AND {}.assignee_ids @> {}::text[])").format(
            scope, sql.Identifier(alias), sql.Literal([self.user_id])
        )

    def occurrence_visible_sql(
        self, action: str, occ: str = "o", schedule: str = "s"
    ) -> sql.Composable:
        """Occurrences the caller may act on: in scope, and assigned to them without
        `others` (plan A8; FR-004-25)."""
        capsules = self.capsules(action)
        if not capsules:
            return sql.SQL("FALSE")
        scope = sql.SQL("({})").format(
            sql.SQL(" OR ").join(occurrence_capsule_sql(c, occ, schedule) for c in capsules)
        )
        if self.has(OTHERS):
            return scope
        return sql.SQL("({} AND {}.assignee_ids @> {}::text[])").format(
            scope, sql.Identifier(occ), sql.Literal([self.user_id])
        )


def request_id_of(request: Request) -> str:
    """The id the error body also reports, so a log row and an error can be matched."""
    rid = getattr(request.state, "request_id", None) or request.headers.get("x-request-id")
    request.state.request_id = rid or new_id()
    return request.state.request_id


async def schedules_context(
    request: Request, grant: Annotated[GrantClaims, Depends(current_grant)]
) -> AsyncIterator[SchedulesContext]:
    """FastAPI dependency: verify the grant, then open a tenant transaction for the request."""
    clock: Callable[[], datetime] = request.app.state.clock
    async with tenant_transaction(request.app.state.pool, grant.tenant_id) as cur:
        yield SchedulesContext(grant, cur, request_id_of(request), clock())


# `scope="function"`: the transaction commits before the response is sent (#236).
Context = Annotated[SchedulesContext, Depends(schedules_context, scope="function")]


def path_id(value: str, what: str = "Schedule") -> str:
    """A path id that is not a 32-character hex id cannot exist: 404."""
    try:
        return normalize_id(value)
    except ValueError as exc:
        raise ApiError(404, "not_found", f"{what} not found") from exc
