"""GetAudits' own email and password sign-in (013 T9; FR-013-06, 07; AC-013-05, 06).

The routes run against FakeIdentity; Cognito's admin password flow and its pre-authentication
trigger are mocked in test_identity_password.py and tested in
deploy/lambdas/tests/test_sign_in_triggers.py.
"""

import uuid

import pytest

SIGN_IN = "/api/platform/sign-in/password"


@pytest.fixture
def person(api):
    email = f"p{uuid.uuid4().hex[:8]}@example.test"
    api.identity.users[email] = {"sub": f"sub-{email}", "enabled": True, "tenant_id": "t"}
    api.identity.sign_in_passwords[email] = "Right-password-1"
    yield email
    for store in (api.identity.users, api.identity.sign_in_passwords, api.identity.blocked):
        store.pop(email, None)
    api.identity.temporary.discard(email)


def test_the_right_password_returns_tokens(api, person):
    r = api.client.post(SIGN_IN, json={"email": person.upper(), "password": "Right-password-1"})
    assert r.status_code == 200, r.text
    tokens = r.json()["tokens"]
    assert tokens["accessToken"] == f"fake-access-sub-{person}"
    assert {"idToken", "expiresIn"} <= set(tokens)
    assert "newPasswordSession" not in r.json()


def test_a_wrong_password_and_an_unknown_email_answer_the_same(api, person):
    wrong = api.client.post(SIGN_IN, json={"email": person, "password": "nope"})
    unknown = api.client.post(
        SIGN_IN, json={"email": "nobody@example.test", "password": "Right-password-1"}
    )
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json()["error"]["code"] == unknown.json()["error"]["code"] == "sign_in_wrong"
    assert wrong.json()["error"]["message"] == unknown.json()["error"]["message"]


def test_a_temporary_password_asks_for_a_new_one_then_signs_in(api, person):
    api.identity.temporary.add(person)
    r = api.client.post(SIGN_IN, json={"email": person, "password": "Right-password-1"})
    assert r.status_code == 200, r.text
    session = r.json()["newPasswordSession"]
    assert "tokens" not in r.json()

    weak = api.client.post(
        f"{SIGN_IN}/new", json={"email": person, "session": session, "newPassword": "short"}
    )
    assert weak.status_code == 422
    assert weak.json()["error"]["code"] == "password_weak"

    done = api.client.post(
        f"{SIGN_IN}/new",
        json={"email": person, "session": session, "newPassword": "A-new-password-2"},
    )
    assert done.status_code == 200, done.text
    assert done.json()["accessToken"] == f"fake-access-sub-{person}"
    again = api.client.post(SIGN_IN, json={"email": person, "password": "A-new-password-2"})
    assert "tokens" in again.json()


def test_an_expired_session_is_refused(api, person):
    api.identity.temporary.add(person)
    r = api.client.post(
        f"{SIGN_IN}/new",
        json={"email": person, "session": "made-up", "newPassword": "A-new-password-2"},
    )
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "sign_in_expired"


def test_the_organisation_rules_refusal_is_shown_in_its_own_words(api, person):
    api.identity.blocked[person] = "This organisation signs in by mobile number."
    r = api.client.post(SIGN_IN, json={"email": person, "password": "Right-password-1"})
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "sign_in_blocked"
    assert r.json()["error"]["message"] == "This organisation signs in by mobile number."


def test_bad_input_is_refused_before_cognito(api):
    r = api.client.post(SIGN_IN, json={"email": "not-an-email", "password": "x"})
    assert r.status_code == 422


# A page refresh keeps the person signed in: the refresh token travels only in a cookie.
REFRESH = "/api/platform/sign-in/refresh"
END = "/api/platform/sign-in/end"


def _signed_in(api, person):
    r = api.client.post(SIGN_IN, json={"email": person, "password": "Right-password-1"})
    assert r.status_code == 200, r.text
    header = r.headers["set-cookie"]
    api.client.cookies.clear()
    return header, header.split(";", 1)[0]


def test_sign_in_sets_a_cookie_scripts_and_other_sites_cannot_use(api, person):
    header, _ = _signed_in(api, person)
    assert header.startswith("ga_session=")
    for part in ("HttpOnly", "Secure", "SameSite=strict", "Path=/api/platform/sign-in"):
        assert part in header
    assert "Max-Age" not in header and "expires" not in header.lower()


def test_the_sign_in_answer_never_holds_the_refresh_token(api, person):
    r = api.client.post(SIGN_IN, json={"email": person, "password": "Right-password-1"})
    held = r.headers["set-cookie"].split(";", 1)[0].removeprefix("ga_session=")
    assert held and held not in r.text
    assert r.json()["tokens"]["refreshToken"] == ""
    assert r.headers["cache-control"] == "no-store"
    api.client.cookies.clear()


def test_the_cookie_gets_new_tokens_without_showing_the_refresh_token(api, person):
    _, cookie = _signed_in(api, person)
    r = api.client.post(REFRESH, headers={"Cookie": cookie})
    assert r.status_code == 200, r.text
    assert r.json() == {
        "idToken": f"fake-id-sub-{person}",
        "accessToken": f"fake-access-sub-{person}",
        "expiresIn": 3600,
    }
    assert r.headers["cache-control"] == "no-store"


def test_no_cookie_a_wrong_one_and_a_disabled_account_are_signed_out(api, person):
    _, cookie = _signed_in(api, person)
    api.identity.users[person]["enabled"] = False
    for headers in ({}, {"Cookie": "ga_session=made-up"}, {"Cookie": cookie}):
        r = api.client.post(REFRESH, headers=headers)
        assert r.status_code == 401
        assert r.json()["error"]["code"] == "signed_out"


def test_signing_out_ends_the_session_and_removes_the_cookie(api, person):
    _, cookie = _signed_in(api, person)
    r = api.client.post(END, headers={"Cookie": cookie})
    assert r.status_code == 204
    assert 'ga_session=""' in r.headers["set-cookie"] and "Max-Age=0" in r.headers["set-cookie"]
    assert api.client.post(REFRESH, headers={"Cookie": cookie}).status_code == 401
    assert api.client.post(END).status_code == 204
