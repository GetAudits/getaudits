"""The internal functions analytics reads (007 plan A4 to A6, A16; ADR-002).

Submitted audits come from audits, action snapshots from actions, occurrence counts from
schedules and locations from the platform. A missing transport or a failed call is a 503, so a
figure is never shown from guessed data.
"""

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


async def call(transport: Transport | None, service: str, op: str, tenant_id: str, **args: Any):
    """One internal call; 503 when the service cannot be reached. A refusal is raised as
    `InternalRefusal` for the caller to act on its code."""
    if transport is None:
        raise ApiError(503, f"{service}_unavailable", f"The {service} service cannot be reached")
    try:
        return await transport.call(op, tenant_id, **args)
    except InternalCallError as exc:
        raise ApiError(
            503, f"{service}_unavailable", f"The {service} service cannot be reached"
        ) from exc


__all__ = ["InternalRefusal", "Transport", "call", "transport_for"]
