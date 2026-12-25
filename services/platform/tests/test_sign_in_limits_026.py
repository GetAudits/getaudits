"""One address may not guess passwords for many people (026 T2; AC-026-06, 07)."""

import uuid

import psycopg
import pytest
from getaudits_platform.sign_in_limits import SignInLimits

SIGN_IN = "/api/platform/sign-in/password"


def _from(address: str) -> dict:
    return {"X-GetAudits-Visitor": address}


@pytest.fixture
def limits(api):
    state = api.client.app.state
    before = state.sign_in_limits
    state.sign_in_limits = SignInLimits(password=3, code=2, address=2)
    yield state
    state.sign_in_limits = before


@pytest.fixture
def person(api):
    email = f"l{uuid.uuid4().hex[:8]}@example.test"
    api.identity.users[email] = {"sub": f"sub-{email}", "enabled": True, "tenant_id": "t"}
    api.identity.sign_in_passwords[email] = "Right-password-1"
    yield email
    api.identity.users.pop(email, None)
    api.identity.sign_in_passwords.pop(email, None)


def _try(api, email: str, password: str, address: str):
    return api.client.post(
        SIGN_IN, json={"email": email, "password": password}, headers=_from(address)
    )


def test_wrong_passwords_for_many_people_stop_the_address(api, limits, person):
    address = f"a-{uuid.uuid4().hex}"
    tries = [_try(api, f"u{n}@example.test", "Summer2026", address) for n in range(3)]
    assert [r.status_code for r in tries] == [401, 401, 401]
    # Even the right password waits now, so a guesser learns nothing more.
    stopped = _try(api, person, "Right-password-1", address)
    assert stopped.status_code == 429
    assert stopped.json()["error"]["code"] == "sign_in_busy"
    # Everyone else goes on as usual.
    assert _try(api, person, "Right-password-1", f"b-{uuid.uuid4().hex}").status_code == 200


def test_signing_in_correctly_is_never_counted(api, limits, person):
    address = f"office-{uuid.uuid4().hex}"
    assert {_try(api, person, "Right-password-1", address).status_code for _ in range(6)} == {200}


def test_the_count_ends_with_its_window(api, limits, person, migrated_db):
    address = f"c-{uuid.uuid4().hex}"
    for _ in range(3):
        _try(api, person, "wrong", address)
    assert _try(api, person, "Right-password-1", address).status_code == 429
    with migrated_db.admin() as conn:
        conn.execute("UPDATE platform.sign_in_failures SET since = since - interval '16 minutes'")
    assert _try(api, person, "wrong", address).status_code == 401
    assert _try(api, person, "Right-password-1", address).status_code == 200


def test_looking_for_organisation_codes_is_limited(api, limits):
    address = f"d-{uuid.uuid4().hex}"
    got = [
        api.client.get(f"/api/platform/sign-in/NOPE{n}", headers=_from(address)).status_code
        for n in range(3)
    ]
    assert got == [404, 404, 429]


def test_the_service_can_add_to_a_count_but_not_read_the_table(migrated_db):
    with migrated_db.app() as conn:
        key = uuid.uuid4().hex * 2
        add = "SELECT platform.sign_in_failures_add('password', %s, %s, 900)"
        assert conn.execute(add, (key, 0)).fetchone()[0] == 0
        assert conn.execute(add, (key, 1)).fetchone()[0] == 1
        assert conn.execute(add, (key, 1)).fetchone()[0] == 2
        for statement in (
            "SELECT * FROM platform.sign_in_failures",
            "UPDATE platform.sign_in_failures SET failures = 0",
            "DELETE FROM platform.sign_in_failures",
        ):
            with pytest.raises(psycopg.errors.InsufficientPrivilege), conn.transaction():
                conn.execute(statement)
