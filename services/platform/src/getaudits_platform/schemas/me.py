"""`GET /me`: who am I and what can I see."""

from typing import Any

from pydantic import Field

from getaudits_platform.schemas.base import ApiModel
from getaudits_platform.schemas.billing import MeBilling
from getaudits_platform.schemas.get_started import MeGetStarted
from getaudits_platform.schemas.governance import MeGovernance
from getaudits_platform.schemas.help import MeAnnouncement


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
    # 009 T18: the account Owner sees billing and the renewal banner.
    is_owner: bool = False
    # 009 T29 (FR-009-36, 37): a verified mobile signs in by code; an expired password is changed
    # before anything else.
    mobile_verified: bool = False
    must_change_password: bool = False
    # 031: with a required second step off, nothing but setting it up is answered.
    second_step_on: bool = False
    second_step_required: bool = False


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
    # 009 T18 (FR-009-33): renewal and read only state for the host's banner.
    billing: MeBilling | None = None
    # 027 (FR-027-12): what GetAudits tells its customers now.
    announcements: list[MeAnnouncement] = Field(default_factory=list)
