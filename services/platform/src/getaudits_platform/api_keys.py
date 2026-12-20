"""Public API keys (feature 011 T1; FR-011-01, 02, 04, 05; plan A1, A2, A6).

A key is `ga_<prefix>_<secret>`: an 8 character hex prefix, kept in clear so a key can be found
and shown, and 32 random bytes as 43 URL-safe characters. Only the SHA-256 of the whole key is
stored; a fast hash is enough because the secret is random and long (research R5). The secret is
returned once, when the key is created or rotated.

Each permission becomes grant actions (`<entity>:api:<verb>`) when the authorizer (T2) turns a
key into an access grant. API Gateway usage plans count each key's requests (plan A6): the
platform registers a gateway API key whose value is a hash of the key id, never of the secret.
"""

import hashlib
import hmac
import re
import secrets
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any, Protocol

PERMISSIONS: tuple[str, ...] = (
    "reporting:read",
    "locations:write",
    "users:write",
    "departments:write",
    "actions:read",
    "actions:write",
    "schedules:read",
    "schedules:write",
)

PERMISSION_ACTIONS: dict[str, tuple[str, ...]] = {
    "reporting:read": ("audit:api:read", "action:api:read", "analytics:api:read"),
    "locations:write": ("location:api:write",),
    "users:write": ("user:api:write",),
    "departments:write": ("department:api:write",),
    "actions:read": ("action:api:read",),
    "actions:write": ("action:api:write",),
    "schedules:read": ("schedule:api:read",),
    "schedules:write": ("schedule:api:write",),
}

# FR-011-01, 05: shown on the keys page. AWS applies the rate limits on a best-effort basis.
MAX_ACTIVE_KEYS = 20
MAX_EXPIRY_DAYS = 730
ROTATION_GRACE_HOURS = 24
LIMITS = {"perSecond": 10, "burst": 20, "perDay": 100_000}

_KEY = re.compile(r"ga_([0-9a-f]{8})_[A-Za-z0-9_-]{43}")


@dataclass(frozen=True)
class NewKey:
    prefix: str
    secret: str  # the whole key, shown once
    secret_hash: str


def hash_key(key: str) -> str:
    return hashlib.sha256(key.encode("ascii")).hexdigest()


def new_key(prefix: str | None = None) -> NewKey:
    """A new key; rotation passes the key's prefix so the key keeps its identity."""
    prefix = prefix or secrets.token_hex(4)
    key = f"ga_{prefix}_{secrets.token_urlsafe(32)}"
    return NewKey(prefix=prefix, secret=key, secret_hash=hash_key(key))


def parse_prefix(key: str) -> str | None:
    """The prefix of a well formed key, or None."""
    found = _KEY.fullmatch(key)
    return found.group(1) if found else None


def matches(key: str, stored_hash: str | None) -> bool:
    """Constant-time check of a presented key against a stored hash."""
    if not stored_hash:
        return False
    return hmac.compare_digest(hash_key(key), stored_hash)


def actions_for_permissions(permissions: Iterable[str]) -> set[str]:
    return {action for p in permissions for action in PERMISSION_ACTIONS[p]}


def gateway_key_value(key_id: str) -> str:
    """The API Gateway key value for a key (plan A6): 64 hex characters, not the secret."""
    return hashlib.sha256(f"getaudits-usage:{key_id}".encode("ascii")).hexdigest()


class GatewayKeys(Protocol):
    def register(self, key_id: str, *, tenant_id: str) -> str | None: ...

    def disable(self, gateway_key_id: str | None) -> None: ...


class NoGatewayKeys:
    """No usage plan configured (local stack, tests): nothing to register."""

    def register(self, key_id: str, *, tenant_id: str) -> str | None:
        return None

    def disable(self, gateway_key_id: str | None) -> None:
        return None


class ApiGatewayKeys:
    """Registers keys in the public API's usage plan through an `apigateway` boto3 client.

    The plan is named, not given by id (011 T10): the `public-api` stack makes it with a fixed
    name, so the platform stack needs no reference to that stack. The id is looked up once.
    """

    def __init__(self, client: Any, usage_plan_name: str) -> None:
        self._client = client
        self._plan_name = usage_plan_name
        self._plan: str | None = None

    def _plan_id(self) -> str:
        if self._plan is None:
            position: str | None = None
            while True:
                page = self._client.get_usage_plans(
                    limit=500, **({"position": position} if position else {})
                )
                for plan in page.get("items", []):
                    if plan.get("name") == self._plan_name:
                        self._plan = plan["id"]
                        return self._plan
                position = page.get("position")
                if not position:
                    raise RuntimeError(f"usage plan {self._plan_name} not found")
        return self._plan

    def register(self, key_id: str, *, tenant_id: str) -> str | None:
        created = self._client.create_api_key(
            name=f"{tenant_id}-{key_id}", value=gateway_key_value(key_id), enabled=True
        )
        gateway_id = created["id"]
        try:
            self._client.create_usage_plan_key(
                usagePlanId=self._plan_id(), keyId=gateway_id, keyType="API_KEY"
            )
        except Exception:
            self._client.delete_api_key(apiKey=gateway_id)
            raise
        return gateway_id

    def disable(self, gateway_key_id: str | None) -> None:
        if gateway_key_id:
            self._client.update_api_key(
                apiKey=gateway_key_id,
                patchOperations=[{"op": "replace", "path": "/enabled", "value": "false"}],
            )
