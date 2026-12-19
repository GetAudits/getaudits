"""Tag categories and tags (FR-002-33 to 36, plan A13)."""

from datetime import datetime
from typing import Annotated

from pydantic import Field, StringConstraints

from getaudits_platform.schemas.base import ApiModel

# No ":" in either name: a record stores the label "<category>: <tag>" (plan A13).
CategoryName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40, pattern=r"^[^:]+$")
]
TagName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50, pattern=r"^[^:]+$")
]


class CategoryIn(ApiModel):
    name: CategoryName


class TagIn(ApiModel):
    category_id: str
    name: TagName


class TagRename(ApiModel):
    name: TagName


class Usage(ApiModel):
    locations: int
    users: int
    departments: int


class TagOut(ApiModel):
    id: str
    category_id: str
    name: str
    label: str = Field(description="The text records carry for this tag")
    status: int = Field(description="1 active, 2 archived")
    usage: Usage
    created_at: datetime
    updated_at: datetime


class CategoryOut(ApiModel):
    id: str
    name: str
    is_system: bool = Field(description="The Uncategorised category cannot be renamed or archived")
    status: int = Field(description="1 active, 2 archived")
    tags: list[TagOut]
    created_at: datetime
    updated_at: datetime


class UsageItem(ApiModel):
    id: str
    name: str


class TagUsage(ApiModel):
    locations: list[UsageItem]
    users: list[UsageItem]
    departments: list[UsageItem]
