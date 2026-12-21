"""Billing (009 T18; FR-009-22 to 24, 33, 34; AC-009-12; BR-009-04; plan A12, A19, A20).

Razorpay is a fake here that records calls; webhooks are signed with a test secret the same way
Razorpay signs them (hex HMAC SHA-256 of the raw body).
"""

import hashlib
import hmac
import json
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from getaudits_platform.authorizer import _grants as authorizer_grants
from getaudits_platform.billing import parse_catalogue, read_actions, read_only
from getaudits_platform.razorpay import ProviderError, signature_ok
from getaudits_platform.settings import BillingSetup
from getaudits_platform.support import main as support_main

URL = "/api/platform/billing"
SECRET = "whsec-test-only"
PLANS = [
    {
        "code": "standard",
        "name": "Standard",
        "features": ["feat:audits", "feat:actions"],
        "liteSeats": 20,
        "guestSeats": None,
        "cycles": {
            "monthly": {"providerPlanId": "plan_std_m", "amountPaise": 49900},
            "yearly": {"providerPlanId": "plan_std_y", "amountPaise": 499000},
        },
    },
    {
        "code": "pro",
        "name": "Professional",
        "features": ["feat:audits", "feat:actions", "feat:analytics"],
        "liteSeats": None,
        "guestSeats": None,
        "cycles": {"monthly": {"providerPlanId": "plan_pro_m", "amountPaise": 79900}},
    },
]


class FakeRazorpay:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict]] = []
        self.update_error: ProviderError | None = None
        self.cancel_error: ProviderError | None = None
        self.invoice_items: dict[str, list[dict]] = {}

    async def create_subscription(self, *, plan_id, quantity, total_count, notes):
        sub = f"sub_{uuid.uuid4().hex[:14]}"
        self.calls.append(
            (
                "create",
                {
                    "plan_id": plan_id,
                    "quantity": quantity,
                    "total_count": total_count,
                    "notes": notes,
                    "id": sub,
                },
            )
        )
        return {"id": sub, "status": "created", "short_url": f"https://rzp.example/{sub}"}

    async def update_subscription(self, subscription_id, *, plan_id, quantity):
        self.calls.append(
            ("update", {"id": subscription_id, "plan_id": plan_id, "quantity": quantity})
        )
        if self.update_error:
            raise self.update_error
        return {"id": subscription_id, "status": "active"}

    async def cancel_subscription(self, subscription_id):
        self.calls.append(("cancel", {"id": subscription_id}))
        if self.cancel_error:
            raise self.cancel_error
        return {"id": subscription_id, "status": "cancelled"}

    async def invoices(self, subscription_id):
        return self.invoice_items.get(subscription_id, [])


class FakeMail:
    def __init__(self) -> None:
        self.sent = []

    def send(self, email):
        self.sent.append(email)
        return "m-1"


@pytest.fixture
def tenants(seed_factory):
    return seed_factory()


@pytest.fixture
def billing(api):
    state = api.client.app.state
    saved = (state.billing, state.mail, state.support_email)
    fake = FakeRazorpay()
    state.billing = BillingSetup(fake, SECRET, parse_catalogue(json.dumps(PLANS)))
    state.mail = FakeMail()
    state.support_email = "support@example.test"
    yield fake
    state.billing, state.mail, state.support_email = saved


def owner(api, tenant):
    return api.as_user(tenant, "owner")


def hook(
    api,
    event: str,
    entity: dict,
    *,
    event_id: str | None = None,
    secret: str = SECRET,
    payment: dict | None = None,
):
    payload = {"subscription": {"entity": entity}}
    if payment is not None:
        payload["payment"] = {"entity": payment}
    body = json.dumps(
        {
            "entity": "event",
            "account_id": "acc_test",
            "event": event,
            "contains": list(payload),
            "payload": payload,
            "created_at": 1_800_000_000,
        }
    ).encode()
    signature = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return api.client.post(
        f"{URL}/webhook",
        content=body,
        headers={
            "Content-Type": "application/json",
            "X-Razorpay-Signature": signature,
            "x-razorpay-event-id": event_id or f"evt_{uuid.uuid4().hex[:14]}",
        },
    )


