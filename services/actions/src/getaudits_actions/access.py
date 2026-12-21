"""Actions access and scope from the platform's access grant (ADR-005; 006 FR-006-44; plan A22).

The grant carries, per usable capsule, the actions on `feat:actions` and `feat:action_settings`,
the companies and locations it covers and the checklists it reaches (by id, department or tag).
Capsules combine as a union; an empty dimension means no restriction (002 plan A6).

An action is in scope for a verb when one capsule granting it covers the action's company and
location and, for an action raised from an audit, reaches its checklist (an ad hoc action has no
checklist, so only the place counts). Without `others`, a person sees and works only actions
assigned to them or raised by them (FR-006-16, BR-006-03).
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

FEATURE = "feat:actions"
SETTINGS_FEATURE = "feat:action_settings"
VIEW, CREATE, EDIT, ARCHIVE = (f"action:portal:{v}" for v in ("view", "create", "edit", "archive"))
# Extras on the row (FR-006-44).
OTHERS, REVIEW, REOPEN, APPROVE_EXTENSION = (
    f"action:portal:{v}" for v in ("others", "review", "reopen", "approve_extension")
)
ALL_ACTIONS = (VIEW, CREATE, EDIT, ARCHIVE, OTHERS, REVIEW, REOPEN, APPROVE_EXTENSION)
SETTINGS_VIEW, SETTINGS_CREATE, SETTINGS_EDIT, SETTINGS_ARCHIVE = (
    f"action_setting:portal:{v}" for v in ("view", "create", "edit", "archive")
)
ALL_SETTINGS = (SETTINGS_VIEW, SETTINGS_CREATE, SETTINGS_EDIT, SETTINGS_ARCHIVE)
# 009 T23 (FR-009-29): action schedules have their own catalogue row.
SCHEDULES_FEATURE = "feat:action_schedules"
SCHEDULE_VIEW, SCHEDULE_CREATE, SCHEDULE_EDIT, SCHEDULE_ARCHIVE = (
    f"action_schedule:portal:{v}" for v in ("view", "create", "edit", "archive")
)
ALL_SCHEDULE = (SCHEDULE_VIEW, SCHEDULE_CREATE, SCHEDULE_EDIT, SCHEDULE_ARCHIVE)
FEATURE_OF = (
    {a: FEATURE for a in ALL_ACTIONS}
    | {a: SETTINGS_FEATURE for a in ALL_SETTINGS}
    | {a: SCHEDULES_FEATURE for a in ALL_SCHEDULE}
)


def covers(
    capsule: GrantCapsule,
    company_id: str,
    location_id: str,
    checklist_id: str | None,
    department_ids: list[str],
) -> bool:
    if not capsule.covers_location(company_id, location_id):
        return False
    if checklist_id is None or not capsule.limits_checklists:
        return True
    return checklist_id in capsule.checklist_ids or bool(
        set(department_ids) & set(capsule.department_ids)
    )


def capsule_sql(capsule: GrantCapsule, alias: str = "x") -> sql.Composable:
    """The same rule as `covers`, as SQL over an actions row."""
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
                " OR {t}.department_ids && {d}::text[])"
            ).format(
                t=t, k=sql.Literal(capsule.checklist_ids), d=sql.Literal(capsule.department_ids)
            )
        )
    if not parts:
        return sql.SQL("TRUE")
    return sql.SQL("({})").format(sql.SQL(" AND ").join(parts))


@dataclass
class ActionsContext:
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
        feature = FEATURE_OF.get(action, FEATURE)
        return [c for c in self.grant.capsules if action in c.grants.get(feature, ())]

    def has(self, action: str) -> bool:
        return bool(self.capsules(action))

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
        checklist_id: str | None,
        department_ids: list[str],
    ) -> None:
        if not any(
            covers(c, company_id, location_id, checklist_id, department_ids)
            for c in self.require(action)
        ):
            raise ApiError(403, "out_of_scope", "This location or checklist is outside your access")

    def visible_sql(self, action: str, alias: str = "x") -> sql.Composable:
        """Actions the caller may act on with the verb: in scope, and, without `others`, only
        those assigned to them or raised by them. No capsule means nothing is visible."""
        capsules = self.capsules(action)
        if not capsules:
            return sql.SQL("FALSE")
        t = sql.Identifier(alias)
        scope = sql.SQL("({})").format(
            sql.SQL(" OR ").join(capsule_sql(c, alias) for c in capsules)
        )
        if self.has(OTHERS):
            return scope
        me = sql.Literal(self.user_id)
        return sql.SQL(
            "({scope} AND ({t}.raised_by = {me} OR EXISTS (SELECT 1 FROM actions.action_assignees"
            " aa WHERE aa.action_id = {t}.id AND aa.user_id = {me})))"
        ).format(scope=scope, t=t, me=me)


def request_id_of(request: Request) -> str:
    """The id the error body also reports, so a log row and an error can be matched."""
    rid = getattr(request.state, "request_id", None) or request.headers.get("x-request-id")
    request.state.request_id = rid or new_id()
    return request.state.request_id


async def actions_context(
    request: Request, grant: Annotated[GrantClaims, Depends(current_grant)]
) -> AsyncIterator[ActionsContext]:
    """FastAPI dependency: verify the grant, then open a tenant transaction for the request."""
    clock: Callable[[], datetime] = request.app.state.clock
    async with tenant_transaction(request.app.state.pool, grant.tenant_id) as cur:
        yield ActionsContext(grant, cur, request_id_of(request), clock())


# `scope="function"`: the transaction commits before the response is sent (#236).
Context = Annotated[ActionsContext, Depends(actions_context, scope="function")]


def path_id(value: str, what: str = "Action") -> str:
    """A path id that is not a 32-character hex id cannot exist: 404."""
    try:
        return normalize_id(value)
    except ValueError as exc:
        raise ApiError(404, "not_found", f"{what} not found") from exc
