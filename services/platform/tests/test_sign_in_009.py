"""Sign-in methods, mobile codes, password expiry (009 T29; FR-009-35 to 37; AC-009-13; A17).

The routes run against a fake Cognito (FakeIdentity) and a fake SMS sender; the Cognito trigger
side is in deploy/lambdas/tests/test_sign_in_triggers.py. Codes come from the fake sender's
messages.
"""

import asyncio
import re
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from getaudits_platform.internal_app import create_platform_internal_app
from getaudits_platform.sms import FakeSms
from psycopg import sql

GOV = "/api/platform/governance/sign-in"
ME = "/api/platform/me"
SIGN_IN = "/api/platform/sign-in"
NUMBER = {"mobileCountryCode": "+91", "phone": "98765 43210"}
E164 = "+919876543210"
ON = {"passwordSignIn": True, "mobileSignIn": True, "passwordExpiryDays": 0}


@pytest.fixture
def tenants(seed_factory):
    return seed_factory()


@pytest.fixture
def sms(api):
    sender = FakeSms()
    app = api.client.app
    before = app.state.sms
    app.state.sms = sender
    yield sender
    app.state.sms = before


@pytest.fixture(scope="module")
def internal(migrated_db):
    app = create_platform_internal_app(database_url=migrated_db.app_url, open_timeout=5)
    loop = {"loop_factory": asyncio.SelectorEventLoop}
    with TestClient(app, backend_options=loop, raise_server_exceptions=False) as c:
        yield c


def last_code(sms: FakeSms) -> str:
    return re.match(r"([0-9]{6}) ", sms.sent[-1]["message"]).group(1)


def set_number(migrated_db, user_id: str, *, verified: bool) -> None:
    with migrated_db.admin() as conn:
        conn.execute(
            "UPDATE platform.users SET mobile_country_code = '+91', phone = '98765 43210',"
            " mobile_verified_at = CASE WHEN %s THEN now() END WHERE id = %s",
            (verified, user_id),
        )


def turn_on_mobile(api, tenant) -> None:
    r = api.client.put(GOV, json=ON, headers=api.as_user(tenant, "owner"))
    assert r.status_code == 200, r.text


def ask(api, tenant, number=NUMBER):
    return api.client.post(f"{SIGN_IN}/code", json={"tenantCode": tenant["code"], **number})


def answer(api, tenant, code: str, number=NUMBER):
    return api.client.post(
        f"{SIGN_IN}/code/answer", json={"tenantCode": tenant["code"], **number, "code": code}
    )


# Governance: sign-in methods and expiry


def test_only_the_owner_changes_sign_in_and_one_method_stays_on(api, tenants, sms, migrated_db):
    a = tenants["a"]
    assert api.client.put(GOV, json=ON, headers=api.as_user(a, "admin")).status_code == 403
    none = {**ON, "passwordSignIn": False, "mobileSignIn": False}
    assert api.client.put(GOV, json=none, headers=api.as_user(a, "owner")).status_code == 422
    bad_days = {**ON, "passwordExpiryDays": 30}
    assert api.client.put(GOV, json=bad_days, headers=api.as_user(a, "owner")).status_code == 422
    body = api.client.put(
        GOV, json={**ON, "passwordExpiryDays": 90}, headers=api.as_user(a, "owner")
    ).json()
    assert body["mobileSignIn"] is True
    assert body["passwordExpiryDays"] == 90
    assert body["minPasswordLength"] == 10
    assert body["smsAvailable"] is True
    # Reset to defaults leaves sign-in alone, so it can never lock anyone out.
    api.client.post("/api/platform/governance/reset", headers=api.as_user(a, "owner"))
    after = api.client.get("/api/platform/governance", headers=api.as_user(a, "owner")).json()
    assert after["mobileSignIn"] is True
    assert after["passwordExpiryDays"] == 90
    with migrated_db.admin() as conn:
        logged = conn.execute(
            "SELECT before, after FROM platform.activity_log WHERE tenant_id = %s"
            " AND entity_type = 'governance' AND after ? 'mobile_sign_in' ORDER BY at",
            (a["tenant_id"],),
        ).fetchall()
    assert logged[-1][0]["mobile_sign_in"] is False
    assert logged[-1][1] == {
        "password_sign_in": True,
        "mobile_sign_in": True,
        "password_expiry_days": 90,
        "session_idle_minutes": 15,
        "session_max_hours": 0,
        "second_step_rule": "nobody",
    }


