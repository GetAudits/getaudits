"""A second step at sign-in (feature 031 T3; FR-031-07 to 14; AC-031-04 to 07)."""

import time
import uuid

import pytest
from botocore.exceptions import ClientError
from getaudits_platform.identity import (
    CognitoIdentity,
    IdentityError,
    SecondStepChallenge,
    totp,
)
from getaudits_platform.sms import FakeSms

API = "/api/platform"
PASSWORD = "Right-password-1"
RULE = {"passwordSignIn": True, "mobileSignIn": False, "passwordExpiryDays": 0}


class Outbox:
    def __init__(self):
        self.sent = []

    def send(self, email):
        self.sent.append(email)


@pytest.fixture
def two(seed_factory):
    return list(seed_factory().values())


@pytest.fixture
def tenant(two):
    return two[0]


@pytest.fixture
def person(api, tenant, migrated_db):
    """Headers of a signed-in person who also has a password at the fake sign-in service."""

    def make(kind, where=None):
        where = where or tenant
        user = where["users"][kind]
        with migrated_db.admin() as conn:
            email = conn.execute(
                "SELECT email FROM platform.users WHERE id = %s", (user["id"],)
            ).fetchone()[0]
        api.identity.users[email] = {
            "sub": user["sub"],
            "enabled": True,
            "tenant_id": where["tenant_id"],
        }
        api.identity.sign_in_passwords[email] = PASSWORD
        token = api.issuer.mint(user["sub"], where["tenant_id"], origin_jti=str(uuid.uuid4()))
        return {"id": user["id"], "email": email, "h": {"Authorization": f"Bearer {token}"}}

    return make


@pytest.fixture(autouse=True)
def fresh_limits(migrated_db):
    with migrated_db.admin() as conn:
        conn.execute("DELETE FROM platform.sign_in_failures")


def code_of(response):
    return response.json()["error"]["code"]


def set_up(api, who):
    r = api.client.post(f"{API}/me/second-step/begin", headers=who["h"])
    assert r.status_code == 200, r.text
    key = r.json()["key"]
    r = api.client.post(
        f"{API}/me/second-step/confirm", headers=who["h"], json={"code": totp(key, time.time())}
    )
    assert r.status_code == 204, r.text
    return key


def rule(api, who, value, **more):
    body = {**RULE, "secondStepRule": value, **more}
    return api.client.put(f"{API}/governance/sign-in", headers=who["h"], json=body)


def test_the_codes_are_the_standard_ones():
    # RFC 6238, appendix B, SHA-1, last six digits.
    key = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"
    assert totp(key, 59) == "287082" and totp(key, 1111111109) == "081804"


def test_setting_up_starts_only_after_a_right_code(api, person, migrated_db):
    who, other_device = person("auditor"), person("auditor")
    assert api.client.get(f"{API}/me", headers=other_device["h"]).status_code == 200
    r = api.client.post(f"{API}/me/second-step/begin", headers=who["h"])
    key = r.json()["key"]
    assert r.headers["cache-control"] == "no-store"
    assert r.json()["uri"].startswith("otpauth://totp/GetAudits:") and key in r.json()["uri"]
    right = totp(key, time.time())
    wrong = f"{(int(right) + 1) % 1_000_000:06d}"
    r = api.client.post(f"{API}/me/second-step/confirm", headers=who["h"], json={"code": wrong})
    assert (r.status_code, code_of(r)) == (422, "code_wrong")
    me = api.client.get(f"{API}/me", headers=who["h"]).json()["user"]
    assert me["secondStepOn"] is False
    r = api.client.post(f"{API}/me/second-step/confirm", headers=who["h"], json={"code": right})
    assert r.status_code == 204
    assert api.client.get(f"{API}/me", headers=who["h"]).json()["user"]["secondStepOn"] is True
    # A session that began without the code ends; this one goes on.
    assert api.client.get(f"{API}/me", headers=other_device["h"]).status_code == 401
    again = api.client.post(f"{API}/me/second-step/begin", headers=who["h"])
    assert (again.status_code, code_of(again)) == (409, "second_step_on")
    with migrated_db.admin() as conn:
        rows = conn.execute(
            "SELECT action, coalesce(before::text, '') || coalesce(after::text, '')"
            " FROM platform.activity_log WHERE entity_id = %s",
            (who["id"],),
        ).fetchall()
    assert "turn_on_second_step" in {r[0] for r in rows}
    assert not any(key in r[1] or right in r[1] for r in rows)


