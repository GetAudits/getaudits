"""A fake Razorpay for the local stack and the end to end suite (009 T19). Never used in AWS.

As a server:
    python -m getaudits_shared.testing.fake_razorpay --port 8741 --key-id rzp_test_local \
        --key-secret ... --webhook-url http://127.0.0.1:8702/api/platform/billing/webhook \
        --webhook-secret ...

It answers the calls the platform makes (research R13): create, update and cancel a subscription,
list its invoices, and make and list plans (022), with HTTP basic auth. A created subscription's
`short_url` is this server's own checkout page; pressing Pay there activates the subscription and
sends `subscription.activated` and `subscription.charged`, signed like Razorpay signs them (hex
HMAC SHA-256 of the raw body). An update sends `subscription.updated`; a cancel sends
`subscription.cancelled`. Binds to 127.0.0.1 only; state lives in memory.
"""

from __future__ import annotations

import argparse
import base64
import contextlib
import hashlib
import hmac
import html
import json
import secrets
import sys
import threading
import time
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

MONTH_SECONDS = 30 * 24 * 3600
YEAR_SECONDS = 365 * 24 * 3600


class FakeRazorpay:
    """The state and behaviour, apart from HTTP, so tests can drive it directly."""

    def __init__(
        self,
        key_id: str,
        key_secret: str,
        webhook_url: str,
        webhook_secret: str,
        origin: str,
        yearly_plans: frozenset[str] = frozenset(),
        prices: dict[str, int] | None = None,
    ) -> None:
        self.key_id = key_id
        self.key_secret = key_secret
        self.webhook_url = webhook_url
        self.webhook_secret = webhook_secret
        self.origin = origin.rstrip("/")
        self.yearly_plans = yearly_plans
        # Paise per unit for each plan id, so invoices carry an amount.
        self.prices = dict(prices or {})
        self.subscriptions: dict[str, dict[str, Any]] = {}
        self.invoices: list[dict[str, Any]] = []
        self.plans: list[dict[str, Any]] = []
        self.sent: list[dict[str, Any]] = []
        self._lock = threading.Lock()

    def authorised(self, header: str | None) -> bool:
        expected = base64.b64encode(f"{self.key_id}:{self.key_secret}".encode()).decode()
        return bool(header) and hmac.compare_digest(header or "", f"Basic {expected}")

    def create(self, body: dict[str, Any]) -> dict[str, Any]:
        plan_id = str(body.get("plan_id") or "")
        quantity = body.get("quantity")
        if not plan_id or not isinstance(quantity, int) or quantity < 1:
            raise ValueError("plan_id and a quantity of at least 1 are required")
        sub_id = f"sub_{secrets.token_hex(7)}"
        sub = {
            "id": sub_id,
            "entity": "subscription",
            "plan_id": plan_id,
            "status": "created",
            "quantity": quantity,
            "total_count": body.get("total_count"),
            "notes": dict(body.get("notes") or {}),
            "current_end": None,
            "short_url": f"{self.origin}/checkout/{sub_id}",
        }
        with self._lock:
            self.subscriptions[sub_id] = sub
        return dict(sub)

    def create_plan(self, body: dict[str, Any]) -> dict[str, Any]:
        item = body.get("item") or {}
        if body.get("period") not in ("monthly", "yearly") or not item.get("name"):
            raise ValueError("period and item.name are required")
        plan = {
            "id": f"plan_{secrets.token_hex(7)}",
            "entity": "plan",
            "period": body["period"],
            "interval": int(body.get("interval") or 1),
            "item": dict(item),
            "notes": dict(body.get("notes") or {}),
        }
        with self._lock:
            self.plans.append(plan)
        return dict(plan)

    def list_plans(self, count: int, skip: int) -> dict[str, Any]:
        with self._lock:
            items = [dict(p) for p in self.plans[::-1][skip : skip + count]]
        return {"entity": "collection", "count": len(items), "items": items}

    def update(self, sub_id: str, body: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            sub = self.subscriptions.get(sub_id)
            if sub is None:
                raise LookupError(sub_id)
            if sub["status"] not in ("authenticated", "active"):
                raise ValueError("Only an authenticated or active subscription can be updated")
            sub["plan_id"] = str(body.get("plan_id") or sub["plan_id"])
            sub["quantity"] = int(body.get("quantity") or sub["quantity"])
            snapshot = dict(sub)
        self._send("subscription.updated", snapshot)
        return snapshot

    def cancel(self, sub_id: str) -> dict[str, Any]:
        with self._lock:
            sub = self.subscriptions.get(sub_id)
            if sub is None:
                raise LookupError(sub_id)
            sub["status"] = "cancelled"
            snapshot = dict(sub)
        self._send("subscription.cancelled", snapshot)
        return snapshot

    def pay(self, sub_id: str) -> dict[str, Any]:
        now = int(time.time())
        with self._lock:
            sub = self.subscriptions.get(sub_id)
            if sub is None:
                raise LookupError(sub_id)
            if sub["status"] != "created":
                raise ValueError("This checkout is already paid or ended")
            period = YEAR_SECONDS if sub["plan_id"] in self.yearly_plans else MONTH_SECONDS
            sub["status"] = "active"
            sub["current_end"] = now + period
            snapshot = dict(sub)
            invoice = {
                "id": f"inv_{secrets.token_hex(7)}",
                "entity": "invoice",
                "subscription_id": sub_id,
                "status": "paid",
                "amount": self.prices.get(sub["plan_id"], 0) * int(sub["quantity"]),
                "currency": "INR",
                "date": now,
                "paid_at": now,
                "description": f"{sub['plan_id']} x {sub['quantity']}",
                "short_url": f"{self.origin}/invoices/{sub_id}",
            }
            self.invoices.append(invoice)
        self._send("subscription.activated", snapshot)
        self._send("subscription.charged", snapshot)
        return snapshot

    def list_invoices(self, sub_id: str) -> dict[str, Any]:
        with self._lock:
            items = [dict(i) for i in self.invoices if i["subscription_id"] == sub_id]
        return {"entity": "collection", "count": len(items), "items": items[::-1]}

    def _send(self, event: str, subscription: dict[str, Any]) -> None:
        """Posts a signed webhook, as Razorpay does; a failed delivery is only recorded."""
        payload = {"subscription": {"entity": subscription}}
        body = json.dumps(
            {
                "entity": "event",
                "account_id": "acc_fake",
                "event": event,
                "contains": list(payload),
                "payload": payload,
                "created_at": int(time.time()),
            }
        ).encode()
        signature = hmac.new(self.webhook_secret.encode(), body, hashlib.sha256).hexdigest()
        request = urllib.request.Request(  # noqa: S310  (local stack only, set at start-up)
            self.webhook_url,
            data=body,
            method="POST",
            headers={
                "Content-Type": "application/json",
                "X-Razorpay-Signature": signature,
                "x-razorpay-event-id": f"evt_{secrets.token_hex(7)}",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=10) as answer:  # noqa: S310
                status = answer.status
        except Exception as exc:  # recorded for the log; Razorpay would retry
            status = getattr(exc, "code", 0)
        self.sent.append({"event": event, "subscription": subscription["id"], "status": status})
        print(f"fake razorpay: {event} {subscription['id']} -> {status}", flush=True)


def _checkout_page(sub: dict[str, Any]) -> str:
    sub_id = html.escape(sub["id"])
    if sub["status"] != "created":
        body = "<p role='status'>Payment received. You can close this tab.</p>"
    else:
        body = (
            f"<p>Plan {html.escape(sub['plan_id'])}, {int(sub['quantity'])} Full licences.</p>"
            f"<form method='post' action='/checkout/{sub_id}/pay'>"
            "<button type='submit'>Pay</button></form>"
        )
    return (
        "<!doctype html><html lang='en'><head><meta charset='utf-8'>"
        "<title>Fake Razorpay checkout</title></head><body><main>"
        f"<h1>Fake Razorpay checkout</h1>{body}</main></body></html>"
    )


def make_handler(fake: FakeRazorpay) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # quiet by default
            return

        def _json(self, status: int, body: Any) -> None:
            data = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _html(self, status: int, page: str) -> None:
            data = page.encode()
            self.send_response(status)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _error(self, status: int, description: str) -> None:
            self._json(status, {"error": {"code": "BAD_REQUEST_ERROR", "description": description}})

        def _body(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length) if length else b""
            try:
                parsed = json.loads(raw or b"{}")
            except ValueError:
                return {}
            return parsed if isinstance(parsed, dict) else {}

        def _api(self, method: str) -> None:
            if not fake.authorised(self.headers.get("Authorization")):
                self._json(401, {"error": {"code": "BAD_REQUEST_ERROR", "description": "Bad key"}})
                return
            url = urllib.parse.urlsplit(self.path)
            parts = [p for p in url.path.split("/") if p][1:]  # after "v1"
            try:
                if method == "POST" and parts == ["subscriptions"]:
                    self._json(200, fake.create(self._body()))
                elif method == "PATCH" and len(parts) == 2 and parts[0] == "subscriptions":
                    self._json(200, fake.update(parts[1], self._body()))
                elif method == "POST" and len(parts) == 3 and parts[2] == "cancel":
                    self._json(200, fake.cancel(parts[1]))
                elif method == "POST" and parts == ["plans"]:
                    self._json(200, fake.create_plan(self._body()))
                elif method == "GET" and parts == ["plans"]:
                    query = urllib.parse.parse_qs(url.query)
                    count = int((query.get("count") or ["10"])[0])
                    self._json(200, fake.list_plans(count, int((query.get("skip") or ["0"])[0])))
                elif method == "GET" and parts == ["invoices"]:
                    query = urllib.parse.parse_qs(url.query)
                    self._json(200, fake.list_invoices((query.get("subscription_id") or [""])[0]))
                else:
                    self._error(404, "The requested URL was not found on the server")
            except LookupError:
                self._error(400, "The id provided does not exist")
            except ValueError as exc:
                self._error(400, str(exc))

        def do_GET(self) -> None:
            if self.path.startswith("/v1/"):
                self._api("GET")
                return
            parts = [p for p in self.path.split("?")[0].split("/") if p]
            sub = fake.subscriptions.get(parts[1]) if len(parts) == 2 else None
            if parts[:1] == ["checkout"] and sub is not None:
                self._html(200, _checkout_page(sub))
            elif parts == ["health"]:
                self._json(200, {"status": "ok"})
            else:
                self._html(404, "<!doctype html><title>Not found</title><p>Not found</p>")

        def do_POST(self) -> None:
            if self.path.startswith("/v1/"):
                self._api("POST")
                return
            parts = [p for p in self.path.split("?")[0].split("/") if p]
            if len(parts) == 3 and parts[0] == "checkout" and parts[2] == "pay":
                try:
                    sub = fake.pay(parts[1])
                except (LookupError, ValueError):
                    self._html(409, "<!doctype html><title>Checkout</title><p>Not payable</p>")
                    return
                self._html(200, _checkout_page(sub))
            else:
                self._html(404, "<!doctype html><title>Not found</title><p>Not found</p>")

        def do_PATCH(self) -> None:
            self._api("PATCH")

    return Handler


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Fake Razorpay (local and tests only)")
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--key-id", required=True)
    parser.add_argument("--key-secret", required=True)
    parser.add_argument("--webhook-url", required=True)
    parser.add_argument("--webhook-secret", required=True)
    parser.add_argument("--yearly-plans", default="", help="Comma separated yearly plan ids")
    parser.add_argument("--prices", default="", help="Comma separated plan_id=paise pairs")
    args = parser.parse_args(argv)
    fake = FakeRazorpay(
        args.key_id,
        args.key_secret,
        args.webhook_url,
        args.webhook_secret,
        origin=f"http://127.0.0.1:{args.port}",
        yearly_plans=frozenset(p for p in args.yearly_plans.split(",") if p),
        prices={
            plan: int(paise)
            for plan, _, paise in (pair.partition("=") for pair in args.prices.split(",") if pair)
        },
    )
    server = ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(fake))
    print(f"fake razorpay on http://127.0.0.1:{args.port}", flush=True)
    with contextlib.suppress(KeyboardInterrupt):
        server.serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
