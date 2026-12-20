"""Pieces the notifications routes share: camel-case models, recipients and the activity log."""

import re
from typing import Annotated, Any

from getaudits_shared.activity import write_activity
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator
from pydantic.alias_generators import to_camel

from getaudits_notifications.access import NotificationsContext

HexId = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{32}$")]
_ADDRESS = re.compile(r"^[^@\s<>,;]+@[^@\s<>,;]+\.[^@\s<>,;]+$")
MAX_PEOPLE = 200


class Camel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class CamelIn(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")


class Recipients(CamelIn):
    """Who a rule or notification is for: users, roles, the people at a level of the location's
    hierarchy (a hierarchy type id) and, for distribution rules only, plain addresses."""

    users: list[HexId] = Field(default_factory=list, max_length=MAX_PEOPLE)
    roles: list[HexId] = Field(default_factory=list, max_length=MAX_PEOPLE)
    hierarchy_level: HexId | None = None
    emails: list[str] = Field(default_factory=list, max_length=MAX_PEOPLE)

    @field_validator("emails")
    @classmethod
    def _plain_addresses(cls, value: list[str]) -> list[str]:
        out: list[str] = []
        for raw in value:
            address = raw.strip().lower()
            if len(address) > 320 or not _ADDRESS.match(address):
                raise ValueError(f"{raw!r} is not an email address")
            if address not in out:
                out.append(address)
        return out

    def empty(self) -> bool:
        return not (self.users or self.roles or self.hierarchy_level or self.emails)

    def stored(self) -> dict[str, Any]:
        return {
            "users": list(dict.fromkeys(self.users)),
            "roles": list(dict.fromkeys(self.roles)),
            "hierarchy_level": self.hierarchy_level,
            "emails": self.emails,
        }


class RecipientsOut(Camel):
    users: list[str] = Field(default_factory=list)
    roles: list[str] = Field(default_factory=list)
    hierarchy_level: str | None = None
    emails: list[str] = Field(default_factory=list)


async def log(
    ctx: NotificationsContext,
    action: str,
    entity_type: str,
    entity_id: str,
    before: dict | None,
    after: dict | None,
) -> None:
    await write_activity(
        ctx.cur,
        tenant_id=ctx.tenant_id,
        user_id=ctx.user_id,
        user_name=ctx.grant.user_name or "",
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        before=before,
        after=after,
        request_id=ctx.request_id,
        schema="notifications",
    )
