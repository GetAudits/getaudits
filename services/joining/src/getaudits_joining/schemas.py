"""Request and answer shapes of the joining service."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Annotated, Any, Literal

from getaudits_shared.ids import normalize_id
from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    SecretStr,
    StringConstraints,
    model_validator,
)
from pydantic.alias_generators import to_camel

Licence = Literal["FULL", "LITE", "GUEST"]
StaffRole = Literal["support", "support_lead", "product_owner"]
State = Literal["to_confirm", "waiting", "expired", "accepted", "withdrawn"]
Kind = Literal["person", "company", "staff"]
_EMAIL = re.compile(r"^[^@\s<>,;]+@[^@\s<>,;]+\.[^@\s<>,;]+$")
_DOMAIN = re.compile(r"^([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")


def _email(value: str) -> str:
    if not _EMAIL.match(value):
        raise ValueError("enter a full email address")
    return value.lower()


def _domain(value: str) -> str:
    value = value.lower().removeprefix("@")
    if not _DOMAIN.match(value):
        raise ValueError("enter a domain, such as example.com")
    return value


def _text(least: int, most: int) -> Any:
    return StringConstraints(strip_whitespace=True, min_length=least, max_length=most)


Id = Annotated[str, AfterValidator(normalize_id)]
Address = Annotated[str, _text(3, 254), AfterValidator(_email)]
Domain = Annotated[str, _text(3, 254), AfterValidator(_domain)]
Name = Annotated[str, _text(1, 60)]
MaybeName = Annotated[str, _text(0, 60)]
Message = Annotated[str, _text(0, 500)]


class ApiModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")


class PersonIn(ApiModel):
    """Someone new, or `userId` for a person invited the old way who has not signed in."""

    # Checked with the rest of the list, so one bad address does not refuse the others.
    email: Annotated[str, _text(0, 254)] = ""
    first_name: MaybeName = ""
    last_name: MaybeName = ""
    role_id: Id | None = None
    licence_type: Licence | None = None
    location_ids: Annotated[list[Id], Field(max_length=500)] = Field(default_factory=list)
    user_id: Id | None = None

    @model_validator(mode="after")
    def _complete(self) -> PersonIn:
        if self.user_id is None and (self.role_id is None or self.licence_type is None):
            raise ValueError("a role and a licence are needed")
        return self


class PeopleIn(ApiModel):
    people: Annotated[list[PersonIn], Field(min_length=1, max_length=200)]
    # Left out, the usual message from the settings is used; empty sends none.
    message: Message | None = None


class PersonResult(ApiModel):
    email: str
    code: str | None = None
    reason: str | None = None
    id: str | None = None
    sent: bool | None = None


class PeopleOut(ApiModel):
    people: list[PersonResult]


class CompanyIn(ApiModel):
    company_name: Annotated[str, _text(2, 120)]
    email: Address
    first_name: Name
    last_name: Name
    trial_days: Annotated[int, Field(ge=1, le=60)] = 14
    message: Message = ""


class ColleagueIn(ApiModel):
    email: Address
    first_name: MaybeName = ""
    last_name: MaybeName = ""
    role: StaffRole
    message: Message = ""


SHOWN = (
    "id",
    "kind",
    "email",
    "first_name",
    "last_name",
    "message",
    "invited_by",
    "invited_by_name",
    "created_at",
    "ends_at",
    "sent_at",
    "opened_at",
    "accepted_at",
)


class InvitationOut(ApiModel):
    id: str
    kind: Kind
    email: str
    first_name: str
    last_name: str
    state: State
    role: str | None = None
    licence_type: str | None = None
    location_names: list[str] = Field(default_factory=list)
    company_name: str | None = None
    trial_days: int | None = None
    message: str
    invited_by: str
    invited_by_name: str
    created_at: datetime
    ends_at: datetime
    sent_at: datetime | None = None
    opened_at: datetime | None = None
    accepted_at: datetime | None = None

    @classmethod
    def of(cls, row: dict[str, Any], now: datetime) -> InvitationOut:
        details, state = row["details"], row["state"]
        if state in ("to_confirm", "waiting") and row["ends_at"] <= now:
            state = "expired"
        return cls(
            **{k: row.get(k) for k in SHOWN},
            state=state,
            role=details.get("role") or details.get("role_name"),
            licence_type=details.get("licence_type"),
            location_names=details.get("location_names") or [],
            company_name=details.get("company_name"),
            trial_days=details.get("trial_days"),
        )


class SentOut(ApiModel):
    invitation: InvitationOut
    sent: bool


class LinkOut(ApiModel):
    link: str
    ends_at: datetime


class InvitationPage(ApiModel):
    items: list[InvitationOut]
    total: int
    total_pages: int
    page: int
    size: int
    counts: dict[State, int]


class SettingsIO(ApiModel):
    days: Literal[3, 7, 14, 30] = 7
    remind: bool = True
    domains: Annotated[list[Domain], Field(max_length=50)] = Field(default_factory=list)
    message: Message = ""


class LookIn(ApiModel):
    link: Annotated[str, _text(1, 200)]


class JoinIn(LookIn):
    first_name: Name
    last_name: Name
    # Secret, so no error, log line or debugger output repeats it.
    password: SecretStr = Field(max_length=256)
    accept_terms: Literal[True]


class Rule(ApiModel):
    code: str
    text: str


class LookOut(ApiModel):
    """An invitation that is over says only that, and who to ask."""

    state: State
    kind: Kind
    company_name: str
    invited_by_name: str
    email: str | None = None
    first_name: str | None = None
    last_name: str | None = None
    role: str | None = None
    licence_type: str | None = None
    location_names: list[str] = Field(default_factory=list)
    trial_days: int | None = None
    message: str | None = None
    ends_at: datetime | None = None
    password_rules: list[Rule] = Field(default_factory=list)


class JoinedOut(ApiModel):
    kind: Kind
    email: str
    company_code: str
