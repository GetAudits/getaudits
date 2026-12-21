"""Webhooks: secrets, address checks, signed delivery and retries (009 T25; FR-009-31, FR-009-32;
BR-009-06; AC-009-09; plan A15, R2).

- A secret is 32 random bytes shown once as `whsec_<hex>`. It is stored encrypted with AES-GCM
  under a 32-byte key from Secrets Manager (`GETAUDITS_WEBHOOK_KEY`, 64 hex characters), with
  the tenant and webhook ids as associated data, so a stored secret cannot be moved to another
  webhook.
- An address must be https with a host name or a public IP address. At save every address the
  host resolves to must be public; at delivery the host is resolved again and the connection is
  made to the address that passed the check (with the host name for TLS), so a name that later
  points inside a private network is refused, not followed. Redirects are never followed, and a
  request gives up after 10 seconds.
- Each delivery is a POST of the event as JSON, signed with HMAC SHA-256 over
  `<timestamp>.<body>`; headers `X-GetAudits-Timestamp` and `X-GetAudits-Signature: v1=<hex>`.
  Keys that name tokens, codes for signing in, passwords or secrets are removed from the event's
  data first (BR-009-06).
- A failed delivery is tried again 1, 5, 15 and 60 minutes after the previous try, then hourly,
  until 24 hours after the event; 20 failed tries in a row pause the webhook and tell its owner.
"""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import http.client
import ipaddress
import json
import os
import secrets
import socket
import ssl
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Protocol
from urllib.parse import urlsplit

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from getaudits_shared.errors import ApiError
from getaudits_shared.ids import new_id
from psycopg import AsyncCursor
from psycopg.types.json import Jsonb

#: The events a webhook may take: those this service's consumer receives.
EVENTS: dict[str, str] = {
    "audit.submitted": "An audit is submitted",
    "action.changed": "An action is raised or changes",
    "occurrence.changed": "A scheduled audit is missed, skipped or done",
    "report.ready": "A report is ready",
    "approval.started": "An approval starts",
    "approval.decided": "An approval is decided",
}
TEST_EVENT = "webhook.test"
ACTIVE, PAUSED, ARCHIVED = 1, 2, 3
STATUS_NAMES = {ACTIVE: "active", PAUSED: "paused", ARCHIVED: "archived"}
TIMEOUT_SECONDS = 10
MAX_ANSWER_BYTES = 64 * 1024
RETRY_MINUTES = (1, 5, 15, 60)
GIVE_UP_AFTER = timedelta(hours=24)
PAUSE_AFTER_FAILURES = 20
PER_RUN = 25
SECRET_PREFIX = "whsec_"  # noqa: S105 the prefix of every secret, not a secret
SENSITIVE = ("token", "password", "passcode", "secret", "otp", "api_key", "apikey", "sign_in_code")
SENSITIVE_EXACT = {"code", "access_code", "verification_code"}


# Secrets.


class Vault:
    """Encrypts and decrypts webhook secrets with the service's key."""

    def __init__(self, key: bytes) -> None:
        if len(key) != 32:
            raise ValueError("The webhook key must be 32 bytes")
        self._aead = AESGCM(key)

    @classmethod
    def from_env(cls) -> Vault | None:
        """The key as 64 hex characters, which Secrets Manager generates directly (009 T27)."""
        raw = os.environ.get("GETAUDITS_WEBHOOK_KEY", "").strip()
        return cls(bytes.fromhex(raw)) if raw else None

    def seal(self, tenant_id: str, webhook_id: str, secret: str) -> bytes:
        nonce = os.urandom(12)
        return nonce + self._aead.encrypt(
            nonce, secret.encode(), f"{tenant_id}:{webhook_id}".encode()
        )

    def open(self, tenant_id: str, webhook_id: str, sealed: bytes) -> str:
        data = bytes(sealed)
        return self._aead.decrypt(
            data[:12], data[12:], f"{tenant_id}:{webhook_id}".encode()
        ).decode()


def new_secret() -> str:
    return SECRET_PREFIX + secrets.token_hex(32)


def hint_of(secret: str) -> str:
    return secret[-4:]


