"""Public API v1 models of the platform (feature 011 T4, T5; FR-011-07, 16 to 19; plan A9, A10).

Separate from the product models, so a product change never changes v1.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any, Literal, Self

from getaudits_shared.public_api import PublicInput, PublicModel
from pydantic import Field, StringConstraints, field_validator, model_validator

from getaudits_platform.schemas.companies import Code, Name
from getaudits_platform.schemas.locations import Tag, Text, TimeZone

# Visible ASCII without "/", so an id fits in one path segment (migration 0013).
EXTERNAL_ID_PATTERN = r"^[\x21-\x2e\x30-\x7e]{1,100}$"
ExternalId = Annotated[str, StringConstraints(pattern=EXTERNAL_ID_PATTERN)]
MAX_BATCH = 500


class LocationPut(PublicInput):
    """A location as the customer's system holds it. The company is given by GetAudits id or by
    its code, exactly one of the two."""

    name: Name
    code: Code | None = Field(default=None, description="Generated when omitted on create")
    company_id: str | None = None
    company_code: str | None = Field(default=None, max_length=50)
    street: Text | None = None
    city: Text | None = None
    state: Text | None = None
    postcode: Text | None = None
    country: Text | None = None
    latitude: Annotated[float, Field(ge=-90, le=90)] | None = None
    longitude: Annotated[float, Field(ge=-180, le=180)] | None = None
    time_zone: TimeZone = Field(description="IANA time zone name, for example Europe/London")
    tags: Annotated[list[Tag], Field(default_factory=list, max_length=50)]
    active: bool = Field(default=True, description="false archives the location")

    @field_validator("tags")
    @classmethod
    def _unique_tags(cls, tags: list[str]) -> list[str]:
        return list(dict.fromkeys(tags))

    @model_validator(mode="after")
    def _one_company(self) -> Self:
        if (self.company_id is None) == (self.company_code is None):
            raise ValueError("Give exactly one of companyId and companyCode")
        return self


class LocationBatchItem(LocationPut):
    external_id: ExternalId


class BatchIn(PublicInput):
    """Rows are checked one by one, so a bad row fails alone (FR-011-16 to 18)."""

    items: Annotated[list[Any], Field(min_length=1, max_length=MAX_BATCH)]


class PublicLocation(PublicModel):
    id: str
    external_id: str | None
    name: str
    code: str
    company_id: str
    street: str | None
    city: str | None
    state: str | None
    postcode: str | None
    country: str | None
    latitude: float | None
    longitude: float | None
    time_zone: str
    tags: list[str]
    active: bool
    created_at: datetime
    updated_at: datetime


class RowError(PublicModel):
    code: str
    message: str
    details: object | None = None


class BatchRow(PublicModel):
    external_id: str | None
    outcome: Literal["created", "updated", "unchanged", "failed"]
    id: str | None = None
    error: RowError | None = None


class BatchOut(PublicModel):
    created: int
    updated: int
    unchanged: int
    failed: int
    items: list[BatchRow]


class ExternalIdIn(PublicInput):
    external_id: ExternalId


# Departments (FR-011-18)

DepartmentName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)
]
DepartmentIcon = Literal[
    "building",
    "factory",
    "store",
    "warehouse",
    "kitchen",
    "office",
    "truck",
    "hospital",
    "school",
    "hotel",
    "tools",
    "shield",
]


class DepartmentPut(PublicInput):
    name: DepartmentName
    icon: DepartmentIcon = "building"
    tags: Annotated[list[Tag], Field(default_factory=list, max_length=50)]
    active: bool = Field(default=True, description="false archives the department")

    @field_validator("tags")
    @classmethod
    def _unique_tags(cls, tags: list[str]) -> list[str]:
        return list(dict.fromkeys(tags))


class DepartmentBatchItem(DepartmentPut):
    external_id: ExternalId


class PublicDepartment(PublicModel):
    id: str
    external_id: str | None
    name: str
    icon: str
    tags: list[str]
    active: bool
    created_at: datetime
    updated_at: datetime


# Users (FR-011-17)

PersonName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Tier = Literal["FULL", "LITE", "GUEST"]
Phone = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^[0-9 ]{4,20}$")]
CountryCode = Annotated[str, StringConstraints(pattern=r"^\+[0-9]{1,4}$")]
Email = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, to_lower=True, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
    ),
]


class UserPut(PublicInput):
    """A person as the customer's system holds them. The role is given by id or by name, exactly
    one of the two; locations by GetAudits id or external id; the manager by external id."""

    first_name: PersonName
    last_name: PersonName
    email: Email = Field(description="Cannot change once the user exists")
    mobile_country_code: CountryCode | None = None
    phone: Phone | None = None
    licence_type: Tier
    role_id: str | None = None
    role_name: str | None = Field(default=None, max_length=200)
    manager_external_id: ExternalId | None = None
    location_ids: Annotated[list[str], Field(default_factory=list, max_length=500)]
    location_external_ids: Annotated[list[ExternalId], Field(default_factory=list, max_length=500)]
    tags: Annotated[list[Tag], Field(default_factory=list, max_length=50)]
    licence_expires_at: datetime | None = None
    active: bool = Field(default=True, description="false archives the user")

    @field_validator("tags")
    @classmethod
    def _unique_tags(cls, tags: list[str]) -> list[str]:
        return list(dict.fromkeys(tags))

    @model_validator(mode="after")
    def _one_role(self) -> Self:
        if (self.role_id is None) == (self.role_name is None):
            raise ValueError("Give exactly one of roleId and roleName")
        return self


class UserBatchItem(UserPut):
    external_id: ExternalId


class PublicUser(PublicModel):
    id: str
    external_id: str | None
    name: str
    first_name: str | None
    last_name: str | None
    email: str | None
    mobile_country_code: str | None
    phone: str | None
    licence_type: str
    role_id: str | None
    role_name: str | None
    manager_id: str | None
    manager_external_id: str | None
    location_ids: list[str]
    tags: list[str]
    licence_expires_at: datetime | None
    status: Literal["active", "invited", "expired", "archived"]
    active: bool
    created_at: datetime
    updated_at: datetime
