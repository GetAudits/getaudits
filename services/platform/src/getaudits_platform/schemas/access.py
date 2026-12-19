"""Roles, permission sets and access preview (feature 002; FR-002-16 to 29; plan A5)."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import Field, StringConstraints

from getaudits_platform.schemas.base import ApiModel

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Description = Annotated[str, StringConstraints(max_length=2000)]
Id = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{32}$")]
Tag = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Tier = Literal["FULL", "LITE", "GUEST"]
Level = Literal["off", "read", "edit", "full"]
ExtraName = Annotated[str, StringConstraints(pattern=r"^[a-z_]{1,40}$")]


class PolicyIn(ApiModel):
    name: Name
    description: Description | None = None
    licence_type: Tier
    levels: dict[str, Level] = Field(default_factory=dict, description="Feature key to level")
    company_ids: list[Id] = Field(default_factory=list, description="Empty: all companies")
    location_ids: list[Id] = Field(default_factory=list, description="Empty: all locations")
    location_tags: list[Tag] = Field(default_factory=list, description="Dynamic selection")
    hierarchy_node_ids: list[Id] = Field(default_factory=list, description="Dynamic selection")
    department_ids: list[Id] = Field(
        default_factory=list, description="Checklists by department (dynamic); see plan A18"
    )
    checklist_ids: list[Id] = Field(default_factory=list, description="Specific checklists")
    checklist_tag_ids: list[Id] = Field(
        default_factory=list, description="Checklists by tag (dynamic)"
    )
    extras: dict[str, list[ExtraName]] = Field(
        default_factory=dict, description="Feature key to extra capabilities (004 plan A5)"
    )


class PolicyOut(ApiModel):
    id: str
    name: str
    description: str | None
    licence_type: str
    is_system: bool
    status: int = Field(description="1 active, 2 archived")
    levels: dict[str, str]
    company_ids: list[str]
    location_ids: list[str]
    location_tags: list[str]
    hierarchy_node_ids: list[str]
    department_ids: list[str]
    # Added in 002 T19 with defaults, so older clients keep working (contract check).
    checklist_ids: list[str] = Field(default_factory=list)
    checklist_tag_ids: list[str] = Field(default_factory=list)
    # Added in 004 T1 with a default, so older clients keep working (contract check).
    extras: dict[str, list[str]] = Field(default_factory=dict)
    role_count: int
    user_count: int
    created_at: datetime
    updated_at: datetime


class RoleIn(ApiModel):
    name: Name
    description: Description | None = None
    policy_ids: list[Id] = Field(max_length=50, description="At least one")


class RolePolicy(ApiModel):
    id: str
    name: str
    licence_type: str


class RoleOut(ApiModel):
    id: str
    name: str
    description: str | None
    licence_type: str = Field(description="The highest tier among its permission sets")
    is_system: bool
    status: int = Field(description="1 active, 2 archived")
    policies: list[RolePolicy]
    user_count: int
    created_at: datetime
    updated_at: datetime


class PreviewIn(ApiModel):
    user_ids: list[Id] = Field(default_factory=list, max_length=5)
    policy_ids: list[Id] = Field(default_factory=list, max_length=5)


class PreviewRow(ApiModel):
    feature: str
    label: str
    level: Literal["off", "read", "edit", "full", "outside"]


class PreviewCompany(ApiModel):
    company_id: str
    company_name: str
    rows: list[PreviewRow]


class PreviewSubject(ApiModel):
    id: str
    name: str
    kind: Literal["user", "policy"]
    licence_type: str
    companies: list[PreviewCompany]


class PreviewOut(ApiModel):
    subjects: list[PreviewSubject]
