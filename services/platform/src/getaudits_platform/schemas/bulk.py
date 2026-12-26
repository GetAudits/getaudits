"""Change many at once (feature 032)."""

from datetime import datetime
from typing import Annotated, Literal, Self

from pydantic import Field, model_validator

from getaudits_platform.schemas.base import ApiModel
from getaudits_platform.schemas.locations import Tag, TimeZone

MOST = 500
Id = Annotated[str, Field(pattern="^[0-9a-f]{32}$")]
Labels = Annotated[list[Tag], Field(default_factory=list, max_length=20)]
Sites = Annotated[list[Id], Field(default_factory=list, max_length=MOST)]
Kind = Literal["location", "user"]
ItemState = Literal["ready", "same", "refused", "changed", "skipped", "undone", "kept"]


class _Change(ApiModel):
    add_tags: Labels
    remove_tags: Labels

    @model_validator(mode="after")
    def _asks_for_something(self) -> Self:
        if not any(getattr(self, f) or f not in _LISTS for f in self.model_fields_set):
            raise ValueError("Choose at least one thing to change")
        if any(f in self.model_fields_set and getattr(self, f, 1) is None for f in _NEVER_EMPTY):
            raise ValueError("A role and a time zone cannot be empty")
        if set(self.add_tags) & set(self.remove_tags):
            raise ValueError("The same tag cannot be added and removed")
        return self


_NEVER_EMPTY = ("role_id", "time_zone")
_LISTS = ("add_tags", "remove_tags", "add_locations", "remove_locations")


class LocationChange(_Change):
    """A field left out stays as it is; an empty hierarchy place takes it out of the hierarchy."""

    hierarchy_node_id: Id | None = None
    time_zone: TimeZone | None = None


class UserChange(_Change):
    """The licence follows the role. An empty `reportsToUserId` leaves the person reporting to
    nobody."""

    role_id: Id | None = None
    reports_to_user_id: Id | None = None
    add_locations: Sites
    remove_locations: Sites


class LocationMatch(ApiModel):
    """The filters of the Locations list."""

    search: str | None = None
    name: str | None = None
    company_id: Id | None = None
    code: str | None = None
    tags: list[str] | None = None
    address: str | None = None


class UserMatch(ApiModel):
    """The filters of the Users list."""

    search: str | None = None
    licence: Literal["FULL", "LITE", "GUEST"] | None = None
    role_id: Id | None = None
    tag: str | None = None
    reports_to: Id | None = None
    status: Literal["active", "invited", "expired"] | None = None
    expires_before: datetime | None = None
    access: Literal["none", "defined"] | None = None


class _Check(ApiModel):
    ids: Annotated[list[Id], Field(max_length=MOST)] | None = None

    @model_validator(mode="after")
    def _one_way_to_choose(self) -> Self:
        if bool(self.ids) == (getattr(self, "match", None) is not None):
            raise ValueError("Send either ids or match")
        return self


class LocationCheck(_Check):
    match: LocationMatch | None = None
    change: LocationChange


class UserCheck(_Check):
    match: UserMatch | None = None
    change: UserChange


class BulkField(ApiModel):
    """One field of one record in words: names, not ids."""

    field: Literal["tags", "hierarchy", "timeZone", "role", "licence", "reportsTo", "locations"]
    before: str
    after: str


class BulkItemOut(ApiModel):
    id: str
    name: str
    state: ItemState
    reason: str | None
    fields: list[BulkField]


class BulkChangeOut(ApiModel):
    id: str
    kind: Kind
    created_at: datetime
    created_by_name: str
    applied_at: datetime | None
    undone_at: datetime | None
    undone_by_name: str | None
    # How many records are in each state; a state with none is left out.
    counts: dict[str, int]
    # What was asked for, in words, for example "Role, Tags".
    summary: str
    can_undo: bool
