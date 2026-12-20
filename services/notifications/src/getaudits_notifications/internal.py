"""What the notifications service asks the platform's internal function (006 T24; plan A4, A20).

Users, roles and the hierarchy belong to the platform (ADR-002), so recipients are resolved at
send time: only active users with a licence come back, with their name and email. A missing
transport or a failed call is a 503, so nothing is sent to a guessed list; the queued event is
then retried.
"""

from dataclasses import dataclass
from typing import Any, Protocol

from getaudits_shared.errors import ApiError
from getaudits_shared.internal import HttpInvokeTransport, InternalCallError, InvokeTransport


class Transport(Protocol):
    async def call(self, op: str, tenant_id: str, **args: Any) -> Any: ...


def transport_for(function_name: str | None, invoke_url: str | None) -> Transport | None:
    """The Lambda function in AWS, the local internal app on this machine, or none."""
    if function_name:
        return InvokeTransport(function_name)
    if invoke_url:
        return HttpInvokeTransport(invoke_url)
    return None


@dataclass(frozen=True)
class Person:
    """One recipient: a user (with or without an email) or a plain address."""

    user_id: str | None
    name: str
    email: str | None


class Platform:
    def __init__(self, transport: Transport | None) -> None:
        self.transport = transport

    async def people(
        self,
        tenant_id: str,
        *,
        users: list[str] | None = None,
        roles: list[str] | None = None,
        location_id: str | None = None,
        hierarchy_level: str | None = None,
    ) -> list[Person]:
        """Active users named directly, holding one of the roles, or (with a location and a
        hierarchy level) on the location's node or its ancestor of that level."""
        users, roles = list(users or []), list(roles or [])
        level = hierarchy_level if location_id else None
        if not users and not roles and level is None:
            return []
        if self.transport is None:
            raise ApiError(503, "platform_unavailable", "The platform service cannot be reached")
        args: dict[str, Any] = {"users": users, "roles": roles}
        if location_id:
            args["location_id"] = location_id
        if level:
            args["hierarchy_level"] = level
        try:
            rows = await self.transport.call("recipients", tenant_id, **args)
        except InternalCallError as exc:
            raise ApiError(
                503, "platform_unavailable", "The platform service cannot be reached"
            ) from exc
        return [Person(user_id=r["id"], name=r["name"], email=r.get("email")) for r in rows]

    async def audience(
        self,
        tenant_id: str,
        *,
        roles: list[str] | None = None,
        location_ids: list[str] | None = None,
        user_id: str | None = None,
    ) -> list[str]:
        """Active people in a broadcast's audience (no roles and no locations: everyone); with
        `user_id`, that person if they are in it (006 T25; FR-006-39)."""
        if self.transport is None:
            raise ApiError(503, "platform_unavailable", "The platform service cannot be reached")
        args: dict[str, Any] = {
            "roles": list(roles or []),
            "location_ids": list(location_ids or []),
        }
        if user_id:
            args["user_id"] = user_id
        try:
            answer = await self.transport.call("audience", tenant_id, **args)
        except InternalCallError as exc:
            raise ApiError(
                503, "platform_unavailable", "The platform service cannot be reached"
            ) from exc
        return list(answer["user_ids"])
