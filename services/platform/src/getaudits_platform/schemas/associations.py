"""Associations (FR-002-40 to 43; plan A19)."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import Field, StringConstraints, field_validator

from getaudits_platform.schemas.base import ApiModel

AppliesTo = Literal["locations", "custom_fields", "all"]
Name = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]
Ids = Annotated[list[str], Field(default_factory=list, max_length=500)]


def _unique_ids(values: list[str]) -> list[str]:
    out: list[str] = []
    for value in values:
        lowered = value.strip().lower()
        if len(lowered) != 32 or any(ch not in "0123456789abcdef" for ch in lowered):
            raise ValueError("Ids are 32 lowercase hex characters")
        if lowered not in out:
            out.append(lowered)
    return out


class AssociationIn(ApiModel):
    name: Name | None = Field(
        default=None,
        description="Blank takes the custom fields' labels; a taken name gets a number",
    )
    applies_to: AppliesTo = "all"
    checklist_ids: Ids
    checklist_department_ids: Ids
    checklist_tag_ids: Ids
    company_id: str | None = Field(default=None, description="Blank means every company")
    location_ids: Ids
    custom_field_ids: Ids

    @field_validator(
        "checklist_ids",
        "checklist_department_ids",
        "checklist_tag_ids",
        "location_ids",
        "custom_field_ids",
    )
    @classmethod
    def _ids(cls, values: list[str]) -> list[str]:
        return _unique_ids(values)

    @field_validator("company_id")
    @classmethod
    def _company(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        return _unique_ids([value])[0]


class NamedRef(ApiModel):
    id: str
    name: str


class FieldRef(ApiModel):
    id: str
    label: str


class AssociationOut(ApiModel):
    id: str
    name: str
    applies_to: str
    checklist_ids: list[str]
    checklist_department_ids: list[str]
    checklist_tag_ids: list[str]
    company: NamedRef | None = Field(description="Empty means every company")
    locations: list[NamedRef]
    custom_fields: list[FieldRef]
    status: int = Field(description="1 active, 2 archived")
    created_at: datetime
    updated_at: datetime
