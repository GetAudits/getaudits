"""Users, licence seats and the people tree (feature 002; FR-002-05 to 15; plan A7, A9)."""

from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import Field, StringConstraints

from getaudits_platform.schemas.base import ApiModel

PersonName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Tier = Literal["FULL", "LITE", "GUEST"]
Tag = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Id = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{32}$")]
Phone = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^[0-9 ]{4,20}$")]
CountryCode = Annotated[str, StringConstraints(pattern=r"^\+[0-9]{1,4}$")]
# A plain shape check; the identity provider sends the invitation, which proves the address.
Email = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, to_lower=True, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
    ),
]


class UserInvite(ApiModel):
    first_name: PersonName
    last_name: PersonName
    email: Email
    mobile_country_code: CountryCode | None = None
    phone: Phone | None = None
    licence_type: Tier
    role_id: Id
    reports_to_user_id: Id | None = None
    tags: list[Tag] = Field(default_factory=list, max_length=50)
    licence_expires_at: datetime | None = None


class UserUpdate(ApiModel):
    """Only the fields sent change. Send null to clear an optional field."""

    first_name: PersonName | None = None
    last_name: PersonName | None = None
    mobile_country_code: CountryCode | None = None
    phone: Phone | None = None
    licence_type: Tier | None = None
    role_id: Id | None = None
    reports_to_user_id: Id | None = None
    tags: list[Tag] | None = Field(default=None, max_length=50)
    responsible_location_ids: list[Id] | None = Field(default=None, max_length=500)
    licence_expires_at: datetime | None = None


class UserOut(ApiModel):
    id: str
    name: str
    first_name: str | None
    last_name: str | None
    email: str | None
    mobile_country_code: str | None
    phone: str | None
    status: int = Field(description="1 active, 2 archived, 3 invited")
    display_status: Literal["active", "invited", "expired", "archived"]
    licence_type: str
    role_id: str | None
    role_name: str | None
    tags: list[str]
    reports_to_user_id: str | None
    reports_to_name: str | None
    responsible_location_ids: list[str]
    licence_expires_at: datetime | None
    last_active_at: datetime | None
    is_owner: bool
    # 031: an authenticator app is asked for at sign-in.
    second_step_on: bool = False
    created_at: datetime
    updated_at: datetime


class ActivityOut(ApiModel):
    id: str
    at: datetime
    action: str
    user_id: str | None
    user_name: str | None
    before: dict[str, Any] | None
    after: dict[str, Any] | None


class SeatsOut(ApiModel):
    licence_type: str
    used: int
    seats: int | None = Field(description="null when the tier has no limit")
    available: int | None


class LicenceSeatsOut(ApiModel):
    tiers: list[SeatsOut]
    no_access_count: int = Field(description="Active users whose role has no permission sets")


class PersonNode(ApiModel):
    id: str
    name: str
    reports_to_user_id: str | None


class PeopleTreeOut(ApiModel):
    items: list[PersonNode]


class ResponsibleUser(ApiModel):
    id: str
    name: str


class ResponsibleAtLocation(ApiModel):
    location_id: str
    users: list[ResponsibleUser]


class ResponsibleOut(ApiModel):
    """004 FR-004-04, plan A6: per location, the users responsible for it."""

    items: list[ResponsibleAtLocation]
