"""Media access from the platform's access grant (ADR-005; 009 T8; BR-009-03).

The grant carries, per usable capsule, the actions on `feat:media` with the companies,
locations and checklists the capsule covers. Capsules combine as a union; an empty dimension
means no restriction (002 plan A6). An item is in a capsule's reach by the same rule as its
audit or action (005 `capsule_sql`): its company, its location, and its checklist (by id,
department or tag) when the capsule limits checklists.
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
from psycopg import AsyncCursor, sql

MEDIA = "feat:media"
VIEW = "media:portal:view"
CREATE = "media:portal:create"


def capsule_sql(capsule: GrantCapsule, alias: str = "m") -> sql.Composable:
    """The capsule's reach as SQL over a `media.items` row.

    A file with no checklist (an ad-hoc action) is not limited by checklists,
    as in the actions service.
    """
    t = sql.Identifier(alias)
    parts: list[sql.Composable] = []
    if capsule.entity_ids:
        parts.append(
            sql.SQL("{}.company_id::text = ANY({}::text[])").format(
                t, sql.Literal(capsule.entity_ids)
            )
        )
    if capsule.location_ids:
        parts.append(
            sql.SQL("{}.location_id::text = ANY({}::text[])").format(
                t, sql.Literal(capsule.location_ids)
            )
        )
    if capsule.limits_checklists:
        parts.append(
            sql.SQL(
                "({t}.checklist_id IS NULL OR {t}.checklist_id::text = ANY({k}::text[])"
                " OR {t}.department_ids && {d}::text[] OR {t}.tag_ids && {g}::text[])"
            ).format(
                t=t,
                k=sql.Literal(capsule.checklist_ids),
                d=sql.Literal(capsule.department_ids),
                g=sql.Literal(capsule.checklist_tag_ids),
            )
        )
    if not parts:
        return sql.SQL("TRUE")
    return sql.SQL("({})").format(sql.SQL(" AND ").join(parts))


@dataclass
class MediaContext:
    """One request: the grant, an open tenant transaction, the request id and the time."""

    grant: GrantClaims
    cur: AsyncCursor
    request_id: str
    now: datetime

    @property
    def tenant_id(self) -> str:
        return self.grant.tenant_id

    def require(self, action: str) -> list[GrantCapsule]:
        """403 `forbidden` unless some capsule grants the action; the capsules that do."""
        capsules = [c for c in self.grant.capsules if action in c.grants.get(MEDIA, ())]
        if not capsules:
            raise ApiError(403, "forbidden", f"Not allowed: {action}")
        return capsules

    def visible_sql(self, action: str = VIEW, alias: str = "m") -> sql.Composable:
        """Items any capsule granting the action reaches (a union)."""
        return sql.SQL("({})").format(
            sql.SQL(" OR ").join(capsule_sql(c, alias) for c in self.require(action))
        )


def request_id_of(request: Request) -> str:
    """The id the error body also reports, so a log row and an error can be matched."""
    rid = getattr(request.state, "request_id", None) or request.headers.get("x-request-id")
    request.state.request_id = rid or new_id()
    return request.state.request_id


async def media_context(
    request: Request, grant: Annotated[GrantClaims, Depends(current_grant)]
) -> AsyncIterator[MediaContext]:
    """FastAPI dependency: verify the grant, then open a tenant transaction for the request."""
    clock: Callable[[], datetime] = request.app.state.clock
    async with tenant_transaction(request.app.state.pool, grant.tenant_id) as cur:
        yield MediaContext(grant, cur, request_id_of(request), clock())


# `scope="function"`: the transaction commits before the response is sent (#236).
Context = Annotated[MediaContext, Depends(media_context, scope="function")]


def path_id(value: str, what: str = "Media item") -> str:
    """A path id that is not a 32-character hex id cannot exist: 404."""
    try:
        return normalize_id(value)
    except ValueError as exc:
        raise ApiError(404, "not_found", f"{what} not found") from exc