def test_the_idle_limit_is_15_minutes_until_the_owner_changes_it(api, tenants, sms):
    a = tenants["a"]
    owner = api.as_user(a, "owner")

    def limit() -> int:
        me = api.client.get(ME, headers=api.as_user(a, "admin")).json()
        return me["governance"]["sessionIdleMinutes"]

    assert limit() == 15
    assert (
        api.client.put(GOV, json={**ON, "sessionIdleMinutes": 7}, headers=owner).status_code == 422
    )
    r = api.client.put(GOV, json={**ON, "sessionIdleMinutes": 30}, headers=owner)
    assert r.status_code == 200, r.text
    assert r.json()["sessionIdleMinutes"] == limit() == 30
    # A client that does not know the setting leaves it as it is.
    api.client.put(GOV, json=ON, headers=owner)
    assert limit() == 30


def test_mobile_sign_in_cannot_be_turned_on_without_sms(api, tenants):
    a = tenants["a"]
    r = api.client.put(GOV, json=ON, headers=api.as_user(a, "owner"))
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "sms_unavailable"


def test_an_old_password_must_be_changed_and_a_change_restarts_the_clock(api, tenants, migrated_db):
    a = tenants["a"]
    user = a["users"]["auditor"]
    with migrated_db.admin() as conn:
        conn.execute(
            "UPDATE platform.users SET password_changed_at = %s WHERE id = %s",
            (datetime.now(UTC) - timedelta(days=91), user["id"]),
        )
    headers = api.as_user(a, "auditor")
    assert api.client.get(ME, headers=headers).json()["user"]["mustChangePassword"] is False
    days = {"passwordSignIn": True, "mobileSignIn": False, "passwordExpiryDays": 90}
    api.client.put(GOV, json=days, headers=api.as_user(a, "owner"))
    assert api.client.get(ME, headers=headers).json()["user"]["mustChangePassword"] is True

    wrong = {"currentPassword": "not it", "newPassword": "a-new-password-1"}
    api.identity.passwords[headers["Authorization"].split()[1]] = "the-old-password"
    r = api.client.post(f"{ME}/password", json=wrong, headers=headers)
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "password_wrong"
    short = {"currentPassword": "the-old-password", "newPassword": "short"}
    assert api.client.post(f"{ME}/password", json=short, headers=headers).status_code == 422
    right = {"currentPassword": "the-old-password", "newPassword": "a-new-password-1"}
    assert api.client.post(f"{ME}/password", json=right, headers=headers).status_code == 204
    assert api.client.get(ME, headers=headers).json()["user"]["mustChangePassword"] is False


# Verifying a mobile number


def test_a_person_verifies_their_number_and_a_changed_number_needs_it_again(
    api, tenants, sms, migrated_db
):
    a = tenants["a"]
    user = a["users"]["auditor"]
    headers = api.as_user(a, "auditor")
    r = api.client.post(f"{ME}/mobile/code", headers=headers)
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "no_mobile"
    set_number(migrated_db, user["id"], verified=False)
    assert api.client.post(f"{ME}/mobile/code", headers=headers).status_code == 202
    assert sms.sent[-1]["phone"] == E164
    code = last_code(sms)
    wrong = "000000" if code != "000000" else "111111"
    r = api.client.post(f"{ME}/mobile/verify", json={"code": wrong}, headers=headers)
    assert r.status_code == 422
    with migrated_db.admin() as conn:
        attempts = conn.execute(
            "SELECT attempts FROM platform.mobile_codes WHERE user_id = %s", (user["id"],)
        ).fetchone()[0]
    assert attempts == 1  # the wrong answer was counted, not rolled back
    r = api.client.post(f"{ME}/mobile/verify", json={"code": code}, headers=headers)
    assert r.status_code == 204
    assert api.client.get(ME, headers=headers).json()["user"]["mobileVerified"] is True

    # An admin saving the same number keeps it verified; a new number needs verifying again.
    url = f"/api/platform/users/{user['id']}"
    admin = api.as_user(a, "admin")
    assert api.client.put(url, json=NUMBER, headers=admin).status_code == 200
    assert api.client.get(ME, headers=headers).json()["user"]["mobileVerified"] is True
    assert api.client.put(url, json={"phone": "98765 43211"}, headers=admin).status_code == 200
    assert api.client.get(ME, headers=headers).json()["user"]["mobileVerified"] is False


