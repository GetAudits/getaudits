"""Public API authorizer (feature 011 T2; FR-011-03, 04; AC-011-05; plan A3, A5, A6).

API Gateway (a REST API with a TOKEN authorizer and no result cache) passes each `/v1` request
here. A TOKEN event carries only the Authorization header's value and the `methodArn`, whose
tail is the request path; the Lambda Web Adapter passes that shape to `/events` as it is (013
T6: it handles a REQUEST event, which looks like an HTTP request, as one). A REQUEST event's
headers and path are read too.

A bearer key is found by its prefix through `platform.api_key_lookup` (the tenant is not known
yet), checked against its hash (or the previous hash during the 24 hours after a rotation),
its revocation and expiry, and its tenant's status. A good key gets an Allow policy, a 5 minute
access grant for the service that owns the path (the key's permissions as actions, its companies
and locations as scope, the key as actor) and the usage plan key that counts its requests. Every
refusal is a Deny with a reason; the gateway answers it as 401 (T10). Whether the key may do what
the request asks is checked by the service from the grant, which answers 403.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any

from getaudits_shared.access_grant import GrantCapsule, GrantClaims, Signer, issue_grant
from getaudits_shared.db import tenant_transaction
from psycopg_pool import AsyncConnectionPool

from getaudits_platform.api_keys import (
    PERMISSION_ACTIONS,
    gateway_key_value,
    matches,
    parse_prefix,
)
from getaudits_platform.billing import read_grants, tenant_read_only

log = logging.getLogger(__name__)

# Which service owns a public path (plan A4). Longest prefixes first.
SERVICE_PATHS: tuple[tuple[str, str], ...] = (
    ("/v1/reporting/", "analytics"),
    ("/v1/audits", "audits"),
    ("/v1/actions", "actions"),
    ("/v1/schedules", "schedules"),
    ("/v1/occurrences", "schedules"),
    ("/v1/locations", "platform"),
    ("/v1/users", "platform"),
    ("/v1/departments", "platform"),
)

# The feature row each grant action belongs to, as services look it up.
ENTITY_FEATURES: dict[str, str] = {
    "audit": "feat:audits",
    "action": "feat:actions",
    "analytics": "feat:analytics",
    "location": "feat:locations",
    "user": "feat:users",
    "department": "feat:departments",
    "schedule": "feat:schedules",
}

ACTIVE = 1


def service_for(path: str) -> str | None:
    for prefix, service in SERVICE_PATHS:
        if path == prefix.rstrip("/") or path.startswith(prefix.rstrip("/") + "/"):
            return service
    return None


def grants_for(permissions: list[str]) -> dict[str, list[str]]:
    """Feature row to actions, for every permission the key holds."""
    out: dict[str, set[str]] = {}
    for permission in permissions:
        for action in PERMISSION_ACTIONS.get(permission, ()):
            out.setdefault(ENTITY_FEATURES[action.split(":", 1)[0]], set()).add(action)
    return {feature: sorted(actions) for feature, actions in sorted(out.items())}


def _grants(permissions: list[str], locked: bool) -> dict[str, list[str]]:
    grants = grants_for(permissions)
    if not locked:
        return grants
    return {feature: sorted(actions) for feature, actions in read_grants(grants).items()}


def _bearer(event: dict[str, Any]) -> str:
    headers = event.get("headers") or {}
    value = next((v for k, v in headers.items() if k.lower() == "authorization"), "") or ""
    value = value or str(event.get("authorizationToken") or "")
    scheme, _, token = value.strip().partition(" ")
    return token.strip() if scheme.lower() == "bearer" else ""


def _path(event: dict[str, Any]) -> str:
    """The request path: a REQUEST event's `path`, or the tail of a TOKEN event's `methodArn`
    (`arn:aws:execute-api:<region>:<account>:<api id>/<stage>/<METHOD>/<path>`)."""
    if event.get("path"):
        return str(event["path"])
    resource = str(event.get("methodArn", "")).split(":", 5)[-1]
    parts = resource.split("/", 3)
    return "/" + parts[3] if len(parts) == 4 and parts[3] else ""


def _policy(effect: str, method_arn: str) -> dict[str, Any]:
    return {
        "Version": "2012-10-17",
        "Statement": [{"Action": "execute-api:Invoke", "Effect": effect, "Resource": method_arn}],
    }


def deny(method_arn: str, reason: str) -> dict[str, Any]:
    return {
        "principalId": "anonymous",
        "policyDocument": _policy("Deny", method_arn),
        "context": {"reason": reason},
    }


def _secret_ok(key: str, row: dict[str, Any], now: datetime) -> bool:
    if matches(key, row["secret_hash"]):
        return True
    grace = row["previous_until"]
    return grace is not None and grace > now and matches(key, row["previous_hash"])


async def _lookup(pool: AsyncConnectionPool, prefix: str) -> dict[str, Any] | None:
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute("SELECT * FROM platform.api_key_lookup(%s)", (prefix,))
        return await cur.fetchone()


async def authorize(
    event: dict[str, Any],
    *,
    pool: AsyncConnectionPool,
    signer: Signer,
    now: datetime | None = None,
) -> dict[str, Any]:
    """The authorizer's answer for one gateway event."""
    now = now or datetime.now(UTC)
    method_arn = str(event.get("methodArn", ""))
    key = _bearer(event)
    prefix = parse_prefix(key)
    if prefix is None:
        return deny(method_arn, "missing_key" if not key else "invalid_key")
    service = service_for(_path(event))
    if service is None:
        return deny(method_arn, "unknown_path")
    row = await _lookup(pool, prefix)
    if row is None or not _secret_ok(key, row, now):
        return deny(method_arn, "invalid_key")
    if row["revoked_at"] is not None:
        return deny(method_arn, "key_revoked")
    if row["expires_at"] is not None and row["expires_at"] <= now:
        return deny(method_arn, "key_expired")
    async with tenant_transaction(pool, row["tenant_id"]) as cur:
        await cur.execute(
            "SELECT status, deleted_at FROM platform.tenants WHERE id = %s", (row["tenant_id"],)
        )
        tenant = await cur.fetchone()
        if tenant is None or tenant["status"] != ACTIVE or tenant["deleted_at"] is not None:
            return deny(method_arn, "tenant_inactive")
        # 009 T18 (plan A20): a read only tenant's keys read and export only.
        locked = await tenant_read_only(cur, now)
        # At most one write a minute per key (plan A5).
        await cur.execute(
            "UPDATE platform.api_keys SET last_used_at = %s WHERE id = %s"
            " AND (last_used_at IS NULL OR last_used_at < %s - interval '1 minute')",
            (now, row["id"], now),
        )
    claims = GrantClaims(
        sub=row["id"],
        tenant_id=row["tenant_id"],
        user_id=row["id"],
        user_name=f"API key: {row['name']}",
        licence="API",
        owner=False,
        service=service,
        capsules=[
            GrantCapsule(
                policy_id=row["id"],
                grants=_grants(list(row["permissions"]), locked),
                entity_ids=list(row["company_ids"]),
                location_ids=list(row["location_ids"]),
            )
        ],
        actor_kind="api_key",
    )
    grant = issue_grant(signer, claims, now=int(now.timestamp()))
    return {
        "principalId": row["id"],
        "policyDocument": _policy("Allow", method_arn),
        "context": {"grant": grant, "tenantId": row["tenant_id"], "keyId": row["id"]},
        "usageIdentifierKey": gateway_key_value(row["id"]),
    }
