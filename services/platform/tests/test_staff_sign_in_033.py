"""Staff sign-in (feature 033 T7; FR-033-12, 13; AC-033-11)."""

import uuid

import pytest

API = "/api/platform"
PASSWORD = "Right-password-1"


@pytest.fixture(scope="module")
def world(api, seed_factory, migrated_db):
    """`ours` is GetAudits' own organisation; its Owner is staff and its auditor is not."""
    ours, customer = seed_factory()["a"], seed_factory()["b"]
    app = api.client.app
    with migrated_db.admin() as conn:
        code = conn.execute(
            "SELECT code FROM platform.tenants WHERE id = %s", (ours["tenant_id"],)
        ).fetchone()[0]
    saved, app.state.staff_tenant = app.state.staff_tenant, code
    yield {"ours": ours, "customer": customer}
    app.state.staff_tenant = saved


@pytest.fixture(autouse=True)
def fresh(migrated_db, world):
    with migrated_db.admin() as conn:
        conn.execute("DELETE FROM platform.sign_in_failures")
        conn.execute(
            "UPDATE platform.users SET second_step_at = NULL WHERE tenant_id = %s",
            (world["ours"]["tenant_id"],),
        )


@pytest.fixture
def account(api, migrated_db):
    """Someone's email, with a password at the fake sign-in service."""

    def make(tenant, kind):
        user = tenant["users"][kind]
        with migrated_db.admin() as conn:
            email = conn.execute(
                "SELECT email FROM platform.users WHERE id = %s", (user["id"],)
            ).fetchone()[0]
        api.identity.users[email] = {
            "sub": user["sub"],
            "enabled": True,
            "tenant_id": tenant["tenant_id"],
        }
        api.identity.sign_in_passwords[email] = PASSWORD
        # The seeded emails repeat, so another test may have left a second step on this one.
        api.identity.second_steps.pop(email, None)
        api.identity.temporary.discard(email)
        return email

    return make


def sign_in(api, email, password=PASSWORD, **more):
    body = {"email": email, "password": password, **more}
    return api.client.post(f"{API}/sign-in/password", json=body)


def second_step(db, tenant, kind="owner"):
    with db.admin() as conn:
        conn.execute(
            "UPDATE platform.users SET second_step_at = now() WHERE id = %s",
            (tenant["users"][kind]["id"],),
        )


def test_someone_who_is_not_staff_gets_the_wrong_password_answer(api, world, account):
    """FR-033-13: the same words, status and headers, and no session."""
    staff = account(world["ours"], "owner")
    assert sign_in(api, staff, staff=True).json()["tokens"]["accessToken"]
    wrong = sign_in(api, staff, "Wrong-password-1", staff=True)
    assert (wrong.status_code, wrong.json()["error"]["code"]) == (401, "sign_in_wrong")
    others = [
        account(world["ours"], "auditor"),
        account(world["customer"], "owner"),
        "nobody@example.test",
    ]
    for email in others:
        r = sign_in(api, email, staff=True)
        error, expected = r.json()["error"], wrong.json()["error"]
        assert (r.status_code, error["code"], error["message"]) == (
            401,
            expected["code"],
            expected["message"],
        )
        assert "set-cookie" not in r.headers
    # The ordinary page still lets them in.
    assert sign_in(api, others[1]).status_code == 200


def test_staff_need_a_second_step_whatever_governance_says(api, world, migrated_db):
    """AC-033-11: the rule here is "nobody", which is where every organisation starts."""
    owner = api.as_user(world["ours"], "owner")
    # The Owner becomes staff on the first request, so this one already asks.
    for _ in range(2):
        me = api.client.get(f"{API}/me", headers=owner).json()["user"]
        assert (me["secondStepRequired"], me["secondStepOn"]) == (True, False)
    for path in ("staff/overview", "staff/customers", "staff/team", "users"):
        r = api.client.get(f"{API}/{path}", headers=owner)
        assert (r.status_code, r.json()["error"]["code"]) == (403, "second_step_needed"), path
    second_step(migrated_db, world["ours"])
    assert api.client.get(f"{API}/staff/team", headers=owner).status_code == 200
    # Nobody else is asked.
    customer = api.as_user(world["customer"], "owner")
    me = api.client.get(f"{API}/me", headers=customer).json()["user"]
    assert me["secondStepRequired"] is False


def test_a_staff_session_lasts_twelve_hours(api, world, migrated_db):
    for tenant, hours, status in (
        (world["ours"], 11, 200),
        (world["ours"], 13, 401),
        (world["customer"], 13, 200),
    ):
        second_step(migrated_db, tenant)
        session = str(uuid.uuid4())
        token = api.issuer.mint(
            tenant["users"]["owner"]["sub"], tenant["tenant_id"], origin_jti=session
        )
        headers = {"Authorization": f"Bearer {token}"}
        assert api.client.get(f"{API}/me", headers=headers).status_code == 200
        with migrated_db.admin() as conn:
            conn.execute(
                "UPDATE platform.user_sessions SET started_at = now() - make_interval(hours => %s)"
                " WHERE origin_jti = %s",
                (hours, session),
            )
        assert api.client.get(f"{API}/me", headers=headers).status_code == status


def test_staff_are_signed_out_after_thirty_minutes_at_most(api, world, migrated_db):
    """Governance can make it shorter, never longer."""
    second_step(migrated_db, world["ours"])
    rule = {"passwordSignIn": True, "mobileSignIn": False, "passwordExpiryDays": 0}
    for tenant, chosen, expected in (
        (world["ours"], 240, 30),
        (world["ours"], 5, 5),
        (world["customer"], 240, 240),
    ):
        headers = api.as_user(tenant, "owner")
        body = {**rule, "sessionIdleMinutes": chosen}
        r = api.client.put(f"{API}/governance/sign-in", headers=headers, json=body)
        assert r.status_code == 200, r.text
        me = api.client.get(f"{API}/me", headers=headers).json()
        assert me["governance"]["sessionIdleMinutes"] == expected