def test_one_number_signs_in_one_person_per_tenant(api, tenants, sms, migrated_db):
    a = tenants["a"]
    set_number(migrated_db, a["users"]["admin"]["id"], verified=True)
    set_number(migrated_db, a["users"]["auditor"]["id"], verified=False)
    headers = api.as_user(a, "auditor")
    api.client.post(f"{ME}/mobile/code", headers=headers)
    r = api.client.post(f"{ME}/mobile/verify", json={"code": last_code(sms)}, headers=headers)
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "mobile_in_use"


# Signing in with a code (AC-009-13)


def test_a_verified_mobile_gets_a_code_that_signs_in_once(api, tenants, sms, migrated_db):
    a = tenants["a"]
    user = a["users"]["auditor"]
    set_number(migrated_db, user["id"], verified=True)
    turn_on_mobile(api, a)
    methods = api.client.get(f"{SIGN_IN}/{a['code']}").json()
    assert methods == {"passwordSignIn": True, "mobileSignIn": True}

    assert ask(api, a).status_code == 202
    assert sms.sent[-1]["phone"] == E164
    code = last_code(sms)
    r = answer(api, a, code)
    assert r.status_code == 200, r.text
    tokens = r.json()
    assert tokens["accessToken"] == f"fake-access-{user['sub']}"
    assert tokens["refreshToken"] == ""
    assert "ga_session=" in r.headers["set-cookie"]
    proof = api.identity.proofs[-1]
    assert proof["email"] == "auditor.a@example.test"
    assert re.fullmatch(r"[0-9a-f]{32}", proof["proof"])
    # The code is used up.
    assert answer(api, a, code).status_code == 401


def test_five_wrong_answers_block_the_code(api, tenants, sms, migrated_db):
    a = tenants["a"]
    set_number(migrated_db, a["users"]["auditor"]["id"], verified=True)
    turn_on_mobile(api, a)
    ask(api, a)
    code = last_code(sms)
    wrong = "000000" if code != "000000" else "111111"
    for _ in range(5):
        r = answer(api, a, wrong)
        assert r.status_code == 401
        assert r.json()["error"]["code"] == "code_wrong"
    assert answer(api, a, code).status_code == 401


def test_a_number_gets_five_codes_an_hour(api, tenants, sms, migrated_db):
    a = tenants["a"]
    set_number(migrated_db, a["users"]["auditor"]["id"], verified=True)
    turn_on_mobile(api, a)
    for _ in range(5):
        assert ask(api, a).status_code == 202
    # The sixth answers like any other number and sends nothing (no account enumeration).
    assert ask(api, a).status_code == 202
    assert len(sms.sent) == 5


def test_an_unknown_or_unverified_number_answers_the_same_and_gets_nothing(
    api, tenants, sms, migrated_db
):
    a = tenants["a"]
    set_number(migrated_db, a["users"]["auditor"]["id"], verified=False)
    turn_on_mobile(api, a)
    assert ask(api, a).status_code == 202
    assert ask(api, a, {"mobileCountryCode": "+91", "phone": "91234 56789"}).status_code == 202
    assert sms.sent == []
    assert answer(api, a, "123456").status_code == 401


