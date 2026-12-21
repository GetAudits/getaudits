"""Short links to files kept by audits and actions (009 T8; FR-009-11; plan A7).

The files stay in the bucket of the service that owns them; the media service asks that
service's internal function for a 5 minute link (`media_link`) and never reads the bucket or
tables itself (ADR-002). The owner checks again that the file is still stored and its record is
in the gallery, so a stale index row never hands out a link. A missing transport or a failed call
is a 503.
"""

from __future__ import annotations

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


def _unavailable(owner: str, exc: Exception | None = None) -> ApiError:
    error = ApiError(503, "files_unavailable", f"The {owner} service cannot be reached")
    if exc is not None:
        error.__cause__ = exc
    return error


class Owners:
    """The file owners by name: `audits` and `actions`."""

    def __init__(self, transports: dict[str, Transport | None]) -> None:
        self.transports = transports

    async def link(self, owner: str, tenant_id: str, file_id: str) -> str | None:
        """A 5 minute link to the file; None when the owner no longer shows it."""
        transport = self.transports.get(owner)
        if transport is None:
            raise _unavailable(owner)
        try:
            result = await transport.call("media_link", tenant_id, file_id=file_id)
        except InternalRefusal as refusal:
            if refusal.code == "not_found":
                return None
            raise _unavailable(owner, refusal) from refusal
        except InternalCallError as exc:
            raise _unavailable(owner, exc) from exc
        url = result.get("url") if isinstance(result, dict) else None
        if not isinstance(url, str) or not url:
            raise _unavailable(owner)
        return url
