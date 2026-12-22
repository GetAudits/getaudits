"""Cognito pre token generation trigger, event version 2 (plan A2).

Copies the user's `custom:tenant_id` attribute into the access and ID tokens as `tenant_id`,
the claim the services read to set the tenant. A missing or malformed value adds nothing, so the
services refuse the token instead of trusting a bad tenant id. Standard library only.
"""

from __future__ import annotations

import re
from typing import Any

# 32 lowercase hex characters, or a UUID: the shapes getaudits_shared accepts as a tenant id.
TENANT = re.compile(r"[0-9a-f]{32}|[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


def handler(event: dict[str, Any], _context: Any) -> dict[str, Any]:
    tenant = event.get("request", {}).get("userAttributes", {}).get("custom:tenant_id", "")
    if not TENANT.fullmatch(tenant):
        return event
    claims = {"claimsToAddOrOverride": {"tenant_id": tenant}}
    event["response"] = {
        "claimsAndScopeOverrideDetails": {
            "accessTokenGeneration": dict(claims),
            "idTokenGeneration": dict(claims),
        }
    }
    return event
