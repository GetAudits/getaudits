"""Departments (FR-002-30 to 32, plan A2: built-in icons only)."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import Field, StringConstraints

from getaudits_platform.schemas.base import ApiModel

# Built-in icon keys (plan A2). The web UI kit draws each key; image upload comes with 005.
ICONS = (
    "building",
    "factory",
    "store",
    "warehouse",
    "kitchen",
    "office",
    "truck",
    "hospital",
    "school",
    "hotel",
    "tools",
    "shield",
)
Icon = Literal[
    "building",
    "factory",
    "store",
    "warehouse",
    "kitchen",
    "office",
    "truck",
    "hospital",
    "school",
    "hotel",
    "tools",
    "shield",
]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Tag = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class DepartmentIn(ApiModel):
    name: Name
    icon: Icon = "building"
    tags: Annotated[list[Tag], Field(default_factory=list, max_length=50)]


class DepartmentOut(ApiModel):
    id: str
    name: str
    icon: str
    tags: list[str]
    status: int = Field(description="1 active, 2 archived")
    created_at: datetime
    updated_at: datetime
