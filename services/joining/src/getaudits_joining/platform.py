"""What the joining service asks the platform's internal function (feature 033; ADR-007).

A refusal is passed on with its code and words, so the page can say why. A platform that does not
answer is a 503 and nothing is saved.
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

STATUS = {
    "forbidden": 403,
    "second_step_needed": 403,
    "not_found": 404,
    "invalid_email": 422,
    "invalid_role": 422,
    "invalid_location": 422,
    "invalid_request": 422,
    "trial_length": 422,
    "weak_password": 422,
    "identity_unavailable": 503,
    "busy": 503,
}


class Transport(Protocol):
    async def call(self, op: str, tenant_id: str, **args: Any) -> Any: ...


def transport_for(function_name: str | None, invoke_url: str | None) -> Transport | None:
    """The Lambda function in AWS, the local internal app on this machine, or none."""
    if function_name:
        return InvokeTransport(function_name)
    if invoke_url:
        return HttpInvokeTransport(invoke_url)
    return None


class Platform:
    def __init__(self, transport: Transport | None) -> None:
        self.transport = transport

    async def call(self, op: str, tenant_id: str, **args: Any) -> Any:
        unavailable = ApiError(
            503, "platform_unavailable", "This cannot be done right now. Try again shortly."
        )
        if self.transport is None:
            raise unavailable
        try:
            return await self.transport.call(op, tenant_id, **args)
        except InternalRefusal as no:
            # From None: the arguments may hold a password, and a chained error can print them.
            raise ApiError(STATUS.get(no.code, 409), no.code, no.message) from None
        except InternalCallError:
            raise unavailable from None
