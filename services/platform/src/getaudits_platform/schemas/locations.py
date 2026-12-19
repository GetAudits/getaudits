"""Locations and hierarchy nodes (FR-001-10, plan A8, A9, A16)."""

from datetime import datetime
from typing import Annotated

from getaudits_shared.timeutil import validate_timezone
from pydantic import AfterValidator, Field, StringConstraints, field_validator

from getaudits_platform.schemas.base import ApiModel
from getaudits_platform.schemas.companies import Code, Name

Text = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]
Tag = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
TimeZone = Annotated[str, AfterValidator(validate_timezone)]


class LocationIn(ApiModel):
    name: Name
    company_id: str
    code: Code | None = Field(default=None, description="Generated when omitted on create")
    tags: Annotated[list[Tag], Field(default_factory=list, max_length=50)]
    street: Text | None = None
    city: Text | None = None
    state: Text | None = None
    postcode: Text | None = None
    country: Text | None = None
    latitude: Annotated[float, Field(ge=-90, le=90)] | None = None
    longitude: Annotated[float, Field(ge=-180, le=180)] | None = None
    time_zone: TimeZone = Field(description="IANA time zone name, for example Asia/Kolkata")
    hierarchy_node_id: str | None = None

    @field_validator("tags")
    @classmethod
    def _unique_tags(cls, tags: list[str]) -> list[str]:
        return list(dict.fromkeys(tags))


class LocationOut(ApiModel):
    id: str
    company_id: str
    name: str
    code: str
    tags: list[str]
    street: str | None
    city: str | None
    state: str | None
    postcode: str | None
    country: str | None
    latitude: float | None
    longitude: float | None
    time_zone: str
    hierarchy_node_id: str | None
    status: int = Field(description="1 active, 2 archived")
    created_at: datetime
    updated_at: datetime


class HierarchyNodeOut(ApiModel):
    id: str
    hierarchy_type_id: str
    hierarchy_type: str
    parent_id: str | None
    name: str
    code: str
    path: str
    tags: list[str]
    status: int
