"""What the workflows service asks the platform's internal function (009 T3; plan A4).

Users, roles and the reporting line belong to the platform (ADR-002), so a level's approvers are
resolved when the level starts: the users it names, the active holders of its roles and, when the
level says so, the submitter's manager. Only active users with a licence come back. A missing
transport or a failed call is a 503: no approval starts or moves on a guessed list, and the
queued event is retried.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

from getaudits_shared.errors import ApiError
from getaudits_shared.internal import (
    HttpInvokeTransport,
    InternalCallError,
    InternalRefusal,
    InvokeTransport,
)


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
    user_id: str
    name: str


@dataclass(frozen=True)
class Submitter:
    """The submitter as the platform knows them now: their manager and active roles."""

    user_id: str
    manager_id: str | None
    role_ids: tuple[str, ...]


def _unavailable(exc: Exception | None = None) -> ApiError:
    error = ApiError(503, "platform_unavailable", "The platform service cannot be reached")
    if exc is not None:
        error.__cause__ = exc
    return error


class Platform:
    def __init__(self, transport: Transport | None) -> None:
        self.transport = transport

    async def _call(self, op: str, tenant_id: str, **args: Any) -> Any:
        if self.transport is None:
            raise _unavailable()
        try:
            return await self.transport.call(op, tenant_id, **args)
        except InternalRefusal as refusal:
            if refusal.code == "not_found":
                return None
            raise _unavailable(refusal) from refusal
        except InternalCallError as exc:
            raise _unavailable(exc) from exc

    async def submitter(self, tenant_id: str, user_id: str | None) -> Submitter | None:
        """The submitter's manager and roles; None when there is no such user."""
        if not user_id:
            return None
        row = await self._call("user", tenant_id, user_id=user_id)
        if row is None:
            return None
        return Submitter(
            user_id=row["id"],
            manager_id=row.get("manager_id"),
            role_ids=tuple(row.get("role_ids") or ()),
        )

    async def people(self, tenant_id: str, *, users: list[str], roles: list[str]) -> list[Person]:
        """Active users named directly or holding one of the roles."""
        if not users and not roles:
            return []
        rows = await self._call("recipients", tenant_id, users=users, roles=roles)
        return [Person(user_id=r["id"], name=r["name"]) for r in rows or []]