def sign(secret: str, timestamp: int, body: bytes) -> str:
    digest = hmac.new(secret.encode(), f"{timestamp}.".encode() + body, hashlib.sha256)
    return f"v1={digest.hexdigest()}"


# Addresses (FR-009-32).

Resolver = Callable[[str, int], Awaitable[list[str]]]


async def system_resolver(host: str, port: int) -> list[str]:
    infos = await asyncio.to_thread(socket.getaddrinfo, host, port, type=socket.SOCK_STREAM)
    return list(dict.fromkeys(str(info[4][0]) for info in infos))


def is_public(address: str) -> bool:
    try:
        ip = ipaddress.ip_address(address.split("%", 1)[0])
    except ValueError:
        return False
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return ip.is_global and not (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


@dataclass(frozen=True)
class Target:
    host: str
    port: int
    path: str


class AddressRefusedError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def parse(url: str) -> Target:
    """The https target of an address, or `AddressRefusedError`."""
    try:
        parts = urlsplit(url.strip())
        port = parts.port or 443
    except ValueError as exc:
        raise AddressRefusedError("invalid_url", "Enter a full https address") from exc
    if parts.scheme != "https" or not parts.hostname:
        raise AddressRefusedError("not_https", "Webhook addresses must start with https://")
    if parts.username or parts.password:
        raise AddressRefusedError(
            "invalid_url", "Remove the user name and password from the address"
        )
    host = parts.hostname.rstrip(".").lower()
    if host == "localhost" or host.endswith((".localhost", ".local", ".internal")):
        raise AddressRefusedError(
            "private_address", "Local and private network addresses are refused"
        )
    path = parts.path or "/"
    if parts.query:
        path = f"{path}?{parts.query}"
    return Target(host, port, path)


async def check_address(url: str, resolver: Resolver) -> tuple[Target, str]:
    """The target and the public address to connect to; refuses any private one (FR-009-32)."""
    target = parse(url)
    try:
        ipaddress.ip_address(target.host)
        addresses = [target.host]
    except ValueError:
        try:
            addresses = await resolver(target.host, target.port)
        except OSError as exc:
            raise AddressRefusedError("unresolvable", "This address could not be found") from exc
    if not addresses:
        raise AddressRefusedError("unresolvable", "This address could not be found")
    if not all(is_public(a) for a in addresses):
        raise AddressRefusedError(
            "private_address", "Local and private network addresses are refused"
        )
    return target, addresses[0]


async def refuse_private(url: str, resolver: Resolver) -> None:
    """At save: a 422 naming the url field when the address is refused."""
    try:
        await check_address(url, resolver)
    except AddressRefusedError as exc:
        raise ApiError(422, exc.code, exc.message, {"field": "url"}) from exc


# Sending.


@dataclass(frozen=True)
class Answer:
    status_code: int | None
    duration_ms: int
    error: str | None

    @property
    def ok(self) -> bool:
        return self.status_code is not None and 200 <= self.status_code < 300


class Transport(Protocol):
    async def post(self, url: str, body: bytes, headers: dict[str, str]) -> Answer: ...


class _PinnedHTTPS(http.client.HTTPSConnection):
    """An https connection to a checked address, with the host name for TLS and the Host header."""

    def __init__(self, host: str, port: int, address: str, context: ssl.SSLContext) -> None:
        super().__init__(host, port, timeout=TIMEOUT_SECONDS, context=context)
        self._address = address
        self._context = context

    def connect(self) -> None:
        sock = socket.create_connection((self._address, self.port), timeout=TIMEOUT_SECONDS)
        self.sock = self._context.wrap_socket(sock, server_hostname=self.host)


class HttpsTransport:
    """Posts over https after checking the address again (FR-009-32; plan R2)."""

    def __init__(self, resolver: Resolver = system_resolver) -> None:
        self.resolver = resolver
        self.context = ssl.create_default_context()

    async def post(self, url: str, body: bytes, headers: dict[str, str]) -> Answer:
        started = time.monotonic()
        try:
            target, address = await check_address(url, self.resolver)
        except AddressRefusedError as exc:
            return Answer(None, 0, exc.message)

        def send() -> int:
            conn = _PinnedHTTPS(target.host, target.port, address, self.context)
            try:
                conn.request("POST", target.path, body=body, headers=headers)
                answer = conn.getresponse()
                answer.read(MAX_ANSWER_BYTES)
                return answer.status
            finally:
                conn.close()

        try:
            status = await asyncio.to_thread(send)
            return Answer(status, _ms(started), None)
        except (OSError, http.client.HTTPException, ssl.SSLError) as exc:
            return Answer(None, _ms(started), _short(exc))


def _ms(started: float) -> int:
    return max(0, int((time.monotonic() - started) * 1000))


def _short(exc: Exception) -> str:
    if isinstance(exc, TimeoutError | socket.timeout):
        return "No answer within 10 seconds"
    if isinstance(exc, ssl.SSLError):
        return "The secure connection failed"
    return (type(exc).__name__ + (f": {exc}" if str(exc) else ""))[:300]


# Events and deliveries.


def clean(data: Any) -> Any:
    """The event's data without keys that name tokens, codes, passwords or secrets (BR-009-06)."""
    if isinstance(data, dict):
        out = {}
        for key, value in data.items():
            name = str(key).lower()
            if name in SENSITIVE_EXACT or any(word in name for word in SENSITIVE):
                continue
            out[key] = clean(value)
        return out
    if isinstance(data, list):
        return [clean(v) for v in data]
    return data


def body_of(delivery: dict[str, Any]) -> bytes:
    return json.dumps(delivery["payload"], separators=(",", ":"), sort_keys=True).encode()


async def queue(
    cur: AsyncCursor, tenant_id: str, event_id: str, kind: str, at: datetime, data: dict[str, Any]
) -> int:
    """One pending delivery per active webhook that takes this event; none twice per event."""
    if kind not in EVENTS:
        return 0
    payload = Jsonb(
        {"id": event_id, "type": kind, "createdAt": at.isoformat(), "data": clean(data)}
    )
    await cur.execute(
        "INSERT INTO notifications.webhook_deliveries"
        " (tenant_id, id, webhook_id, event_id, event_kind, payload, next_attempt_at, created_at)"
        " SELECT w.tenant_id, md5(w.id || %s), w.id, %s, %s, %s, %s, %s"
        " FROM notifications.webhooks w WHERE w.status = %s AND %s = ANY (w.events)"
        " ON CONFLICT (tenant_id, webhook_id, event_id) DO NOTHING",
        (event_id, event_id, kind, payload, at, at, ACTIVE, kind),
    )
    return cur.rowcount or 0


def next_try(created_at: datetime, attempts: int, now: datetime) -> datetime | None:
    """When to try after `attempts` failed tries; None once 24 hours have passed."""
    minutes = RETRY_MINUTES[attempts - 1] if attempts <= len(RETRY_MINUTES) else 60
    when = now + timedelta(minutes=minutes)
    return when if when <= created_at + GIVE_UP_AFTER else None


Notify = Callable[[AsyncCursor, dict[str, Any], datetime], Awaitable[None]]


class Deliverer:
    """Sends deliveries and records each try; pauses a webhook after 20 failures in a row."""

    def __init__(self, vault: Vault | None, transport: Transport, notify: Notify | None) -> None:
        self.vault = vault
        self.transport = transport
        self.notify = notify

    async def attempt(
        self, cur: AsyncCursor, webhook: dict[str, Any], delivery: dict[str, Any], now: datetime
    ) -> Answer:
        if self.vault is None:
            raise ApiError(503, "webhooks_unavailable", "Webhooks are not set up here")
        secret = self.vault.open(webhook["tenant_id"], webhook["id"], webhook["secret"])
        body = body_of(delivery)
        timestamp = int(now.timestamp())
        answer = await self.transport.post(
            webhook["url"],
            body,
            {
                "Content-Type": "application/json",
                "User-Agent": "GetAudits-Webhooks/1.0",
                "X-GetAudits-Event": delivery["event_kind"],
                "X-GetAudits-Delivery": delivery["id"],
                "X-GetAudits-Timestamp": str(timestamp),
                "X-GetAudits-Signature": sign(secret, timestamp, body),
            },
        )
        attempt = delivery["attempts"] + 1
        await cur.execute(
            "INSERT INTO notifications.webhook_attempts"
            " (tenant_id, id, delivery_id, webhook_id, attempt, at, status_code, duration_ms,"
            " error)"
            " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (
                webhook["tenant_id"],
                new_id(),
                delivery["id"],
                webhook["id"],
                attempt,
                now,
                answer.status_code,
                answer.duration_ms,
                answer.error,
            ),
        )
        if answer.ok:
            state, next_at = "delivered", None
        else:
            next_at = None if delivery["test"] else next_try(delivery["created_at"], attempt, now)
            state = "pending" if next_at else "given_up"
        await cur.execute(
            "UPDATE notifications.webhook_deliveries SET attempts = %s, state = %s,"
            " next_attempt_at = %s, last_status_code = %s, finished_at = %s WHERE id = %s",
            (
                attempt,
                state,
                next_at,
                answer.status_code,
                None if state == "pending" else now,
                delivery["id"],
            ),
        )
        if not delivery["test"]:
            await self._count(cur, webhook, answer.ok, now)
        return answer

    async def _count(self, cur: AsyncCursor, webhook: dict[str, Any], ok: bool, now: datetime):
        if ok:
            await cur.execute(
                "UPDATE notifications.webhooks SET consecutive_failures = 0 WHERE id = %s",
                (webhook["id"],),
            )
            return
        await cur.execute(
            "UPDATE notifications.webhooks SET consecutive_failures = consecutive_failures + 1"
            " WHERE id = %s RETURNING consecutive_failures, status",
            (webhook["id"],),
        )
        row = await cur.fetchone()
        if row["consecutive_failures"] >= PAUSE_AFTER_FAILURES and row["status"] == ACTIVE:
            await cur.execute(
                "UPDATE notifications.webhooks SET status = %s, paused_reason = 'failures',"
                " revision = revision + 1, updated_at = %s WHERE id = %s",
                (PAUSED, now, webhook["id"]),
            )
            if self.notify is not None:
                await self.notify(cur, webhook, now)

    async def sweep(self, cur: AsyncCursor, now: datetime) -> int:
        """Tries this tenant's due deliveries, oldest first, at most `PER_RUN` in one run."""
        await cur.execute(
            "SELECT d.* FROM notifications.webhook_deliveries d"
            " WHERE d.state = 'pending' AND d.next_attempt_at <= %s"
            " ORDER BY d.next_attempt_at, d.id LIMIT %s FOR UPDATE OF d SKIP LOCKED",
            (now, PER_RUN),
        )
        due = await cur.fetchall()
        sent = 0
        for delivery in due:
            # Read the webhook again for each delivery: a failure earlier in this run may have
            # paused it, and a paused webhook sends nothing more (CodeAnt on #421).
            await cur.execute(
                "SELECT * FROM notifications.webhooks WHERE id = %s", (delivery["webhook_id"],)
            )
            webhook = await cur.fetchone()
            if webhook["status"] != ACTIVE:
                await self._hold(cur, delivery, now)
                continue
            await self.attempt(cur, webhook, delivery, now)
            sent += 1
        return sent

    async def _hold(self, cur: AsyncCursor, delivery: dict[str, Any], now: datetime) -> None:
        """A paused or archived webhook's delivery waits until its 24 hours end, then gives up;
        resuming the webhook makes it due again."""
        end = delivery["created_at"] + GIVE_UP_AFTER
        if end <= now:
            await cur.execute(
                "UPDATE notifications.webhook_deliveries SET state = 'given_up',"
                " next_attempt_at = NULL, finished_at = %s WHERE id = %s",
                (now, delivery["id"]),
            )
        else:
            await cur.execute(
                "UPDATE notifications.webhook_deliveries SET next_attempt_at = %s WHERE id = %s",
                (end, delivery["id"]),
            )


async def tenants_with_webhook_work(cur: AsyncCursor, now: datetime) -> list[str]:
    await cur.execute("SELECT notifications.tenants_with_webhook_work(%s) AS tenant", (now,))
    return [row["tenant"] for row in await cur.fetchall()]
