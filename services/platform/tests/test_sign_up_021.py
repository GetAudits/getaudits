"""Sign up for a 14-day free trial (021 T1; FR-021-02 to 07; AC-021-01 to 04).

The route runs against FakeIdentity; the database is checked as the admin, which row-level
security does not limit.
"""

import hashlib
import hmac
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from getaudits_platform.billing import read_only, renewal_notice
from getaudits_platform.identity import IdentityError
from getaudits_platform.sign_up import SignUpConfig, code_base, visitor_address

SIGN_UP = "/api/platform/sign-up"


def _form(email: str | None = None, company: str | None = None, **extra) -> dict:
    return {
        "companyName": company or f"Acme {uuid.uuid4().hex[:6]}",
        "firstName": "Asha",
        "lastName": "Rao",
        "email": email or f"s{uuid.uuid4().hex[:10]}@example.test",
        **extra,
    }


def _from(address: str | None = None) -> dict:
    return {"X-Forwarded-For": address or f"10.{uuid.uuid4().int % 250}.{uuid.uuid4().int % 250}.9"}


def _tenant(db, code: str) -> dict | None:
    with db.admin() as conn:
        row = conn.execute("SELECT id FROM platform.tenants WHERE code = %s", (code,)).fetchone()
    return {"id": row[0]} if row else None


@pytest.fixture
def config(api):
    state = api.client.app.state
    before = state.sign_up
    yield state
    state.sign_up = before


def test_sign_up_makes_a_trial_tenant_with_its_owner(api, migrated_db):
    form = _form(company="Kitchen & Co. Hotels")
    r = api.client.post(SIGN_UP, json=form, headers=_from())
    assert r.status_code == 201, r.text
    body = r.json()
    code = body["companyCode"]
    assert code.startswith("KITCHENCOHOT")
    assert body["signInPath"] == f"/login/{code}"
    assert body["trialDays"] == 14

    tenant = _tenant(migrated_db, code)
    assert tenant is not None
    with migrated_db.admin() as conn:
        plan = conn.execute(
            "SELECT plan_code, source, expires_at FROM platform.tenant_plans WHERE tenant_id = %s",
            (tenant["id"],),
        ).fetchone()
        owner = conn.execute(
            "SELECT u.email, u.licence_type, u.is_owner, r.name FROM platform.users u"
            " JOIN platform.user_roles ur ON ur.user_id = u.id AND ur.tenant_id = u.tenant_id"
            " JOIN platform.roles r ON r.id = ur.role_id AND r.tenant_id = ur.tenant_id"
            " WHERE u.tenant_id = %s",
            (tenant["id"],),
        ).fetchall()
        companies = conn.execute(
            "SELECT name, code FROM platform.companies WHERE tenant_id = %s", (tenant["id"],)
        ).fetchall()
        seats = dict(
            conn.execute(
                "SELECT licence_type, seats FROM platform.licence_seats WHERE tenant_id = %s",
                (tenant["id"],),
            ).fetchall()
        )
        logged = conn.execute(
            "SELECT count(*) FROM platform.activity_log WHERE tenant_id = %s"
            " AND entity_type = 'company' AND action = 'create'",
            (tenant["id"],),
        ).fetchone()[0]
    assert plan[0] == "trial" and plan[1] == "trial"
    days = (plan[2] - datetime.now(UTC)) / timedelta(days=1)
    assert 13.9 < days <= 14
    assert owner == [(form["email"], "FULL", True, "Owner")]
    assert companies == [("Kitchen & Co. Hotels", f"{code}-CO-00001")]
    assert seats == {"FULL": 5, "LITE": 5, "GUEST": 5}
    assert logged == 1
    assert api.identity.users[form["email"]]["tenant_id"] == tenant["id"]


def test_the_same_company_name_gets_the_next_free_code(api):
    name = f"Twin {uuid.uuid4().hex[:5]}"
    first = api.client.post(SIGN_UP, json=_form(company=name), headers=_from())
    second = api.client.post(SIGN_UP, json=_form(company=name), headers=_from())
    assert first.status_code == second.status_code == 201
    assert second.json()["companyCode"] == first.json()["companyCode"] + "2"


def test_an_email_with_an_account_or_a_trial_is_refused(api, migrated_db):
    form = _form()
    assert api.client.post(SIGN_UP, json=form, headers=_from()).status_code == 201
    again = api.client.post(SIGN_UP, json=_form(email=form["email"].upper()), headers=_from())
    assert again.status_code == 409
    assert again.json()["error"]["code"] == "email_in_use"
    assert "Sign in instead" in again.json()["error"]["message"]

    known = f"k{uuid.uuid4().hex[:8]}@example.test"
    api.identity.users[known] = {"sub": "sub-known", "enabled": True, "tenant_id": "t"}
    company = f"Known {uuid.uuid4().hex[:5]}"
    r = api.client.post(SIGN_UP, json=_form(email=known, company=company), headers=_from())
    assert r.status_code == 409
    assert _tenant(migrated_db, code_base(company)) is None


def test_more_than_three_an_hour_from_one_address_are_refused(api):
    address = "203.0.113.77"
    for _ in range(3):
        assert api.client.post(SIGN_UP, json=_form(), headers=_from(address)).status_code == 201
    busy = api.client.post(SIGN_UP, json=_form(), headers=_from(address))
    assert busy.status_code == 429
    assert busy.json()["error"]["message"] == "Sign-up is busy. Try again later."


