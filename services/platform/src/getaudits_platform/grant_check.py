"""Applies the grant ceiling to API requests (feature 002; FR-002-27; plan A6).

Turns stored or requested permission sets into `Requested` values, resolving tag and hierarchy
selections to today's locations, and raises 403 `above_your_access` with the violations.
"""

from collections.abc import Iterable, Mapping
from typing import Any

from getaudits_shared.errors import ApiError
from psycopg import AsyncCursor

from getaudits_platform.ceiling import (
    Caller,
    Checklists,
    Requested,
    Scope,
    check_grant,
    check_role,
)
from getaudits_platform.context import RequestContext
from getaudits_platform.entitlements import policy_view
from getaudits_platform.policy_payload import NO_MATCH, dynamic_locations


def caller_of(ctx: RequestContext) -> Caller:
    return Caller(ctx.access.entitlement, ctx.user["licence_type"], bool(ctx.user["is_owner"]))


async def location_companies(cur: AsyncCursor) -> dict[str, str]:
    await cur.execute("SELECT id, company_id FROM platform.locations WHERE status = 1")
    return {row["id"]: row["company_id"] for row in await cur.fetchall()}


async def requested_from_row(cur: AsyncCursor, row: Mapping[str, Any]) -> Requested:
    """A stored policy row (id, name, licence_type, is_system, policy_payload) as a request."""
    payload = row.get("policy_payload") or {}
    capsule = policy_view(row).capsule
    tags = payload.get("locationTags") or []
    nodes = payload.get("hierarchyNodeIds") or []
    dynamic: frozenset[str] = frozenset()
    if tags or nodes:
        dynamic = frozenset(await dynamic_locations(cur, tags, nodes)) or frozenset({NO_MATCH})
    return Requested(
        tier=row["licence_type"],
        grants=dict(capsule.grants),
        scope=Scope(
            company_ids=capsule.entity_ids,
            location_ids=frozenset(payload.get("locationIds") or []),
            dynamic_location_ids=dynamic,
        ),
        checklists=Checklists(
            capsule.checklist_ids, capsule.department_ids, capsule.checklist_tag_ids
        ),
    )


def _raise(violations: list) -> None:
    if violations:
        raise ApiError(
            403,
            "above_your_access",
            "This gives access you do not hold",
            {"violations": [v.__dict__ for v in violations]},
        )


async def enforce_set(
    ctx: RequestContext, requested: Requested, existing: Requested | None = None
) -> None:
    company_of = await location_companies(ctx.cur)
    _raise(check_grant(caller_of(ctx), requested, company_of=company_of, existing=existing))


async def enforce_sets(ctx: RequestContext, sets: Iterable[Requested]) -> None:
    company_of = await location_companies(ctx.cur)
    _raise(check_role(caller_of(ctx), list(sets), company_of=company_of))