def entity(
    sub_id: str,
    tenant: dict,
    *,
    status="active",
    quantity=5,
    plan_id="plan_std_m",
    current_end=1_900_000_000,
):
    return {
        "id": sub_id,
        "entity": "subscription",
        "plan_id": plan_id,
        "status": status,
        "quantity": quantity,
        "current_end": current_end,
        "notes": {"tenant_id": tenant["tenant_id"]},
    }


def seats(migrated_db, tenant_id):
    with migrated_db.admin() as conn:
        rows = conn.execute(
            "SELECT licence_type, seats FROM platform.licence_seats WHERE tenant_id = %s",
            (tenant_id,),
        ).fetchall()
    return dict(rows)


def checkout(api, tenant, licences, plan="standard", cycle="monthly"):
    return api.client.post(
        f"{URL}/checkout",
        json={"planCode": plan, "cycle": cycle, "fullLicences": licences},
        headers=owner(api, tenant),
    )


def test_adding_licences_applies_once_by_signed_webhook(api, tenants, billing, migrated_db):
    """AC-009-12: 5 more Full licences through checkout; the signed webhook raises the seat limit
    once, a repeat changes nothing, and a bad signature is refused."""
    t = tenants["a"]
    r = checkout(api, t, 5)
    assert r.status_code == 200, r.text
    assert r.json()["mode"] == "checkout"
    created = billing.calls[0][1]
    assert r.json()["checkoutUrl"] == f"https://rzp.example/{created['id']}"
    assert created["quantity"] == 5 and created["plan_id"] == "plan_std_m"
    assert created["total_count"] == 120
    assert created["notes"]["tenant_id"] == t["tenant_id"]
    # Nothing changes before Razorpay confirms.
    assert seats(migrated_db, t["tenant_id"]).get("FULL") is None
    page = api.client.get(URL, headers=owner(api, t)).json()
    assert page["pendingCheckoutUrl"] == r.json()["checkoutUrl"]

    bad = hook(api, "subscription.activated", entity(created["id"], t), secret="wrong")
    assert (bad.status_code, bad.json()["error"]["code"]) == (400, "bad_signature")
    assert seats(migrated_db, t["tenant_id"]).get("FULL") is None

    first = hook(api, "subscription.activated", entity(created["id"], t), event_id="evt_ac12")
    assert first.json() == {"status": "applied"}
    assert seats(migrated_db, t["tenant_id"]) == {"FULL": 5, "LITE": 20, "GUEST": None}
    again = hook(
        api, "subscription.activated", entity(created["id"], t, quantity=9), event_id="evt_ac12"
    )
    assert again.json() == {"status": "duplicate"}
    assert seats(migrated_db, t["tenant_id"])["FULL"] == 5

    page = api.client.get(URL, headers=owner(api, t)).json()
    assert page["planName"] == "Standard" and page["cycle"] == "monthly"
    assert page["renewalAmountPaise"] == 5 * 49900
    assert page["expiresAt"].startswith("2030-03-17")
    assert page["paymentState"] == "ok" and page["readOnly"] is False
    assert page["pendingCheckoutUrl"] is None
    assert [f["label"] for f in page["features"]] == ["Audits", "Actions"]
    with migrated_db.admin() as conn:
        logged = conn.execute(
            "SELECT action, user_name FROM platform.activity_log WHERE tenant_id = %s"
            " AND entity_type = 'subscription' ORDER BY at",
            (t["tenant_id"],),
        ).fetchall()
    assert [row[0] for row in logged] == ["checkout_start", "plan_applied"]
    assert logged[1][1] == "Razorpay"


def test_a_live_subscription_is_changed_in_place_and_follows_the_update(
    api, tenants, billing, migrated_db
):
    t = tenants["a"]
    created = checkout(api, t, 3).json()
    sub = billing.calls[0][1]["id"]
    hook(api, "subscription.activated", entity(sub, t, quantity=3))
    r = checkout(api, t, 8, plan="pro")
    assert r.json() == {"mode": "updated", "checkoutUrl": None}
    assert billing.calls[-1] == ("update", {"id": sub, "plan_id": "plan_pro_m", "quantity": 8})
    # Unchanged until Razorpay confirms the charge.
    assert seats(migrated_db, t["tenant_id"])["FULL"] == 3
    hook(api, "subscription.updated", entity(sub, t, quantity=8, plan_id="plan_pro_m"))
    assert seats(migrated_db, t["tenant_id"]) == {"FULL": 8, "LITE": None, "GUEST": None}
    assert api.client.get(URL, headers=owner(api, t)).json()["planName"] == "Professional"
    assert created["mode"] == "checkout"


