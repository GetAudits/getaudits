"""What the reports service asks other services' internal functions (006 T19; plan A3, A4).

The audit's answers, its checklist version and its photos belong to the audits service, and the
location's address to the platform (ADR-002), so a report reads them when it is built rather
than keeping copies. A missing transport or a failed call is a 503, so a report is never built
on guessed data; a queued event is then retried.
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


async def _call(transport: Transport | None, service: str, op: str, tenant_id: str, **args: Any):
    if transport is None:
        raise ApiError(503, f"{service}_unavailable", f"The {service} service cannot be reached")
    try:
        return await transport.call(op, tenant_id, **args)
    except InternalCallError as exc:
        raise ApiError(
            503, f"{service}_unavailable", f"The {service} service cannot be reached"
        ) from exc


class Audits:
    def __init__(self, transport: Transport | None) -> None:
        self.transport = transport

    async def submitted_audit(self, tenant_id: str, audit_id: str) -> dict[str, Any] | None:
        """The audit, its checklist version content and its stored files with short links;
        None when the audit is gone, no longer submitted or archived."""
        try:
            return await _call(
                self.transport, "audits", "submitted_audit", tenant_id, audit_id=audit_id
            )
        except InternalRefusal as refusal:
            if refusal.code in ("not_found", "not_submitted", "archived"):
                return None
            raise


class Platform:
    def __init__(self, transport: Transport | None) -> None:
        self.transport = transport

    async def place(self, tenant_id: str, location_id: str) -> dict[str, Any] | None:
        """The location with its company, time zone and address, or None when not in the
        tenant."""
        try:
            return await _call(
                self.transport, "platform", "place", tenant_id, location_id=location_id
            )
        except InternalRefusal as refusal:
            if refusal.code == "not_found":
                return None
            raise
