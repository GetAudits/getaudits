"""What the actions service asks the platform's internal function (006 T7; plan A3).

Names, time zones, people and custom field definitions belong to the platform (ADR-002), so an
action copies them from there when it is raised rather than trusting what a caller sends.
"""

import os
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


def transport_from_env() -> Transport | None:
    return transport_for(
        os.environ.get("GETAUDITS_PLATFORM_FUNCTION"),
        os.environ.get("GETAUDITS_PLATFORM_INVOKE_URL"),
    )


class Platform:
    """Typed calls over a transport. A missing transport or a failed call is a 503, so a
    request (or a queued event, which is then retried) never goes ahead on guessed data."""

    def __init__(self, transport: Transport | None) -> None:
        self.transport = transport

    async def _call(self, op: str, tenant_id: str, **args: Any) -> Any:
        if self.transport is None:
            raise ApiError(503, "platform_unavailable", "The platform cannot be reached")
        try:
            return await self.transport.call(op, tenant_id, **args)
        except InternalCallError as exc:
            raise ApiError(503, "platform_unavailable", "The platform cannot be reached") from exc

    async def place(self, tenant_id: str, location_id: str) -> dict[str, Any] | None:
        """The location with its company and time zone, or None when it is not in the tenant."""
        try:
            return await self._call("place", tenant_id, location_id=location_id)
        except InternalRefusal as refusal:
            if refusal.code == "not_found":
                return None
            raise

    async def people(self, tenant_id: str, user_ids: list[str]) -> dict[str, dict[str, Any]]:
        """Active people with a current licence among the ids, by id."""
        if not user_ids:
            return {}
        rows = await self._call("recipients", tenant_id, users=sorted(set(user_ids)))
        return {r["id"]: r for r in rows}

    async def custom_fields(self, tenant_id: str, ids: list[str]) -> dict[str, dict[str, Any]]:
        if not ids:
            return {}
        rows = await self._call("custom_fields", tenant_id, ids=sorted(set(ids)))
        return {r["id"]: r for r in rows}