def test_a_subscription_razorpay_cannot_change_gets_a_new_checkout_and_is_replaced(
    api, tenants, billing, migrated_db
):
    t = tenants["a"]
    checkout(api, t, 2)
    old = billing.calls[0][1]["id"]
    hook(api, "subscription.activated", entity(old, t, quantity=2))
    billing.update_error = ProviderError(
        400, "BAD_REQUEST_ERROR", "UPI subscriptions cannot change"
    )
    r = checkout(api, t, 4)
    assert r.json()["mode"] == "checkout"
    new = billing.calls[-1][1]["id"]
    hook(api, "subscription.activated", entity(new, t, quantity=4))
    assert seats(migrated_db, t["tenant_id"])["FULL"] == 4
    # The old one stops charging.
    assert billing.calls[-1] == ("cancel", {"id": old})


def test_a_late_webhook_for_a_replaced_subscription_changes_nothing(
    api, tenants, billing, migrated_db
):
    # CodeAnt on #418: a delayed activation of the old subscription must not take the plan back.
    t = tenants["a"]
    checkout(api, t, 2)
    old = billing.calls[0][1]["id"]
    hook(api, "subscription.activated", entity(old, t, quantity=2, current_end=1_950_000_000))
    billing.update_error = ProviderError(
        400, "BAD_REQUEST_ERROR", "UPI subscriptions cannot change"
    )
    checkout(api, t, 4)
    new = billing.calls[-1][1]["id"]
    hook(api, "subscription.activated", entity(new, t, quantity=4, current_end=1_960_000_000))
    with migrated_db.admin() as conn:
        before = conn.execute(
            "SELECT subscription_id, expires_at FROM platform.tenant_plans WHERE tenant_id = %s",
            (t["tenant_id"],),
        ).fetchone()
    late = hook(api, "subscription.charged", entity(old, t, quantity=2, current_end=1_990_000_000))
    assert late.status_code == 200, late.text
    with migrated_db.admin() as conn:
        after = conn.execute(
            "SELECT subscription_id, expires_at FROM platform.tenant_plans WHERE tenant_id = %s",
            (t["tenant_id"],),
        ).fetchone()
    assert after == before
    assert seats(migrated_db, t["tenant_id"])["FULL"] == 4
    assert billing.calls[-1] == ("cancel", {"id": old})


def test_a_new_subscription_never_moves_the_expiry_back(api, tenants, billing, migrated_db):
    t = tenants["a"]
    checkout(api, t, 2)
    old = billing.calls[0][1]["id"]
    hook(api, "subscription.activated", entity(old, t, quantity=2, current_end=1_990_000_000))
    billing.update_error = ProviderError(400, "BAD_REQUEST_ERROR", "eMandate")
    checkout(api, t, 3)
    new = billing.calls[-1][1]["id"]
    hook(api, "subscription.activated", entity(new, t, quantity=3, current_end=1_900_000_000))
    with migrated_db.admin() as conn:
        expires = conn.execute(
            "SELECT extract(epoch FROM expires_at)::bigint FROM platform.tenant_plans"
            " WHERE tenant_id = %s",
            (t["tenant_id"],),
        ).fetchone()[0]
    assert expires == 1_990_000_000
    assert seats(migrated_db, t["tenant_id"])["FULL"] == 3


def test_a_failed_cancel_is_left_for_support_in_the_activity_log(
    api, tenants, billing, migrated_db
):
    t = tenants["a"]
    checkout(api, t, 2)
    old = billing.calls[0][1]["id"]
    hook(api, "subscription.activated", entity(old, t, quantity=2))
    billing.update_error = ProviderError(400, "BAD_REQUEST_ERROR", "eMandate")
    checkout(api, t, 3)
    billing.cancel_error = ProviderError(0, "provider_unreachable", "down")
    hook(api, "subscription.activated", entity(billing.calls[-1][1]["id"], t, quantity=3))
    with migrated_db.admin() as conn:
        row = conn.execute(
            "SELECT after FROM platform.activity_log WHERE tenant_id = %s"
            " AND action = 'cancel_failed'",
            (t["tenant_id"],),
        ).fetchone()
    assert row[0] == {"providerId": old, "error": "provider_unreachable"}


