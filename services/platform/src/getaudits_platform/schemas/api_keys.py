"""Public API keys (feature 011 T1; FR-011-01, 02, 05)."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import Field, StringConstraints

from getaudits_platform.schemas.base import ApiModel

Permission = Literal[
    "reporting:read",
    "locations:write",
    "users:write",
    "departments:write",
    "actions:read",
    "actions:write",
    "schedules:read",
    "schedules:write",
]
Id = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{32}$")]
KeyName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class ApiKeyIn(ApiModel):
    name: KeyName
    permissions: list[Permission] = Field(min_length=1)
    company_ids: list[Id] = Field(default_factory=list, max_length=200)
    location_ids: list[Id] = Field(default_factory=list, max_length=500)
    expires_at: datetime | None = None


class ApiKeyOut(ApiModel):
    id: str
    name: str
    prefix: str
    permissions: list[str]
    company_ids: list[str]
    location_ids: list[str]
    status: Literal["active", "expired", "revoked"]
    created_at: datetime
    created_by_name: str
    last_used_at: datetime | None
    expires_at: datetime | None
    revoked_at: datetime | None
    previous_secret_until: datetime | None


class ApiKeySecretOut(ApiModel):
    """Returned once, by create and rotate: the whole key, which is never shown again."""

    key: ApiKeyOut
    secret: str


class ApiKeyLimits(ApiModel):
    per_second: int
    burst: int
    per_day: int
    max_active_keys: int
    best_effort: bool


class ApiKeyList(ApiModel):
    items: list[ApiKeyOut]
    limits: ApiKeyLimits
