"""What forms tells the platform's internal function (feature 008 T4; plan A7).

The tenant's get started state belongs to the platform (ADR-002). Forms marks it done after the
tenant's first checklist is published, or a library template is used. The call runs after the
change is saved and never fails it: a platform that cannot be reached is logged, and the person
can still finish or skip the get started page.
"""

import logging
import os
from typing import Any, Protocol

from fastapi import Request
from getaudits_shared.internal import HttpInvokeTransport, InvokeTransport

log = logging.getLogger("getaudits_forms.platform")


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


async def mark_get_started_done(request: Request, tenant_id: str, user_id: str) -> None:
    transport: Transport | None = getattr(request.app.state, "platform", None)
    if transport is None:
        return
    try:
        await transport.call("get_started_done", tenant_id, user_id=user_id)
    except Exception:
        log.exception("could not mark get started done for tenant %s", tenant_id)
