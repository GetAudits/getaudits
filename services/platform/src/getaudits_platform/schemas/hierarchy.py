"""Location hierarchy (FR-002-44, plan A14)."""

from datetime import datetime
from typing import Annotated

from pydantic import Field, StringConstraints

from getaudits_platform.schemas.base import ApiModel

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Code = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]
Tag = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Id = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]


class HierarchyTypeIn(ApiModel):
    name: Name
    is_analytics_spine: bool = False


class HierarchyTypeOut(ApiModel):
    id: str
    type: str = Field(description="Stable key, made from the name when the type is created")
    name: str
    is_analytics_spine: bool
    status: int = Field(description="1 active, 2 archived")


class NodeCreate(ApiModel):
    hierarchy_type_id: Id
    parent_id: Id
    name: Name
    code: Code
    tags: Annotated[list[Tag], Field(default_factory=list, max_length=50)]


class NodeUpdate(ApiModel):
    name: Name
    code: Code
    tags: Annotated[list[Tag], Field(default_factory=list, max_length=50)]


class NodeMove(ApiModel):
    parent_id: Id


class NodeOut(ApiModel):
    id: str
    hierarchy_type_id: str
    hierarchy_type: str
    hierarchy_type_name: str
    parent_id: str | None
    name: str
    code: str
    path: str = Field(description="Ancestor ids from the root, each followed by '/'")
    tags: list[str]
    status: int = Field(description="1 active, 2 archived")
    child_count: int = Field(description="Active child nodes")
    location_count: int = Field(description="Active locations placed on this node")
    created_at: datetime
    updated_at: datetime
