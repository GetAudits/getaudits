"""Request and response models for the checklist API (003 T7; FR-003-01 to 07)."""

from datetime import datetime
from typing import Annotated, Literal

from getaudits_shared.pagination import PageParams
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator
from pydantic.alias_generators import to_camel

Id = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{32}$")]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Description = Annotated[str, StringConstraints(max_length=2000)]
MAX_LINKS = 50  # tags or departments on one checklist

Status = Literal["draft", "published", "changes"]
Sort = Literal["updated", "name", "used"]


class _Camel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


def _unique(ids: list[str]) -> list[str]:
    return list(dict.fromkeys(ids))


class ChecklistIn(_Camel):
    """Checklist details (not its content, which the draft API edits)."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")

    name: Name
    description: Description = ""
    tag_ids: Annotated[list[Id], Field(max_length=MAX_LINKS)] = Field(default_factory=list)
    department_ids: Annotated[list[Id], Field(max_length=MAX_LINKS)] = Field(default_factory=list)

    @field_validator("tag_ids", "department_ids")
    @classmethod
    def _dedupe(cls, ids: list[str]) -> list[str]:
        return _unique(ids)


class ChecklistOut(_Camel):
    id: str
    name: str
    description: str
    tag_ids: list[str]
    department_ids: list[str]
    owner_user_id: str
    owner_name: str
    status: Status
    archived: bool
    in_use: bool
    published_version: int | None
    question_count: int
    section_count: int
    created_at: datetime
    updated_at: datetime


class ChecklistQuery(PageParams):
    """List filters (FR-003-02). `tag` lets the screen search by tag name: it resolves names to
    ids from the platform lookups and passes the ids, since forms stores ids only."""

    search: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] = ""
    status: Status | None = None
    department: Id | None = None
    owner: Id | None = None
    tag: Id | None = None
    archived: bool = False
    sort: Sort = "updated"
