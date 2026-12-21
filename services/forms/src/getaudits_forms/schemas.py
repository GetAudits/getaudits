"""Request and response models for the checklist API (003 T7; FR-003-01 to 07)."""

from datetime import datetime
from typing import Annotated, Any, Literal

from getaudits_shared.checklist import Content
from getaudits_shared.pagination import PageParams
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)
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


class ChecklistCreateIn(ChecklistIn):
    """Details for a new checklist; `origin: "ai"` with `content` creates it from a Copilot
    draft, labelled AI draft until a person edits or publishes it (010 T5; FR-010-07)."""

    origin: Literal["ai"] | None = None
    content: Content | None = None

    @model_validator(mode="after")
    def _content_only_from_ai(self) -> "ChecklistCreateIn":
        if (self.origin == "ai") != (self.content is not None):
            raise ValueError("content is given only with origin ai, and origin ai needs content")
        return self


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
    max_score: float
    created_at: datetime
    updated_at: datetime
    # 008 FR-008-12: the library template and version it was made from, if any.
    source_template_id: str | None = None
    source_template_version: int | None = None
    # Created from a Copilot draft and not yet edited or published by a person (FR-010-07).
    ai_drafted: bool = False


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


MAX_CONTENT_BYTES = 2_000_000  # BR-003-05


class DraftIn(_Camel):
    """A whole draft, saved against the revision the editor started from (plan A8)."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")

    revision: Annotated[int, Field(ge=0)]
    content: Content


class DraftOut(_Camel):
    """The draft; with no draft yet, the published content at revision 0 (FR-003-31)."""

    checklist_id: str
    version_id: str | None
    has_draft: bool
    revision: int
    content: dict[str, Any]
    updated_at: datetime


class PublishIn(_Camel):
    revision: Annotated[int, Field(ge=1)] | None = None


class RevisionIn(_Camel):
    revision: Annotated[int, Field(ge=0)]


class ProblemOut(_Camel):
    code: str
    message: str
    page_id: str | None = None
    section_id: str | None = None
    question_id: str | None = None


class ProblemsOut(_Camel):
    problems: list[ProblemOut]


class VersionOut(_Camel):
    id: str
    number: int
    published_at: datetime
    published_by_name: str
    question_count: int
    section_count: int
    max_score: float


class VersionContentOut(VersionOut):
    content: dict[str, Any]


BulkAction = Literal["archive", "publish", "unpublish", "assign_department"]
MAX_BULK = 100


class BulkIn(_Camel):
    """One action on up to 100 checklists; each is done or refused on its own (FR-003-04)."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")

    action: BulkAction
    ids: Annotated[list[Id], Field(min_length=1, max_length=MAX_BULK)]
    department_id: Id | None = None

    @model_validator(mode="after")
    def _department_for_assign(self) -> "BulkIn":
        if (self.action == "assign_department") != (self.department_id is not None):
            raise ValueError("departmentId goes with assign_department, and only with it")
        self.ids = _unique(self.ids)
        return self


class BulkResult(_Camel):
    id: str
    ok: bool
    code: str | None = None
    message: str | None = None


class BulkOut(_Camel):
    results: list[BulkResult]


FavouriteName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)
]


class FavouriteIn(_Camel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")

    name: FavouriteName
    field_type: str
    settings: dict[str, Any]


class FavouriteRename(_Camel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")

    name: FavouriteName


class FavouriteOut(_Camel):
    id: str
    name: str
    field_type: str
    settings: dict[str, Any]
    updated_at: datetime


class FieldTypeOut(_Camel):
    code: str
    name: str
    description: str
    choice: bool
    numeric: bool
    defaults: dict[str, Any]


class FieldTypesOut(_Camel):
    types: list[FieldTypeOut]
    presets: list[dict[str, Any]]
    colours: list[str]


class PublishedQuery(PageParams):
    search: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] = ""


class PublishedOut(_Camel):
    checklist_id: str
    name: str
    version_id: str
    number: int
    question_count: int
    section_count: int
    max_score: float
    department_ids: list[str]
    tag_ids: list[str]
    published_at: datetime


class ModuleVersionOut(PublishedOut):
    content: dict[str, Any]
