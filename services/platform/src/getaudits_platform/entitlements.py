"""Builds a user's entitlement from their roles and policies (plan A3, A6, A10, A11).

System policies (Admin FULL, Auditor LITE, Guest GUEST) have no payload; their grants come from
`SYSTEM_GRANTS`. A custom policy's `policy_payload` mirrors one recorded policy capsule plus the
recorded `policies` map:

    {"entityIds": [...], "departmentIds": [...], "locationIds": [...], "checklistIds": [...],
     "flags": {...},
     "policies": {"<feature>": {"actionScopes": {"<action>": {"hierarchyPaths": [...],
                                                               "tags": [...],
                                                               "exactEntityIds": [...],
                                                               "departments": [...]}}}}}

The licence tier is a ceiling: a policy of tier T counts for users whose tier is T or higher
(GUEST < LITE < FULL).
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

from getaudits_shared.entitlement import Capsule, Entitlement
from psycopg import AsyncCursor

from getaudits_platform.billing import read_grants, tenant_read_only
from getaudits_platform.features import ceiling_grants, full_grants
from getaudits_platform.policy_payload import with_dynamic

COMPANY_ACTIONS = tuple(f"company:portal:{v}" for v in ("view", "create", "edit", "archive"))
LOCATION_ACTIONS = tuple(f"location:portal:{v}" for v in ("view", "create", "edit", "archive"))
SYSTEM_GRANTS: dict[str, dict[str, tuple[str, ...]]] = {
    "FULL": full_grants(),  # every configuration row at full (feature 002, plan A5)
    "LITE": ceiling_grants("LITE"),  # module rows at the Lite ceiling (003 plan A9)
    "GUEST": ceiling_grants("GUEST"),
}
TIER_RANK = {"GUEST": 0, "LITE": 1, "FULL": 2}
FULL_SCOPE: dict[str, list[str]] = {
    "hierarchyPaths": ["*"],
    "tags": [],
    "exactEntityIds": [],
    "departments": [],
}
SCOPE_KEYS = tuple(FULL_SCOPE)


def tiers_allowed(policy_tier: str) -> frozenset[str]:
    """Licence tiers that may use a policy of this tier (the tier is a ceiling)."""
    floor = TIER_RANK[policy_tier]
    return frozenset(t for t, rank in TIER_RANK.items() if rank >= floor)


@dataclass
class PolicyView:
    """One policy turned into a capsule plus its action scopes (for the /me payload)."""

    capsule: Capsule
    flags: dict[str, Any]
    action_scopes: dict[str, dict[str, dict[str, list[str]]]] = field(default_factory=dict)


def _ids(payload: Mapping[str, Any], key: str) -> frozenset[str]:
    value = payload.get(key) or []
    return frozenset(str(v) for v in value)


def policy_view(row: Mapping[str, Any]) -> PolicyView:
    """`row` holds id, name, licence_type, is_system and policy_payload of one policy."""
    tiers = tiers_allowed(row["licence_type"])
    payload = row.get("policy_payload")
    if row["is_system"] and not payload:
        grants = SYSTEM_GRANTS.get(row["licence_type"], {})
        scopes = {
            feature: {action: dict(FULL_SCOPE) for action in actions}
            for feature, actions in grants.items()
        }
        capsule = Capsule(
            policy_id=row["id"],
            policy_name=row["name"],
            licence_types=tiers,
            grants={f: frozenset(a) for f, a in grants.items()},
        )
        return PolicyView(capsule=capsule, flags={}, action_scopes=scopes)

    payload = payload or {}
    scopes: dict[str, dict[str, dict[str, list[str]]]] = {}
    for feature, body in (payload.get("policies") or {}).items():
        actions = (body or {}).get("actionScopes") or {}
        scopes[feature] = {
            action: {k: list((scope or {}).get(k) or []) for k in SCOPE_KEYS}
            for action, scope in actions.items()
        }
    capsule = Capsule(
        policy_id=row["id"],
        policy_name=row["name"],
        entity_ids=_ids(payload, "entityIds"),
        department_ids=_ids(payload, "departmentIds"),
        location_ids=_ids(payload, "locationIds"),
        checklist_ids=_ids(payload, "checklistIds"),
        checklist_tag_ids=_ids(payload, "checklistTagIds"),
        licence_types=tiers,
        grants={f: frozenset(a) for f, a in scopes.items()},
    )
    return PolicyView(capsule=capsule, flags=dict(payload.get("flags") or {}), action_scopes=scopes)


@dataclass
class UserEntitlement:
    entitlement: Entitlement
    views: list[PolicyView]

    def capsules_payload(self) -> list[dict[str, Any]]:
        return [
            {
                "policyId": v.capsule.policy_id,
                "policyName": v.capsule.policy_name,
                "entityIds": sorted(v.capsule.entity_ids),
                "departmentIds": sorted(v.capsule.department_ids),
                "locationIds": sorted(v.capsule.location_ids),
                "checklistIds": sorted(v.capsule.checklist_ids),
                "checklistTagIds": sorted(v.capsule.checklist_tag_ids),
                "flags": v.flags,
            }
            for v in self.views
        ]

    def policies_payload(self) -> dict[str, dict[str, Any]]:
        """Union of the action scopes of all usable policies, keyed by feature."""
        merged: dict[str, dict[str, dict[str, list[str]]]] = {}
        for view in self.views:
            for feature, actions in view.action_scopes.items():
                target = merged.setdefault(feature, {})
                for action, scope in actions.items():
                    current = target.setdefault(action, {k: [] for k in SCOPE_KEYS})
                    for key in SCOPE_KEYS:
                        for value in scope.get(key, []):
                            if value not in current[key]:
                                current[key].append(value)
        return {feature: {"actionScopes": actions} for feature, actions in merged.items()}


def build_entitlement(
    licence_type: str, policy_rows: Iterable[Mapping[str, Any]]
) -> UserEntitlement:
    views = [policy_view(row) for row in policy_rows]
    usable = [v for v in views if licence_type in v.capsule.licence_types]
    entitlement = Entitlement.from_capsules([v.capsule for v in usable], licence_type=licence_type)
    return UserEntitlement(entitlement=entitlement, views=usable)


USER_SQL = (
    "SELECT id, name, email, phone, status, tags, hierarchy_node_id, licence_type,"
    " licence_expires_at, is_owner, last_active_at, mobile_country_code, mobile_verified_at,"
    " password_changed_at, second_step_at,"
    " (SELECT g.second_step_rule FROM platform.governance_settings g) AS second_step_rule,"
    " EXISTS (SELECT 1 FROM platform.staff_members m"
    " WHERE m.user_id = users.id AND m.status = 1) AS is_staff"
    " FROM platform.users WHERE auth_subject = %s"
)
ROLES_SQL = (
    "SELECT r.id, r.name FROM platform.user_roles ur"
    " JOIN platform.roles r ON r.id = ur.role_id"
    " WHERE ur.user_id = %s AND r.status = 1 ORDER BY r.name"
)
POLICIES_SQL = (
    "SELECT DISTINCT p.id, p.name, p.licence_type, p.is_system, p.policy_payload"
    " FROM platform.user_roles ur"
    " JOIN platform.roles r ON r.id = ur.role_id AND r.status = 1"
    " JOIN platform.role_policies rp ON rp.role_id = r.id"
    " JOIN platform.policies p ON p.id = rp.policy_id AND p.status = 1"
    " WHERE ur.user_id = %s ORDER BY p.name, p.id"
)
COMPANY_LOCATIONS_SQL = (
    "SELECT c.id, c.name, c.code, coalesce(array_agg(l.id) FILTER (WHERE l.id IS NOT NULL),"
    " '{}') AS location_ids"
    " FROM platform.companies c LEFT JOIN platform.locations l ON l.company_id = c.id"
    " WHERE c.status = 1 GROUP BY c.id ORDER BY c.name, c.id"
)


async def load_user(cur: AsyncCursor, auth_subject: str) -> dict[str, Any] | None:
    await cur.execute(USER_SQL, (auth_subject,))
    return await cur.fetchone()


async def load_roles(cur: AsyncCursor, user_id: str) -> list[dict[str, Any]]:
    await cur.execute(ROLES_SQL, (user_id,))
    return list(await cur.fetchall())


def read_only_entitlement(access: UserEntitlement) -> UserEntitlement:
    """The same access with only view and export actions (009 T18, plan A20): a tenant seven
    days past its plan's expiry reads and exports and changes nothing until it pays."""
    views = []
    for view in access.views:
        grants = read_grants(view.capsule.grants)
        scopes = {
            feature: {a: s for a, s in actions.items() if a in grants.get(feature, frozenset())}
            for feature, actions in view.action_scopes.items()
        }
        views.append(
            PolicyView(
                capsule=view.capsule.model_copy(update={"grants": grants}),
                flags=view.flags,
                action_scopes={f: a for f, a in scopes.items() if a},
            )
        )
    entitlement = Entitlement.from_capsules(
        [v.capsule for v in views], licence_type=access.entitlement.licence_type
    )
    return UserEntitlement(entitlement=entitlement, views=views)


async def load_user_entitlement(cur: AsyncCursor, user: Mapping[str, Any]) -> UserEntitlement:
    await cur.execute(POLICIES_SQL, (user["id"],))
    rows = [await with_dynamic(cur, row) for row in await cur.fetchall()]
    access = build_entitlement(user["licence_type"], rows)
    return read_only_entitlement(access) if await tenant_read_only(cur) else access


async def active_companies(cur: AsyncCursor) -> list[dict[str, Any]]:
    """Active companies of the tenant with the ids of their locations."""
    await cur.execute(COMPANY_LOCATIONS_SQL)
    return list(await cur.fetchall())
