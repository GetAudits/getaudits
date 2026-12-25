"""The plan catalogue and the public prices (022 T1; FR-022-01 to 03; AC-022-01)."""

import json

import pytest
from getaudits_platform.billing import PLANS_FILE, bundled_catalogue, parse_catalogue
from getaudits_platform.settings import BillingSetup, PlatformSettings, billing_from

from .test_billing import URL, FakeRazorpay, owner

SETTINGS = {
    "database_url": "",
    "region": "ap-southeast-2",
    "cognito_issuer": "",
    "cognito_client_id": "",
    "jwks_url": "",
}


@pytest.fixture
def bundled(api):
    state = api.client.app.state
    saved = state.billing
    state.billing = BillingSetup(None, "", bundled_catalogue(""))
    yield state
    state.billing = saved


def test_anyone_can_read_both_plans_in_rupees(api, bundled):
    r = api.client.get("/api/platform/pricing")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["currency"] == "INR"
    assert [
        (
            p["code"],
            p["liteSeats"],
            p["guestSeats"],
            {c["cycle"]: c["amountPaise"] for c in p["prices"]},
        )
        for p in body["plans"]
    ] == [
        ("starter", 10, 10, {"monthly": 69900, "yearly": 670800}),
        ("business", None, None, {"monthly": 199900, "yearly": 1918800}),
    ]
    assert "providerPlanId" not in r.text
    assert "max-age" in r.headers["cache-control"]


def test_a_year_costs_a_fifth_less_than_twelve_months():
    for plan in bundled_catalogue("").plans:
        monthly, yearly = plan.cycles["monthly"].amount_paise, plan.cycles["yearly"].amount_paise
        # A whole number of rupees a month, at most one rupee from 20% off.
        assert yearly % 1200 == 0
        assert abs(yearly / 12 - monthly * 0.8) < 100


def test_each_stage_gets_only_its_own_razorpay_ids(tmp_path):
    raw = json.loads(PLANS_FILE.read_text(encoding="utf-8"))
    raw["plans"][0]["cycles"]["monthly"]["providerPlanIds"] = {"dev": "plan_dev_1"}
    path = tmp_path / "plans.json"
    path.write_text(json.dumps(raw), encoding="utf-8")
    dev, prod = bundled_catalogue("dev", path), bundled_catalogue("prod", path)
    assert not dev.on_sale and not prod.on_sale  # one plan made is not all of them
    assert dev.by_provider_plan("plan_dev_1")[0].code == "starter"
    assert prod.by_provider_plan("plan_dev_1") is None
    assert dev.by_provider_plan("") is None


def test_plans_given_with_the_keys_win_over_the_file():
    given = [
        {
            "code": "own",
            "name": "Own",
            "cycles": {"monthly": {"providerPlanId": "p", "amountPaise": 1}},
        }
    ]
    ours = billing_from(PlatformSettings(**SETTINGS, billing_plans=json.dumps(given)))
    assert [p.code for p in ours.catalogue.plans] == ["own"]
    default = billing_from(PlatformSettings(**SETTINGS))
    assert [p.code for p in default.catalogue.plans] == ["starter", "business"]
    assert default.provider is None


def test_checkout_is_not_set_up_until_razorpay_has_the_plan(api, seed_factory, bundled):
    t = seed_factory()["a"]
    bundled.billing = BillingSetup(FakeRazorpay(), "s", bundled_catalogue(""))
    assert api.client.get(URL, headers=owner(api, t)).json()["checkoutAvailable"] is False
    r = api.client.post(
        f"{URL}/checkout",
        json={"planCode": "starter", "cycle": "monthly", "fullLicences": 50},
        headers=owner(api, t),
    )
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "checkout_not_set_up"


def test_checkout_is_off_until_every_plan_and_cycle_is_in_razorpay():
    raw = [
        {
            "code": "starter",
            "name": "Starter",
            "cycles": {
                "monthly": {"amountPaise": 100, "providerPlanId": "plan_1"},
                "yearly": {"amountPaise": 1000},
            },
        }
    ]
    assert parse_catalogue(json.dumps(raw)).on_sale is False
    raw[0]["cycles"]["yearly"]["providerPlanId"] = "plan_2"
    assert parse_catalogue(json.dumps(raw)).on_sale is True
    assert parse_catalogue(None).on_sale is False