def test_failing_renewals_show_and_payment_failures_change_nothing(
    api, tenants, billing, migrated_db
):
    t = tenants["a"]
    checkout(api, t, 2)
    sub = billing.calls[0][1]["id"]
    hook(api, "subscription.activated", entity(sub, t, quantity=2))
    failed = hook(
        api,
        "payment.failed",
        entity(sub, t, quantity=50),
        payment={"id": "pay_1", "status": "failed", "notes": {"tenant_id": t["tenant_id"]}},
    )
    assert failed.json() == {"status": "applied"}
    hook(api, "subscription.pending", entity(sub, t, status="pending", quantity=2))
    assert api.client.get(URL, headers=owner(api, t)).json()["paymentState"] == "failing"
    me = api.client.get("/api/platform/me", headers=api.as_user(t, "admin")).json()
    assert me["billing"]["paymentState"] == "failing"
    assert me["user"]["isOwner"] is False
    hook(api, "subscription.halted", entity(sub, t, status="halted", quantity=2))
    assert api.client.get(URL, headers=owner(api, t)).json()["paymentState"] == "halted"
    hook(api, "subscription.charged", entity(sub, t, quantity=2, current_end=1_950_000_000))
    page = api.client.get(URL, headers=owner(api, t)).json()
    assert page["paymentState"] == "ok" and page["expiresAt"].startswith("2031-10-17")
    assert seats(migrated_db, t["tenant_id"])["FULL"] == 2


def test_webhooks_not_for_a_known_tenant_are_ignored(api, tenants, billing):
    r = hook(
        api,
        "subscription.activated",
        {"id": "sub_other", "status": "active", "quantity": 1, "notes": []},
    )
    assert r.json() == {"status": "ignored"}


def test_billing_is_for_the_owner_and_checkout_needs_setup(api, tenants, billing):
    t = tenants["a"]
    for kind in ("admin", "auditor"):
        r = api.client.get(URL, headers=api.as_user(t, kind))
        assert (r.status_code, r.json()["error"]["code"]) == (403, "owner_only")
    assert checkout(api, t, 1, plan="nope").json()["error"]["code"] == "unknown_plan"
    assert checkout(api, t, 1, cycle="yearly", plan="pro").json()["error"]["code"] == "unknown_plan"
    state = api.client.app.state
    state.billing = BillingSetup(None, "", parse_catalogue(json.dumps(PLANS)))
    r = checkout(api, t, 1)
    assert (r.status_code, r.json()["error"]["code"]) == (409, "checkout_not_set_up")
    assert api.client.get(URL, headers=owner(api, t)).json()["checkoutAvailable"] is False


def test_checkout_keeps_licences_in_use(api, tenants, billing):
    t = tenants["a"]
    r = checkout(api, t, 1)
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "below_used"
    assert r.json()["error"]["details"]["used"] == 2


def test_plans_profile_and_notes_for_invoices(api, tenants, billing, migrated_db):
    t = tenants["a"]
    plans = api.client.get(f"{URL}/plans", headers=owner(api, t)).json()
    assert [p["code"] for p in plans] == ["standard", "pro"]
    assert plans[0]["prices"] == [
        {"cycle": "monthly", "amountPaise": 49900},
        {"cycle": "yearly", "amountPaise": 499000},
    ]
    profile = {
        "legalName": "North Ltd",
        "email": "accounts@example.test",
        "addressLine1": "1 High Street",
        "city": "Pune",
        "state": "Maharashtra",
        "postcode": "411001",
        "gstin": "27AAAAA0000A1Z5",
    }
    bad = api.client.put(f"{URL}/profile", json={**profile, "gstin": "123"}, headers=owner(api, t))
    assert bad.status_code == 422
    r = api.client.put(f"{URL}/profile", json=profile, headers=owner(api, t))
    assert r.status_code == 200, r.text
    assert r.json()["country"] == "IN"
    checkout(api, t, 2, cycle="yearly")
    notes = billing.calls[-1][1]["notes"]
    assert notes["gstin"] == "27AAAAA0000A1Z5"
    assert notes["billing_address"] == "1 High Street, Pune, Maharashtra, 411001, IN"
    assert billing.calls[-1][1]["total_count"] == 10


