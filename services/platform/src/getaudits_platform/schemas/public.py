"""Public API v1 models of the platform (feature 011 T4, T5; FR-011-07, 16 to 19; plan A9, A10).

Separate from the product models, so a product change never changes v1.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal, Self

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


class LocationBatchIn(PublicInput):
    """Rows are checked one by one, so a bad row fails alone (FR-011-16)."""

    items: Annotated[list[dict], Field(min_length=1, max_length=MAX_BATCH)]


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