def test_a_right_password_gives_no_token_until_the_code_is_right(api, person):
    who = person("auditor")
    key = set_up(api, who)
    asked = api.client.post(
        f"{API}/sign-in/password", json={"email": who["email"], "password": PASSWORD}
    )
    assert asked.status_code == 200 and set(asked.json()) == {"secondStepSession"}
    assert "set-cookie" not in asked.headers
    body = {"email": who["email"], "session": asked.json()["secondStepSession"]}
    right = totp(key, time.time())
    wrong = f"{(int(right) + 1) % 1_000_000:06d}"
    r = api.client.post(f"{API}/sign-in/password/code", json={**body, "code": wrong})
    assert (r.status_code, code_of(r)) == (401, "code_wrong")
    r = api.client.post(f"{API}/sign-in/password/code", json={**body, "code": right})
    assert r.status_code == 200 and r.json()["accessToken"]
    assert "ga_session" in r.headers["set-cookie"]
    # The sign-in is used up.
    r = api.client.post(f"{API}/sign-in/password/code", json={**body, "code": right})
    assert (r.status_code, code_of(r)) == (401, "sign_in_expired")


def test_wrong_codes_run_into_the_address_limit(api, person):
    who = person("auditor")
    set_up(api, who)
    body = {"email": who["email"], "session": "made-up", "code": "000000"}
    for _ in range(20):
        assert api.client.post(f"{API}/sign-in/password/code", json=body).status_code == 401
    r = api.client.post(f"{API}/sign-in/password/code", json=body)
    assert (r.status_code, code_of(r)) == (429, "sign_in_busy")


def test_an_owner_sets_up_their_own_before_asking_others(api, person):
    owner = person("owner")
    r = rule(api, owner, "admins")
    assert (r.status_code, code_of(r)) == (409, "second_step_first")
    set_up(api, owner)
    r = rule(api, owner, "admins")
    assert r.status_code == 200 and r.json()["secondStepRule"] == "admins"
    # An older page leaves the rule out: the saved choice stays.
    r = api.client.put(f"{API}/governance/sign-in", headers=owner["h"], json=RULE)
    assert r.json()["secondStepRule"] == "admins"
    assert rule(api, person("admin"), "nobody").status_code == 403


def test_someone_the_rule_covers_can_do_nothing_else_until_they_set_it_up(api, person):
    owner, admin, auditor = person("owner"), person("admin"), person("auditor")
    set_up(api, owner)
    rule(api, owner, "admins")
    me = api.client.get(f"{API}/me", headers=admin["h"])
    assert me.status_code == 200 and me.json()["user"]["secondStepRequired"] is True
    for path in ("users", "me/sessions", "governance", "me/access-grant?service=audits"):
        r = api.client.get(f"{API}/{path}", headers=admin["h"])
        assert (path, r.status_code, code_of(r)) == (path, 403, "second_step_needed")
    # The rule for administrators leaves everyone else alone.
    grant = f"{API}/me/access-grant?service=audits"
    assert api.client.get(grant, headers=auditor["h"]).status_code == 200
    set_up(api, admin)
    assert api.client.get(f"{API}/users", headers=admin["h"]).status_code == 200
    rule(api, owner, "everyone")
    assert api.client.get(grant, headers=auditor["h"]).status_code == 403


def test_turning_off_takes_the_password_and_a_code_and_not_where_it_is_asked_for(api, person):
    owner, auditor = person("owner"), person("auditor")
    key = set_up(api, auditor)
    off = lambda who, **b: api.client.post(  # noqa: E731
        f"{API}/me/second-step/off", headers=who["h"], json=b
    )
    right = totp(key, time.time())
    r = off(auditor, password="nope", code=right)
    assert (r.status_code, code_of(r)) == (422, "password_wrong")
    r = off(auditor, password=PASSWORD, code=f"{(int(right) + 1) % 1_000_000:06d}")
    assert (r.status_code, code_of(r)) == (422, "code_wrong")
    set_up(api, owner)
    rule(api, owner, "everyone")
    r = off(auditor, password=PASSWORD, code=right)
    assert (r.status_code, code_of(r)) == (409, "second_step_required")
    rule(api, owner, "nobody")
    assert off(auditor, password=PASSWORD, code=totp(key, time.time())).status_code == 204
    signed = api.client.post(
        f"{API}/sign-in/password", json={"email": auditor["email"], "password": PASSWORD}
    )
    assert "tokens" in signed.json()


def test_a_lost_phone_is_reset_by_someone_who_may_edit_people(api, person, migrated_db):
    owner, admin, auditor = person("owner"), person("admin"), person("auditor")
    set_up(api, owner), set_up(api, auditor)
    outbox, app = Outbox(), api.client.app
    before, app.state.mail = app.state.mail, outbox
    try:
        reset = lambda who, whom: api.client.post(  # noqa: E731
            f"{API}/users/{whom['id']}/second-step/reset", headers=who["h"]
        )
        r = reset(admin, owner)
        assert (r.status_code, code_of(r)) == (403, "owner_only")
        assert reset(auditor, admin).status_code == 403
        r = reset(owner, owner)
        assert (r.status_code, code_of(r)) == (409, "own_second_step")
        listed = api.client.get(f"{API}/users/{auditor['id']}", headers=admin["h"]).json()
        assert listed["secondStepOn"] is True
        assert reset(admin, auditor).status_code == 204
        assert (reset(admin, auditor).status_code, len(outbox.sent)) == (409, 1)
    finally:
        app.state.mail = before
    assert outbox.sent[0].to == auditor["email"] and "/account" in outbox.sent[0].text
    assert api.client.get(f"{API}/me", headers=auditor["h"]).status_code == 401
    signed = api.client.post(
        f"{API}/sign-in/password", json={"email": auditor["email"], "password": PASSWORD}
    )
    assert "tokens" in signed.json()
    with migrated_db.admin() as conn:
        assert conn.execute(
            "SELECT count(*) FROM platform.activity_log WHERE entity_id = %s"
            " AND action = 'reset_second_step' AND user_id = %s",
            (auditor["id"], admin["id"]),
        ).fetchone() == (1,)


