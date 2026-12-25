"""Razorpay, the payment provider (feature 009 T18; FR-009-23, 24, 33; plan A19; research R13).

Only what billing needs, from Razorpay's API reference (research R13 lists the pages):

- `POST /v1/subscriptions` creates a subscription for a plan and a quantity; its `short_url` is
  the hosted checkout where the customer pays. GetAudits never sees card, UPI or bank details.
- `PATCH /v1/subscriptions/{id}` changes the plan or quantity of an authenticated or active
  subscription now; Razorpay charges or refunds the prorated difference and sends
  `subscription.updated`. UPI and eMandate subscriptions cannot be updated (a 400).
- `POST /v1/subscriptions/{id}/cancel` ends one.
- `GET /v1/invoices/?subscription_id=...` lists a subscription's invoices.
- `POST /v1/plans` makes a plan and `GET /v1/plans` lists them, newest first, a page at a time;
  only `tools/razorpay_setup.py` uses these (022 FR-022-09).
- Webhooks carry `X-Razorpay-Signature`, the hex HMAC SHA-256 of the raw body with the webhook
  secret, and `x-razorpay-event-id`, unique per event.

Amounts are in paise and times in Unix seconds. Calls use HTTP basic auth with the key id and
secret, through the standard library (no new package).
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import json
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any, Protocol

API = "https://api.razorpay.com/v1"
TIMEOUT_SECONDS = 20
PAGE = 100


class ProviderError(Exception):
    """Razorpay refused a call (`status` 400 to 499) or could not be reached (`status` 0, 5xx)."""

    def __init__(self, status: int, code: str, description: str) -> None:
        super().__init__(f"{status} {code}: {description}")
        self.status = status
        self.code = code
        self.description = description

    @property
    def refused(self) -> bool:
        return 400 <= self.status < 500


def signature_ok(body: bytes, signature: str | None, secret: str) -> bool:
    """True when `signature` is the hex HMAC SHA-256 of the raw body with the webhook secret."""
    if not signature or not secret:
        return False
    expected = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature.strip().lower())


def _allowed(url: str) -> bool:
    """https anywhere; plain http only to this machine (the local stack's fake)."""
    parts = urllib.parse.urlsplit(url)
    if parts.scheme == "https":
        return bool(parts.hostname)
    return parts.scheme == "http" and parts.hostname in ("127.0.0.1", "localhost")


class Provider(Protocol):
    async def create_subscription(
        self, *, plan_id: str, quantity: int, total_count: int, notes: dict[str, str]
    ) -> dict[str, Any]: ...

    async def update_subscription(
        self, subscription_id: str, *, plan_id: str, quantity: int
    ) -> dict[str, Any]: ...

    async def cancel_subscription(self, subscription_id: str) -> dict[str, Any]: ...

    async def invoices(self, subscription_id: str) -> list[dict[str, Any]]: ...


@dataclass
class Razorpay:
    """The REST client; `base_url` points at a fake server on the local stack and in tests."""

    key_id: str
    key_secret: str
    base_url: str = API

    def _call(self, method: str, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
        url = f"{self.base_url.rstrip('/')}{path}"
        if not _allowed(url):
            raise ProviderError(0, "bad_url", "The provider URL must use https")
        data = json.dumps(body).encode() if body is not None else None
        auth = base64.b64encode(f"{self.key_id}:{self.key_secret}".encode()).decode()
        request = urllib.request.Request(  # noqa: S310  (scheme checked above)
            url,
            data=data,
            method=method,
            headers={"Authorization": f"Basic {auth}", "Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as answer:  # noqa: S310
                return json.loads(answer.read() or b"{}")
        except urllib.error.HTTPError as exc:
            try:
                error = json.loads(exc.read() or b"{}").get("error") or {}
            except ValueError:
                error = {}
            raise ProviderError(
                exc.code,
                str(error.get("code") or "provider_error"),
                str(error.get("description") or "The payment provider refused the request"),
            ) from exc
        except (urllib.error.URLError, TimeoutError, ValueError) as exc:
            raise ProviderError(
                0, "provider_unreachable", "The payment provider did not answer"
            ) from exc

    def list_plans(self) -> list[dict[str, Any]]:
        plans: list[dict[str, Any]] = []
        while True:
            query = urllib.parse.urlencode({"count": PAGE, "skip": len(plans)})
            items = self._call("GET", f"/plans?{query}").get("items") or []
            plans.extend(items)
            if len(items) < PAGE:
                return plans

    def create_plan(
        self, *, period: str, name: str, amount_paise: int, notes: dict[str, str]
    ) -> dict[str, Any]:
        item = {"name": name, "amount": amount_paise, "currency": "INR"}
        body = {"period": period, "interval": 1, "item": item, "notes": notes}
        return self._call("POST", "/plans", body)

    async def _run(
        self, method: str, path: str, body: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        return await asyncio.to_thread(self._call, method, path, body)

    async def create_subscription(
        self, *, plan_id: str, quantity: int, total_count: int, notes: dict[str, str]
    ) -> dict[str, Any]:
        return await self._run(
            "POST",
            "/subscriptions",
            {
                "plan_id": plan_id,
                "quantity": quantity,
                "total_count": total_count,
                "customer_notify": True,
                "notes": notes,
            },
        )

    async def update_subscription(
        self, subscription_id: str, *, plan_id: str, quantity: int
    ) -> dict[str, Any]:
        return await self._run(
            "PATCH",
            f"/subscriptions/{urllib.parse.quote(subscription_id, safe='')}",
            {"plan_id": plan_id, "quantity": quantity, "schedule_change_at": "now"},
        )

    async def cancel_subscription(self, subscription_id: str) -> dict[str, Any]:
        return await self._run(
            "POST",
            f"/subscriptions/{urllib.parse.quote(subscription_id, safe='')}/cancel",
            {"cancel_at_cycle_end": False},
        )

    async def invoices(self, subscription_id: str) -> list[dict[str, Any]]:
        query = urllib.parse.urlencode({"subscription_id": subscription_id})
        answer = await self._run("GET", f"/invoices/?{query}")
        return list(answer.get("items") or [])
