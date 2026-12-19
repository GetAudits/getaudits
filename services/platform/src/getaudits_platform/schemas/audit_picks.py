"""Audit start screen reads (005 T4; FR-005-02 to 04; plan A8)."""

from getaudits_platform.schemas.base import ApiModel
from getaudits_platform.schemas.schedule_picks import PickLocation, PickPerson


class AvailabilityRule(ApiModel):
    """An active association that limits checklists to locations (002 FR-002-43). A checklist
    it matches, by id, department or tag, is available only at its locations (and company, when
    set); a checklist no rule matches is available everywhere the caller's scope allows."""

    id: str
    checklist_ids: list[str]
    department_ids: list[str]
    tag_ids: list[str]
    company_id: str | None = None
    location_ids: list[str]


class AuditPicksOut(ApiModel):
    """Active locations of one company in the caller's audits scope, the people the caller may
    name as auditor (everyone active with `audit:portal:others`, otherwise themselves), and the
    checklist availability rules."""

    locations: list[PickLocation]
    users: list[PickPerson]
    rules: list[AvailabilityRule]


class SetupField(ApiModel):
    id: str
    field_name: str
    display_name: str | None = None
    field_type: str
    options: list[str]
    default_value: str | None = None
    mandatory: bool


class AuditSetupOut(ApiModel):
    """Active custom fields that active associations attach to the checklist and location."""

    fields: list[SetupField]
