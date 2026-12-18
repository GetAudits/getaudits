"""Feature access catalogue response (feature 002)."""

from getaudits_platform.schemas.base import ApiModel


class CatalogueRowOut(ApiModel):
    feature: str
    label: str
    group: str
    ceiling: dict[str, str]
    coming_soon: bool
    actions_by_level: dict[str, list[str]]


class CatalogueOut(ApiModel):
    levels: list[str]
    rows: list[CatalogueRowOut]
