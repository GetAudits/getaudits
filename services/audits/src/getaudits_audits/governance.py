"""Location capture rules from the platform's governance settings (009 T15; FR-009-19;
AC-009-06; plan A10).

The platform owns the settings (ADR-002); audits asks its internal `governance` operation at
start and at submit. Capture at a point is off (no position kept), optional (kept when given)
or required (the audit cannot start or submit without a position within the tenant's accuracy,
and the refusal says why). A platform that cannot be reached refuses the start or submit with a
503: a required rule is never skipped on a guess.
"""

import math
import os
from typing import Any, Literal, Protocol

from fastapi import Request
from getaudits_shared.errors import ApiError
from getaudits_shared.internal import (
    HttpInvokeTransport,
    InternalCallError,
    InternalRefusal,
    InvokeTransport,
)

from getaudits_audits.schemas import Position

Point = Literal["start", "completion"]
RULE_KEY = {"start": "captureAtStart", "completion": "captureAtCompletion"}
WORDS = {"start": "start", "completion": "submit"}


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


async def rules(request: Request, tenant_id: str) -> dict[str, Any]:
    transport: Transport | None = getattr(request.app.state, "platform", None)
    if transport is None:
        raise ApiError(
            503, "governance_unavailable", "Location rules cannot be checked. Try again."
        )
    try:
        return await transport.call("governance", tenant_id)
    except (InternalCallError, InternalRefusal) as exc:
        raise ApiError(
            503, "governance_unavailable", "Location rules cannot be checked. Try again."
        ) from exc


def checked(rule_set: dict[str, Any], point: Point, position: Position | None) -> dict | None:
    """The position to store for the point, or None; raises 422 with the reason when a
    required position is missing or not accurate enough."""
    rule = rule_set.get(RULE_KEY[point], "off")
    if rule == "off":
        return None
    meters = int(rule_set.get("accuracyMeters", 100))
    if position is None:
        if rule == "required":
            raise ApiError(
                422,
                "location_required",
                f"Your location is needed to {WORDS[point]} this audit. Allow location access"
                " and try again.",
                {"field": "position", "accuracyMeters": meters},
            )
        return None
    if rule == "required" and position.accuracy_meters > meters:
        raise ApiError(
            422,
            "location_not_accurate",
            f"Your location is accurate to {math.ceil(position.accuracy_meters)} m; this audit"
            f" needs {meters} m or better to {WORDS[point]}. Move to open sky and try again.",
            {"field": "position", "accuracyMeters": meters},
        )
    return position.model_dump(by_alias=True, mode="json")