def test_a_tenant_with_mobile_off_does_not_offer_it(api, tenants, sms, migrated_db):
    a = tenants["a"]
    set_number(migrated_db, a["users"]["auditor"]["id"], verified=True)
    methods = api.client.get(f"{SIGN_IN}/{a['code']}").json()
    assert methods == {"passwordSignIn": True, "mobileSignIn": False}
    r = ask(api, a)
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "mobile_sign_in_off"
    assert sms.sent == []
    assert api.client.get(f"{SIGN_IN}/no-such-tenant").status_code == 404


def test_a_number_verified_in_one_tenant_does_not_sign_in_at_another(
    api, tenants, sms, migrated_db
):
    a, b = tenants["a"], tenants["b"]
    set_number(migrated_db, a["users"]["auditor"]["id"], verified=True)
    turn_on_mobile(api, a)
    turn_on_mobile(api, b)
    assert ask(api, b).status_code == 202
    assert sms.sent == []
    ask(api, a)
    assert answer(api, b, last_code(sms)).status_code == 401
    with migrated_db.app() as conn, conn.transaction():
        conn.execute(sql.SQL("SET LOCAL app.tenant_id = {}").format(sql.Literal(b["tenant_id"])))
        seen = conn.execute("SELECT count(*) FROM platform.mobile_codes").fetchone()[0]
    assert seen == 0


# What Cognito's triggers ask the platform


def test_triggers_read_the_rules_and_redeem_a_proof_once_in_its_tenant(
    api, tenants, sms, migrated_db, internal
):
    a, b = tenants["a"], tenants["b"]
    set_number(migrated_db, a["users"]["auditor"]["id"], verified=True)
    turn_on_mobile(api, a)

    def invoke(op, tenant, **args):
        body = internal.post("/invoke", json={"op": op, "tenant_id": tenant, "args": args})
        return body.json()

    assert invoke("sign_in_rules", a["tenant_id"])["result"] == {
        "passwordSignIn": True,
        "mobileSignIn": True,
    }
    assert invoke("sign_in_rules", b["tenant_id"])["result"]["mobileSignIn"] is False
    ask(api, a)
    assert answer(api, a, last_code(sms)).status_code == 200
    proof = api.identity.proofs[-1]["proof"]
    email = "auditor.a@example.test"
    assert invoke("redeem_sign_in_proof", b["tenant_id"], email=email, proof=proof)["result"] == {
        "right": False
    }
    assert invoke("redeem_sign_in_proof", a["tenant_id"], email=email, proof="0" * 32)[
        "result"
    ] == {"right": False}
    # One answer per proof: the wrong one above used it up.
    assert invoke("redeem_sign_in_proof", a["tenant_id"], email=email, proof=proof)["result"] == {
        "right": False
    }
    ask(api, a)
    assert answer(api, a, last_code(sms)).status_code == 200
    fresh = api.identity.proofs[-1]["proof"]
    assert invoke("redeem_sign_in_proof", a["tenant_id"], email=email, proof=fresh)["result"] == {
        "right": True
    }
    assert invoke("redeem_sign_in_proof", a["tenant_id"], email=email, proof=fresh)["result"] == {
        "right": False
    }


def test_a_mobile_code_alone_is_not_enough_where_a_second_step_is_asked_for(
    api, tenants, sms, migrated_db
):
    """FR-031-11: the person's own second step, or a rule that covers them."""
    a = tenants["a"]
    turn_on_mobile(api, a)
    user = a["users"]["auditor"]["id"]
    set_number(migrated_db, user, verified=True)
    for step, rule in (("now()", "nobody"), ("NULL", "everyone")):
        with migrated_db.admin() as conn:
            conn.execute(
                sql.SQL("UPDATE platform.users SET second_step_at = {} WHERE id = %s").format(
                    sql.SQL(step)
                ),
                (user,),
            )
            conn.execute(
                "UPDATE platform.governance_settings SET second_step_rule = %s"
                " WHERE tenant_id = %s",
                (rule, a["tenant_id"]),
            )
        assert ask(api, a).status_code == 202
        r = answer(api, a, last_code(sms))
        assert (r.status_code, r.json()["error"]["code"]) == (403, "second_step_password")
        assert "set-cookie" not in r.headers