def test_another_tenant_cannot_reset_anyone(api, person, two):
    here, there = person("auditor"), person("owner", two[1])
    set_up(api, here)
    r = api.client.post(f"{API}/users/{here['id']}/second-step/reset", headers=there["h"])
    assert r.status_code == 404
    assert api.client.get(f"{API}/me", headers=here["h"]).json()["user"]["secondStepOn"] is True


def test_no_setting_leaves_people_unable_to_sign_in(api, person):
    owner, app = person("owner"), api.client.app
    before, app.state.sms = app.state.sms, FakeSms()
    try:
        set_up(api, owner)
        r = rule(api, owner, "admins", passwordSignIn=False, mobileSignIn=True)
        assert (r.status_code, code_of(r)) == (409, "second_step_needs_password")
        r = rule(api, owner, "nobody", passwordSignIn=False, mobileSignIn=True)
        assert (r.status_code, code_of(r)) == (409, "second_step_in_use")
    finally:
        app.state.sms = before


def test_a_key_is_no_use_once_password_sign_in_is_off(api, person):
    owner, app = person("owner"), api.client.app
    before, app.state.sms = app.state.sms, FakeSms()
    try:
        key = api.client.post(f"{API}/me/second-step/begin", headers=owner["h"]).json()["key"]
        r = rule(api, owner, "nobody", passwordSignIn=False, mobileSignIn=True)
        assert r.status_code == 200, r.text
        r = api.client.post(
            f"{API}/me/second-step/confirm",
            headers=owner["h"],
            json={"code": totp(key, time.time())},
        )
        assert (r.status_code, code_of(r)) == (409, "password_sign_in_off")
        me = api.client.get(f"{API}/me", headers=owner["h"]).json()
        assert me["user"]["secondStepOn"] is False
    finally:
        app.state.sms = before


class Client:
    """Cognito's answers by operation; an exception name raises it."""

    def __init__(self, **answers):
        self.calls, self.answers = [], answers

    def __getattr__(self, name):
        def call(**params):
            self.calls.append((name, params))
            answer = self.answers.get(name, {})
            if isinstance(answer, str):
                raise ClientError({"Error": {"Code": answer}}, name)
            return answer

        return call


def test_cognito_is_asked_for_the_code_and_the_preference():
    client = Client(
        admin_initiate_auth={"ChallengeName": "SOFTWARE_TOKEN_MFA", "Session": "s"},
        associate_software_token={"SecretCode": "KEY"},
        verify_software_token={"Status": "SUCCESS"},
        admin_respond_to_auth_challenge={
            "AuthenticationResult": {
                "IdToken": "i",
                "AccessToken": "a",
                "RefreshToken": "r",
                "ExpiresIn": 60,
            }
        },
        admin_delete_software_token="ResourceNotFoundException",
    )
    pool = CognitoIdentity(client, "pool")
    assert pool.sign_in_with_password(
        email="a@example.test", password="p", client_id="web"
    ) == SecondStepChallenge(session="s")
    assert pool.begin_second_step(email="a@example.test", access_token="t") == "KEY"
    pool.confirm_second_step(email="a@example.test", access_token="t", code="123456")
    assert client.calls[-1] == (
        "admin_set_user_mfa_preference",
        {
            "UserPoolId": "pool",
            "Username": "a@example.test",
            "SoftwareTokenMfaSettings": {"Enabled": True, "PreferredMfa": True},
        },
    )
    tokens = pool.answer_second_step(
        email="a@example.test", session="s", code="123456", client_id="web"
    )
    assert tokens.access_token == "a"
    assert client.calls[-1][1]["ChallengeResponses"] == {
        "USERNAME": "a@example.test",
        "SOFTWARE_TOKEN_MFA_CODE": "123456",
    }
    pool.remove_second_step(email="a@example.test")
    assert client.calls[-2][1]["SoftwareTokenMfaSettings"]["Enabled"] is False


@pytest.mark.parametrize("error", ["EnableSoftwareTokenMFAException", "CodeMismatchException"])
def test_a_wrong_first_code_changes_nothing_at_cognito(error):
    client = Client(verify_software_token=error)
    with pytest.raises(IdentityError) as refused:
        CognitoIdentity(client, "pool").confirm_second_step(
            email="a@example.test", access_token="t", code="000000"
        )
    assert refused.value.code == "identity_code_wrong" and len(client.calls) == 1
