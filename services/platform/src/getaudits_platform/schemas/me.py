"""`GET /me`: who am I and what can I see."""

from typing import Any

from getaudits_platform.schemas.base import ApiModel
from getaudits_platform.schemas.get_started import MeGetStarted
from getaudits_platform.schemas.governance import MeGovernance


class MeUser(ApiModel):
    id: str
    name: str
    email: str | None
    phone: str | None
    license_type: str
    role_ids: list[str]
    role_names: list[str]
    tags: list[str]
    hierarchy_node_id: str | None


class MeTenant(ApiModel):
    id: str
    name: str
    code: str


class CompanyRef(ApiModel):
    id: str
    name: str
    code: str


class PolicyCapsuleOut(ApiModel):
    policy_id: str
    policy_name: str
    entity_ids: list[str]
    department_ids: list[str]
    location_ids: list[str]
    checklist_ids: list[str]
    flags: dict[str, Any]


class ActionScope(ApiModel):
    hierarchy_paths: list[str]
    tags: list[str]
    exact_entity_ids: list[str]
    departments: list[str]


class FeaturePolicy(ApiModel):
    action_scopes: dict[str, ActionScope]


class EntitlementOut(ApiModel):
    policy_capsules: list[PolicyCapsuleOut]
    policies: dict[str, FeaturePolicy]
    flags: dict[str, Any]
    action_plan_limit: int | None
    user_flags: dict[str, Any]


class MeResponse(ApiModel):
    user: MeUser
    tenant: MeTenant
    companies: list[CompanyRef]
    entitlement: EntitlementOut
    # Feature 008 T4 (plan A7): whether the host sends this person to the get started page.
    get_started: MeGetStarted | None = None
    # Feature 009 T14 (plan A10): location capture, photo stamps and the tenant's date format.
    governance: MeGovernance | None = None