def test_invoices_list_and_export(api, tenants, billing):
    t = tenants["a"]
    checkout(api, t, 2)
    sub = billing.calls[0][1]["id"]
    hook(api, "subscription.activated", entity(sub, t, quantity=2))
    billing.invoice_items[sub] = [
        {
            "id": "inv_1",
            "date": 1_800_000_000,
            "amount": 99800,
            "currency": "INR",
            "status": "paid",
            "short_url": "https://rzp.example/i/1",
            "line_items": [{"name": "Standard monthly"}],
        },
        {
            "id": "inv_2",
            "date": 1_802_592_000,
            "amount": 99800,
            "currency": "INR",
            "status": "issued",
            "description": "=SUM(A1)",
            "short_url": None,
        },
    ]
    items = api.client.get(f"{URL}/invoices", headers=owner(api, t)).json()["items"]
    assert [i["id"] for i in items] == ["inv_2", "inv_1"]
    assert items[1]["description"] == "Standard monthly"
    assert items[1]["url"] == "https://rzp.example/i/1"
    csv = api.client.get(f"{URL}/invoices/csv", headers=owner(api, t))
    assert csv.headers["content-type"].startswith("text/csv")
    lines = csv.text.lstrip("\ufeff").splitlines()
    assert lines[0] == "Invoice,Date,Description,Amount,Currency,Status,Link"
    assert lines[1] == "inv_2,2027-02-14,'=SUM(A1),998.00,INR,issued,"


def test_contact_support_sends_the_tenant_and_plan(api, tenants, billing):
    t = tenants["a"]
    r = api.client.post(
        f"{URL}/support", json={"message": "We need 50 more licences."}, headers=owner(api, t)
    )
    assert r.json() == {"sent": True}
    email = api.client.app.state.mail.sent[-1]
    assert email.to == "support@example.test"
    assert f"({t['code']}, {t['tenant_id']})" in email.text
    assert "Plan: none" in email.text and "We need 50 more licences." in email.text
    api.client.app.state.support_email = None
    r = api.client.post(f"{URL}/support", json={"message": "Hello"}, headers=owner(api, t))
    assert r.json() == {"sent": False}


def test_seven_days_past_expiry_is_read_only_except_billing(
    api, tenants, billing, migrated_db, monkeypatch
):
    """A20: the tenant reads and exports; nothing changes until the Owner pays."""
    t = tenants["a"]
    url = migrated_db.admin_url
    monkeypatch.setenv("GETAUDITS_SUPPORT_DATABASE_URL", url)
    past = (datetime.now(UTC) - timedelta(days=8)).date().isoformat()
    assert (
        support_main(
            [
                "plan-set",
                "--tenant",
                t["code"],
                "--plan",
                "standard",
                "--expires",
                past,
                "--cycle",
                "yearly",
                "--full",
                "4",
            ]
        )
        == 0
    )
    me = api.client.get("/api/platform/me", headers=api.as_user(t, "admin")).json()
    assert me["billing"]["readOnly"] is True
    actions = {a for p in me["entitlement"]["policies"].values() for a in p["actionScopes"]}
    assert actions and all(a.endswith((":view", ":export")) for a in actions)
    r = api.client.post("/api/platform/governance/reset", headers=api.as_user(t, "admin"))
    assert r.status_code == 403
    page = api.client.get(URL, headers=owner(api, t)).json()
    assert page["readOnly"] is True and page["source"] == "support"
    assert seats(migrated_db, t["tenant_id"])["FULL"] == 4
    # Paying again lifts it.
    checkout(api, t, 4)
    hook(
        api,
        "subscription.activated",
        entity(billing.calls[-1][1]["id"], t, quantity=4, current_end=1_900_000_000),
    )
    me = api.client.get("/api/platform/me", headers=api.as_user(t, "admin")).json()
    assert me["billing"]["readOnly"] is False


