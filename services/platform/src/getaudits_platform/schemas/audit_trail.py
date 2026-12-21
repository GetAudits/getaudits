"""The audit trail (feature 009 T16; FR-009-21; AC-009-07; plan A11)."""

from datetime import datetime

from getaudits_platform.schemas.base import ApiModel


class TrailEntry(ApiModel):
    """One change in one module: who, what record, which action, when, and which fields."""

    id: str
    at: datetime
    user_id: str | None
    user_name: str | None
    module: str
    record_type: str
    record_id: str
    reference: str | None
    action: str
    summary: list[str]


class TrailPage(ApiModel):
    items: list[TrailEntry]
    total: int
    total_pages: int
    page: int
    size: int


class TrailFacets(ApiModel):
    """The modules, record types and actions the tenant's trail holds, for the filters."""

    modules: list[str]
    record_types: list[str]
    actions: list[str]
