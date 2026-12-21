"""Audits actions and scope from the platform's access grant (ADR-005; 005 FR-005-31 to 33;
plan A7).

The grant carries, per usable capsule, the actions on `feat:audits`, the companies and locations
it covers and the checklists it reaches (by id, department or tag). Capsules combine as a union;
an empty dimension means no restriction (002 plan A6). An audit is in scope for an action when
one capsule granting that action covers its company and location and reaches its checklist.
Without `others`, a user sees and acts only on audits where they are the auditor.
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

FEATURE = "feat:audits"
VIEW, CREATE, EDIT, ARCHIVE = (f"audit:portal:{v}" for v in ("view", "create", "edit", "archive"))
# Extra capabilities on the row (plan A7).
OTHERS, REOPEN = (f"audit:portal:{v}" for v in ("others", "reopen"))
ALL_ACTIONS = (VIEW, CREATE, EDIT, ARCHIVE, OTHERS, REOPEN)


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


def covers(
    capsule: GrantCapsule,
    company_id: str,
    location_id: str,
    checklist_id: str,
    department_ids: Sequence[str],
    tag_ids: Sequence[str],
) -> bool:
    return capsule.covers_location(company_id, location_id) and reaches_checklist(
        capsule, checklist_id, department_ids, tag_ids
    )


def capsule_sql(capsule: GrantCapsule, alias: str = "a") -> sql.Composable:
    """The same rule as `covers`, as SQL over an audits row (or a row with the same columns)."""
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
                "({t}.checklist_id::text = ANY({k}::text[]) OR {t}.department_ids && {d}::text[]"
                " OR {t}.tag_ids && {g}::text[])"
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


def checklist_sql(capsule: GrantCapsule, alias: str = "c") -> sql.Composable:
    """The checklist part of `covers`, as SQL over an `audits.checklists` row."""
    if not capsule.limits_checklists:
        return sql.SQL("TRUE")
    t = sql.Identifier(alias)
    return sql.SQL(
        "({t}.id::text = ANY({k}::text[]) OR {t}.department_ids && {d}::text[]"
        " OR {t}.tag_ids && {g}::text[])"
    ).format(
        t=t,
        k=sql.Literal(capsule.checklist_ids),
        d=sql.Literal(capsule.department_ids),
        g=sql.Literal(capsule.checklist_tag_ids),
    )


@dataclass
class AuditsContext:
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

    def allows(self, feature: str, action: str) -> bool:
        """009 T21: an action on another row the grant carries (people seen, group audits)."""
        return any(action in c.grants.get(feature, ()) for c in self.grant.capsules)

    def require_feature(self, feature: str, action: str) -> None:
        if not self.allows(feature, action):
            raise ApiError(403, "forbidden", f"Not allowed: {action}")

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
        department_ids: Sequence[str],
        tag_ids: Sequence[str],
    ) -> None:
        if not any(
            covers(c, company_id, location_id, checklist_id, department_ids, tag_ids)
            for c in self.require(action)
        ):
            raise ApiError(403, "out_of_scope", "This location or checklist is outside your access")

    def require_auditor(self, auditor_id: str) -> None:
        """Naming anyone but yourself as auditor needs `others` (FR-005-03)."""
        if auditor_id != self.user_id and not self.has(OTHERS):
            raise ApiError(403, "others_not_allowed", "You can only start audits for yourself")

    def visible_sql(self, action: str, alias: str = "a") -> sql.Composable:
        """Audits the caller may act on with the action: in scope, and their own without
        `others` (FR-005-32). No capsule for the action means nothing is visible."""
        capsules = self.capsules(action)
        if not capsules:
            return sql.SQL("FALSE")
        scope = sql.SQL("({})").format(
            sql.SQL(" OR ").join(capsule_sql(c, alias) for c in capsules)
        )
        if self.has(OTHERS):
            return scope
        return sql.SQL("({} AND {}.auditor_id = {})").format(
            scope, sql.Identifier(alias), sql.Literal(self.user_id)
        )

    def checklists_sql(self, action: str, alias: str = "c") -> sql.Composable:
        """Copied checklists the caller's selection reaches for the action."""
        capsules = self.capsules(action)
        if not capsules:
            return sql.SQL("FALSE")
        return sql.SQL("({})").format(
            sql.SQL(" OR ").join(checklist_sql(c, alias) for c in capsules)
        )


def request_id_of(request: Request) -> str:
    """The id the error body also reports, so a log row and an error can be matched."""
    rid = getattr(request.state, "request_id", None) or request.headers.get("x-request-id")
    request.state.request_id = rid or new_id()
    return request.state.request_id


async def audits_context(
    request: Request, grant: Annotated[GrantClaims, Depends(current_grant)]
) -> AsyncIterator[AuditsContext]:
    """FastAPI dependency: verify the grant, then open a tenant transaction for the request."""
    clock: Callable[[], datetime] = request.app.state.clock
    async with tenant_transaction(request.app.state.pool, grant.tenant_id) as cur:
        yield AuditsContext(grant, cur, request_id_of(request), clock())


# `scope="function"`: the transaction commits before the response is sent (#236).
Context = Annotated[AuditsContext, Depends(audits_context, scope="function")]


def path_id(value: str, what: str = "Audit") -> str:
    """A path id that is not a 32-character hex id cannot exist: 404."""
    try:
        return normalize_id(value)
    except ValueError as exc:
        raise ApiError(404, "not_found", f"{what} not found") from exc
