"""Feature access catalogue response (feature 002)."""

from pydantic import Field

from getaudits_platform.schemas.base import ApiModel


class CatalogueExtraOut(ApiModel):
    name: str
    action: str
    tiers: list[str]


class CatalogueRowOut(ApiModel):
    feature: str
    label: str
    group: str
    ceiling: dict[str, str]
    coming_soon: bool
    actions_by_level: dict[str, list[str]]
    # Added in 004 T1 with a default (contract check): extra capabilities on the row.
    extras: list[CatalogueExtraOut] = Field(default_factory=list)


class CatalogueOut(ApiModel):
    levels: list[str]
    rows: list[CatalogueRowOut]