def test_the_daily_cap_refuses_past_it(api, config):
    config.sign_up = SignUpConfig(per_day=0)
    r = api.client.post(SIGN_UP, json=_form(), headers=_from())
    assert r.status_code == 429


def test_the_hidden_field_answers_alike_and_makes_nothing(api, migrated_db):
    form = _form(website="http://spam.example")
    r = api.client.post(SIGN_UP, json=form, headers=_from())
    assert r.status_code == 201
    assert form["email"] not in api.identity.users
    assert _tenant(migrated_db, r.json()["companyCode"]) is None


def test_a_failed_invite_keeps_nothing(api, migrated_db, monkeypatch):
    def fail(**_):
        raise IdentityError("identity_unavailable", "down")

    monkeypatch.setattr(api.identity, "invite", fail)
    company = f"Fail {uuid.uuid4().hex[:5]}"
    r = api.client.post(SIGN_UP, json=_form(company=company), headers=_from())
    assert r.status_code == 503
    assert _tenant(migrated_db, code_base(company)) is None


def test_sign_up_can_be_switched_off(api, config):
    config.sign_up = SignUpConfig(enabled=False)
    r = api.client.post(SIGN_UP, json=_form(), headers=_from())
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "sign_up_off"


def test_after_the_trial_the_account_is_read_only_with_a_banner(api, migrated_db):
    form = _form()
    r = api.client.post(SIGN_UP, json=form, headers=_from())
    tenant = _tenant(migrated_db, r.json()["companyCode"])
    sub = api.identity.users[form["email"]]["sub"]
    headers = api.headers(sub, tenant["id"])

    during = api.client.get("/api/platform/me", headers=headers).json()["billing"]
    assert during["readOnly"] is False
    assert during["notice"] == "Free trial: 14 days left. Choose a plan in Billing."

    with migrated_db.admin() as conn:
        conn.execute(
            "UPDATE platform.tenant_plans SET expires_at = now() - interval '1 hour'"
            " WHERE tenant_id = %s",
            (tenant["id"],),
        )
    after = api.client.get("/api/platform/me", headers=headers).json()["billing"]
    assert after["readOnly"] is True
    assert after["notice"].startswith("This account is read only: the free trial ended on ")
    assert after["notice"].endswith("Choose a plan in Billing.")


def test_trial_rules_without_a_database():
    now = datetime(2027, 1, 10, 12, tzinfo=UTC)
    ended = now - timedelta(hours=1)
    assert read_only(ended, now, "trial") is True
    assert read_only(ended, now, "provider") is False  # paid plans keep seven days (A20)
    plan = {"expires_at": ended, "source": "trial", "payment_state": "ok"}
    staff = renewal_notice(plan, owner=False, date_format="DD MMM YYYY", now=now)
    assert staff == (
        "This account is read only: the free trial ended on 10 Jan 2027."
        " Ask the account Owner to choose a plan."
    )
    soon = {**plan, "expires_at": now + timedelta(hours=5)}
    assert renewal_notice(soon, owner=True, date_format="DD MMM YYYY", now=now) == (
        "Free trial: 1 day left. Choose a plan in Billing."
    )
    assert renewal_notice(soon, owner=False, date_format="DD MMM YYYY", now=now) is None


def test_the_visitor_address_and_code_rules():
    assert visitor_address({"cloudfront-viewer-address": "198.51.100.4:443"}, "x") == "198.51.100.4"
    assert visitor_address({"x-forwarded-for": "198.51.100.5, 10.0.0.1"}, "x") == "198.51.100.5"
    assert visitor_address({}, None) == "unknown"
    assert code_base("Acme Foods Private Limited") == "ACMEFOODSPRI"
    assert code_base("!!") == "TRIAL"


def test_nothing_is_invited_when_a_later_write_fails(api, migrated_db, monkeypatch):
    async def fail(*_):
        raise IdentityError("identity_unavailable", "stands in for a failed write")

    monkeypatch.setattr("getaudits_platform.sign_up.set_seats", fail)
    form = _form(company=f"Late {uuid.uuid4().hex[:5]}")
    assert api.client.post(SIGN_UP, json=form, headers=_from()).status_code == 503
    assert form["email"] not in api.identity.users
    assert _tenant(migrated_db, code_base(form["companyName"])) is None


def test_the_owner_gets_the_invited_identity(api, migrated_db):
    form = _form()
    assert api.client.post(SIGN_UP, json=form, headers=_from()).status_code == 201
    with migrated_db.admin() as conn:
        subject = conn.execute(
            "SELECT auth_subject FROM platform.users WHERE email = %s", (form["email"],)
        ).fetchone()[0]
    assert subject == api.identity.users[form["email"]]["sub"]


def test_the_kept_hashes_need_the_key(api, migrated_db, config):
    config.sign_up = SignUpConfig(hash_key="test-key")
    form = _form()
    assert api.client.post(SIGN_UP, json=form, headers=_from()).status_code == 201
    plain = hashlib.sha256(form["email"].encode()).hexdigest()
    keyed = hmac.new(b"test-key", form["email"].encode(), hashlib.sha256).hexdigest()
    with migrated_db.admin() as conn:
        kept = {
            row[0]
            for row in conn.execute("SELECT email_hash FROM platform.sign_up_attempts").fetchall()
        }
    assert keyed in kept
    assert plain not in kept
