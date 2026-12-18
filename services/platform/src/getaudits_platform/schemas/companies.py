"""Companies (FR-001-10, plan A7 and A8)."""

from datetime import datetime
from typing import Annotated

from pydantic import Field, StringConstraints

from getaudits_platform.schemas.base import ApiModel

Code = Annotated[
    str, StringConstraints(strip_whitespace=True, pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,49}$")
]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


class CompanyIn(ApiModel):
    name: Name
    code: Code | None = Field(default=None, description="Generated when omitted on create")
    description: Annotated[str, StringConstraints(max_length=2000)] | None = None


class CompanyOut(ApiModel):
    id: str
    name: str
    code: str
    description: str | None
    status: int = Field(description="1 active, 2 archived")
    created_at: datetime
    updated_at: datetime
