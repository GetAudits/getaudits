"""The local stack's fake Razorpay answers the platform's client as Razorpay does (009 T19).

The client and the fake are driven together, so the end to end billing spec exercises the same
calls and signatures as production: create, pay on the checkout page, signed webhooks, update,
invoices and cancel.
"""

import asyncio
import json
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from getaudits_platform.razorpay import ProviderError, Razorpay, _allowed, signature_ok
from getaudits_shared.testing.fake_razorpay import FakeRazorpay, make_handler

SECRET = "whsec-local"


@pytest.fixture
def stack():
    received: list[tuple[dict, str]] = []

    class Hook(BaseHTTPRequestHandler):
        def log_message(self, *args):
            return

        def do_POST(self):
            body = self.rfile.read(int(self.headers["Content-Length"]))
            ok = signature_ok(body, self.headers.get("X-Razorpay-Signature"), SECRET)
            received.append((json.loads(body), "signed" if ok else "bad"))
            self.send_response(200)
            self.end_headers()

    hook = ThreadingHTTPServer(("127.0.0.1", 0), Hook)
    servers = [hook]
    threading.Thread(target=hook.serve_forever, daemon=True).start()
    fake = FakeRazorpay(
        "rzp_test_local",
        "key-secret",
        f"http://127.0.0.1:{hook.server_port}/hook",
        SECRET,
        origin="http://127.0.0.1:0",
        prices={"plan_std_m": 49900},
    )
    api = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(fake))
    fake.origin = f"http://127.0.0.1:{api.server_port}"
    servers.append(api)
    threading.Thread(target=api.serve_forever, daemon=True).start()
    client = Razorpay("rzp_test_local", "key-secret", f"{fake.origin}/v1")
    yield fake, client, received
    for server in servers:
        server.shutdown()


def test_checkout_pay_update_invoices_and_cancel(stack):
    fake, client, received = stack
    sub = asyncio.run(
        client.create_subscription(
            plan_id="plan_std_m", quantity=5, total_count=120, notes={"tenant_id": "a" * 32}
        )
    )
    assert sub["status"] == "created" and sub["short_url"].endswith(f"/checkout/{sub['id']}")

    page = urllib.request.urlopen(sub["short_url"]).read().decode()  # noqa: S310
    assert "Fake Razorpay checkout" in page and "5 Full licences" in page
    paid = urllib.request.Request(f"{sub['short_url']}/pay", data=b"", method="POST")  # noqa: S310
    assert "Payment received" in urllib.request.urlopen(paid).read().decode()  # noqa: S310
    events = [(body["event"], how) for body, how in received]
    assert events == [("subscription.activated", "signed"), ("subscription.charged", "signed")]
    entity = received[-1][0]["payload"]["subscription"]["entity"]
    assert entity["status"] == "active" and entity["quantity"] == 5
    assert entity["notes"] == {"tenant_id": "a" * 32} and entity["current_end"] > 0

    updated = asyncio.run(client.update_subscription(sub["id"], plan_id="plan_pro_m", quantity=7))
    assert updated["quantity"] == 7 and received[-1][0]["event"] == "subscription.updated"
    invoices = asyncio.run(client.invoices(sub["id"]))
    assert len(invoices) == 1 and invoices[0]["status"] == "paid"
    assert invoices[0]["amount"] == 5 * 49900
    asyncio.run(client.cancel_subscription(sub["id"]))
    assert received[-1][0]["event"] == "subscription.cancelled"
    assert fake.subscriptions[sub["id"]]["status"] == "cancelled"


def test_refusals_come_back_as_provider_errors(stack):
    _, client, _ = stack
    created = asyncio.run(
        client.create_subscription(plan_id="plan_std_m", quantity=1, total_count=120, notes={})
    )
    with pytest.raises(ProviderError) as refused:
        asyncio.run(client.update_subscription(created["id"], plan_id="plan_std_m", quantity=2))
    assert refused.value.refused and refused.value.status == 400
    wrong = Razorpay("rzp_test_local", "wrong", client.base_url)
    with pytest.raises(ProviderError) as unauthorised:
        asyncio.run(wrong.create_subscription(plan_id="p", quantity=1, total_count=1, notes={}))
    assert unauthorised.value.status == 401


def test_only_https_or_this_machine_is_called():
    assert _allowed("https://api.razorpay.com/v1/subscriptions")
    assert _allowed("http://127.0.0.1:8741/v1/subscriptions")
    assert _allowed("http://localhost:8741/v1")
    assert not _allowed("http://127.0.0.1.example.com/v1")
    assert not _allowed("http://api.razorpay.com/v1")
    assert not _allowed("ftp://127.0.0.1/v1")