def test_plan_set_records_the_change_and_refuses_bad_input(
    tenants, migrated_db, monkeypatch, capsys
):
    t = tenants["a"]
    monkeypatch.setenv("GETAUDITS_SUPPORT_DATABASE_URL", migrated_db.admin_url)
    assert (
        support_main(
            [
                "plan-set",
                "--tenant",
                t["code"],
                "--plan",
                "Enterprise (invoiced)",
                "--expires",
                "2027-12-31",
                "--lite",
                "40",
            ]
        )
        == 0
    )
    assert (
        support_main(
            [
                "plan-set",
                "--tenant",
                t["code"],
                "--plan",
                "x",
                "--expires",
                "2027-12-31",
                "--full",
                "-1",
            ]
        )
        == 1
    )
    assert "Refused" in capsys.readouterr().out
    with migrated_db.admin() as conn:
        plan = conn.execute(
            "SELECT plan_code, expires_at, source FROM platform.tenant_plans WHERE tenant_id = %s",
            (t["tenant_id"],),
        ).fetchone()
        logged = conn.execute(
            "SELECT after FROM platform.activity_log WHERE tenant_id = %s AND action = 'plan_set'",
            (t["tenant_id"],),
        ).fetchall()
    assert plan[0] == "Enterprise (invoiced)" and plan[2] == "support"
    assert plan[1] == datetime(2027, 12, 31, 23, 59, 59, tzinfo=UTC)
    assert len(logged) == 1 and logged[0][0]["seats"] == {"LITE": 40}


def test_helpers():
    assert read_only(None, datetime.now(UTC)) is False
    expired = datetime(2027, 1, 1, tzinfo=UTC)
    assert read_only(expired, expired + timedelta(days=6, hours=23)) is False
    assert read_only(expired, expired + timedelta(days=7)) is True
    assert read_actions(
        {"audit:portal:view", "audit:portal:create", "analytics:portal:export"}
    ) == {"audit:portal:view", "analytics:portal:export"}
    body = b'{"a":1}'
    good = hmac.new(b"s", body, hashlib.sha256).hexdigest()
    assert signature_ok(body, good, "s") and not signature_ok(body, good, "t")
    assert not signature_ok(body, None, "s")
    with pytest.raises(ValueError, match="not catalogue features"):
        parse_catalogue(json.dumps([{**PLANS[0], "features": ["feat:nope"]}]))


def test_a_read_only_tenants_api_keys_read_only(tenants, migrated_db, make_key, monkeypatch):
    """A20 for the public API: a key's grant keeps only reading actions while read only."""
    t = tenants["a"]
    key = make_key(t)
    place = {
        "name": "Riverside depot",
        "companyId": t["companies"][0],
        "city": "Leeds",
        "timeZone": "Europe/London",
    }
    assert key("PUT", "/v1/locations/RO-1", json=place).status_code == 201
    monkeypatch.setenv("GETAUDITS_SUPPORT_DATABASE_URL", migrated_db.admin_url)
    past = (datetime.now(UTC) - timedelta(days=8)).date().isoformat()
    assert support_main(["plan-set", "--tenant", t["code"], "--plan", "x", "--expires", past]) == 0
    refused = key("PUT", "/v1/locations/RO-2", json=place)
    assert (refused.status_code, refused.json()["error"]["code"]) == (403, "forbidden")
    # Reading keys keep reading.
    kept = authorizer_grants(["reporting:read", "locations:write"], True)
    assert kept == {
        "feat:audits": ["audit:api:read"],
        "feat:actions": ["action:api:read"],
        "feat:analytics": ["analytics:api:read"],
    }


def test_the_renewal_notice_is_written_for_each_person_in_the_tenant_format():
    from getaudits_platform.billing import renewal_notice

    now = datetime(2027, 1, 20, tzinfo=UTC)
    ended = {"expires_at": datetime(2027, 1, 10, 23, 59, 59, tzinfo=UTC), "payment_state": "ok"}
    assert renewal_notice(ended, owner=False, date_format="D MMM YYYY", now=now) == (
        "This account is read only: the plan ended on 10 Jan 2027. Ask the account Owner to renew."
    )
    assert renewal_notice(ended, owner=True, date_format="DD/MM/YYYY", now=now).endswith(
        "ended on 10/01/2027. Renew in Billing."
    )
    recent = {**ended, "expires_at": datetime(2027, 1, 18, tzinfo=UTC)}
    assert renewal_notice(recent, owner=False, date_format="D MMM YYYY", now=now) is None
    assert renewal_notice(recent, owner=True, date_format="YYYY-MM-DD", now=now) == (
        "The plan ended on 2027-01-18. The account becomes read only on 2027-01-25."
        " Renew in Billing."
    )
    failing = {"expires_at": datetime(2027, 2, 1, tzinfo=UTC), "payment_state": "failing"}
    assert "did not go through" in renewal_notice(
        failing, owner=True, date_format="MM/DD/YYYY", now=now
    )
    assert renewal_notice(None, owner=True, date_format="D MMM YYYY", now=now) is None
