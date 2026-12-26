"""What the joining service asks of the platform (033 T1; FR-033-02, 07, 10, 11, 16 to 18;
AC-033-03, 06 to 08, 10, 13, 15, 16; ADR-007)."""

import asyncio
import uuid
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from getaudits_platform import internal_app
from getaudits_platform.identity import FakeIdentity, IdentityError
from getaudits_platform.internal_app import create_platform_internal_app
from getaudits_platform.joining import JoiningConfig
from getaudits_platform.settings import InternalSettings
from getaudits_platform.sign_up import SignUpConfig
from getaudits_shared.ids import new_id

PASSWORD = "Harbour-lamp-42"


@pytest.fixture(scope="module")
def world(seed_factory, migrated_db):
    """Two organisations; the first is GetAudits' own, and its Owner has a second step."""
    seeded = seed_factory()
    own, other = seeded["a"], seeded["b"]
    identity = FakeIdentity()
    with migrated_db.admin() as conn:
        code = conn.execute(
            "SELECT code FROM platform.tenants WHERE id = %s", (own["tenant_id"],)
        ).fetchone()[0]

        def user(tenant, kind):
            return conn.execute(
                "SELECT id FROM platform.users WHERE auth_subject = %s",
                (tenant["users"][kind]["sub"],),
            ).fetchone()[0]

        def role(tenant, name):
            return conn.execute(
                "SELECT id, licence_type FROM platform.roles WHERE tenant_id = %s AND name = %s",
                (tenant["tenant_id"], name),
            ).fetchone()

        roles = {
            n: role(other, n)
            for (n,) in conn.execute(
                "SELECT name FROM platform.roles WHERE tenant_id = %s AND status = 1",
                (other["tenant_id"],),
            ).fetchall()
        }
        people = {k: user(other, k) for k in ("owner", "admin", "auditor")}
        boss = user(own, "owner")
        conn.execute("UPDATE platform.users SET second_step_at = now() WHERE id = %s", (boss,))
    config = JoiningConfig(identity, SignUpConfig(per_hour=0, per_day=0), code)
    app = create_platform_internal_app(
        lambda: config, database_url=migrated_db.app_url, open_timeout=5
    )
    loop = {"loop_factory": asyncio.SelectorEventLoop}
    with TestClient(app, backend_options=loop, raise_server_exceptions=False) as client:
        yield SimpleNamespace(
            client=client,
            identity=identity,
            own=own["tenant_id"],
            other=other["tenant_id"],
            boss=boss,
            people=people,
            roles=roles,
            db=migrated_db,
        )


def call(w, op, tenant_id, **args):
    r = w.client.post("/invoke", json={"op": op, "tenant_id": tenant_id, "args": args})
    assert r.status_code == 200, r.text
    return r.json()


def refused(answer) -> str:
    assert answer["ok"] is False, answer
    return answer["error"]["code"]


def email() -> str:
    return f"j{uuid.uuid4().hex[:10]}@example.test"


def person(w, **extra) -> dict:
    role_id, tier = w.roles["Auditor"]
    return {
        "invitation_id": new_id(),
        "invited_by": w.people["admin"],
        "email": email(),
        "first_name": "Ines",
        "last_name": "Sousa",
        "role_id": role_id,
        "licence_type": tier,
        "password": PASSWORD,
        **extra,
    }


def rows(w, sql, *params):
    with w.db.admin() as conn:
        return conn.execute(sql, params).fetchall()


def users(w, address) -> int:
    return rows(w, "SELECT count(*) FROM platform.users WHERE email = %s", address)[0][0]


def test_joining_makes_one_person_with_the_password_they_chose(world):
    asked = person(world)
    made = call(world, "join_person", world.other, **asked)
    assert made["ok"], made
    assert made["result"]["email"] == asked["email"]
    assert world.identity.sign_in_passwords[asked["email"]] == PASSWORD
    assert asked["email"] not in world.identity.temporary
    found = rows(
        world,
        "SELECT u.tenant_id, r.name, u.auth_subject FROM platform.users u"
        " JOIN platform.user_roles ur ON ur.user_id = u.id JOIN platform.roles r"
        " ON r.id = ur.role_id WHERE u.email = %s",
        asked["email"],
    )
    assert found == [(world.other, "Auditor", world.identity.users[asked["email"]]["sub"])]
    logged = rows(
        world,
        "SELECT user_id, after::text FROM platform.activity_log WHERE entity_id = %s"
        " AND action = 'join'",
        made["result"]["user_id"],
    )
    assert [r[0] for r in logged] == [world.people["admin"]]
    assert PASSWORD not in logged[0][1]


def test_a_repeat_answers_the_same_and_makes_nobody_else(world):
    asked = person(world)
    with ThreadPoolExecutor(2) as pool:
        both = list(pool.map(lambda _: call(world, "join_person", world.other, **asked), range(2)))
    assert both[0]["ok"] and both[0] == both[1]
    assert users(world, asked["email"]) == 1


def test_a_failure_after_the_account_is_made_is_recovered(world, monkeypatch):
    asked = person(world)

    def fail(**_):
        raise IdentityError("identity_unavailable", "down")

    with monkeypatch.context() as m:
        m.setattr(world.identity, "set_password", fail)
        assert refused(call(world, "join_person", world.other, **asked)) == "identity_unavailable"
    assert asked["email"] in world.identity.users
    assert users(world, asked["email"]) == 0
    assert call(world, "join_person", world.other, **asked)["ok"]
    assert users(world, asked["email"]) == 1


def test_a_weak_password_or_an_address_in_use_makes_nobody(world):
    weak = person(world, password="short")
    assert refused(call(world, "join_person", world.other, **weak)) == "weak_password"
    assert users(world, weak["email"]) == 0
    assert call(world, "join_person", world.other, **{**weak, "password": PASSWORD})["ok"]

    elsewhere = person(world)
    world.identity.users[elsewhere["email"]] = {
        "sub": "someone",
        "enabled": True,
        "tenant_id": world.own,
    }
    assert refused(call(world, "join_person", world.other, **elsewhere)) == "email_in_use"


def test_the_inviters_access_is_checked_when_the_person_joins(world):
    assert (
        refused(
            call(
                world,
                "join_person",
                world.other,
                **person(world, invited_by=world.people["auditor"]),
            )
        )
        == "forbidden"
    )
    owner_role, tier = world.roles["Owner"]
    as_owner = person(world, role_id=owner_role, licence_type=tier)
    assert refused(call(world, "join_person", world.other, **as_owner)) == "role_not_assignable"
    assert refused(call(world, "join_person", world.other, **person(world, invited_by=world.boss)))
    with world.db.admin() as conn:
        conn.execute("UPDATE platform.users SET status = 2 WHERE id = %s", (world.people["admin"],))
    try:
        assert refused(call(world, "join_person", world.other, **person(world))) == "inviter_gone"
    finally:
        with world.db.admin() as conn:
            conn.execute(
                "UPDATE platform.users SET status = 1 WHERE id = %s", (world.people["admin"],)
            )


def test_the_last_licence_goes_to_one_person(world):
    first, second = person(world), person(world)
    tier = first["licence_type"]
    used = rows(
        world,
        "SELECT count(*) FROM platform.users WHERE tenant_id = %s AND licence_type = %s"
        " AND status IN (1, 3)",
        world.other,
        tier,
    )[0][0]
    with world.db.admin() as conn:
        before = conn.execute(
            "SELECT seats FROM platform.licence_seats WHERE tenant_id = %s AND licence_type = %s",
            (world.other, tier),
        ).fetchone()
        conn.execute(
            "INSERT INTO platform.licence_seats (tenant_id, licence_type, seats)"
            " VALUES (%s, %s, %s) ON CONFLICT (tenant_id, licence_type)"
            " DO UPDATE SET seats = excluded.seats",
            (world.other, tier, used + 1),
        )
    try:
        one = {"email": email(), "role_id": first["role_id"], "licence_type": tier}
        asked = {"user_id": world.people["admin"], "people": [one], "waiting": {tier: 1}}
        full = call(world, "may_invite", world.other, **asked)["result"]["people"]
        assert full[0]["code"] == "no_seats"

        with ThreadPoolExecutor(2) as pool:
            both = list(
                pool.map(lambda p: call(world, "join_person", world.other, **p), (first, second))
            )
        assert sorted(a["ok"] for a in both) == [False, True]
        assert refused(next(a for a in both if not a["ok"])) == "no_seats"
    finally:
        with world.db.admin() as conn:
            conn.execute(
                "UPDATE platform.licence_seats SET seats = %s WHERE tenant_id = %s"
                " AND licence_type = %s",
                (before[0] if before else None, world.other, tier),
            )


def test_someone_invited_the_old_way_chooses_a_password_and_stays_as_they_were(world):
    old = email()
    subject = world.identity.invite(
        email=old, first_name="Old", last_name="Way", tenant_id=world.other
    )
    user_id = new_id()
    with world.db.admin() as conn:
        conn.execute(
            "INSERT INTO platform.users (id, tenant_id, auth_subject, name, email, status,"
            " licence_type, tags) VALUES (%s, %s, %s, 'Old Way', %s, 3, 'LITE', '{North}')",
            (user_id, world.other, subject, old),
        )

    def may(user, who):
        asked = {"user_id": user, "people": [{"user_id": who}]}
        return call(world, "may_invite", world.other, **asked)["result"]["people"][0]

    known = may(world.people["admin"], user_id)
    assert (known["code"], known["email"], known["licence_type"]) == (None, old, "LITE")
    assert may(world.people["admin"], world.people["auditor"])["code"] == "already_joined"
    asked = person(world, email=old, user_id=user_id)
    made = call(world, "join_person", world.other, **asked)
    assert made["ok"] and made["result"]["user_id"] == user_id
    assert world.identity.sign_in_passwords[old] == PASSWORD
    kept = rows(world, "SELECT name, licence_type, tags FROM platform.users WHERE email = %s", old)
    assert kept == [("Old Way", "LITE", ["North"])]

    active = person(world, user_id=world.people["auditor"])
    assert refused(call(world, "join_person", world.other, **active)) == "already_joined"


def test_each_person_in_a_list_gets_their_own_reason(world):
    role_id, tier = world.roles["Auditor"]
    taken = rows(world, "SELECT email FROM platform.users WHERE id = %s", world.people["owner"])
    fine = email()

    def one(address, **extra):
        return {"email": address, "role_id": role_id, "licence_type": tier, **extra}

    answer = call(
        world,
        "may_invite",
        world.other,
        user_id=world.people["admin"],
        people=[
            one(fine),
            one(fine.upper()),
            one("not an address"),
            one(taken[0][0]),
            one(email(), role_id=new_id()),
            one(email(), location_ids=[new_id()]),
        ],
    )
    codes = [p["code"] for p in answer["result"]["people"]]
    assert codes == [
        None,
        "repeated",
        "invalid_email",
        "email_in_use",
        "invalid_role",
        "invalid_location",
    ]
    found = answer["result"]
    assert found["people"][0]["role_name"] == "Auditor"
    assert found["company"] and found["inviter"]["email"] and found["inviter"]["name"]
    nobody = call(
        world, "may_invite", world.other, user_id=world.people["auditor"], people=[one(email())]
    )
    assert refused(nobody) == "forbidden"


def company(world, **extra) -> dict:
    return {
        "invitation_id": new_id(),
        "new_tenant_id": new_id(),
        "company_name": f"Saffron {uuid.uuid4().hex[:6]}",
        "first_name": "Asha",
        "last_name": "Rao",
        "email": email(),
        "trial_days": 30,
        "password": PASSWORD,
        **extra,
    }


def test_a_company_starts_when_its_owner_joins(world):
    asked = company(world)
    tenant = asked["new_tenant_id"]
    made = call(world, "join_company", tenant, **asked)
    assert made["ok"], made
    assert call(world, "join_company", tenant, **asked) == made
    found = rows(
        world,
        "SELECT t.name, u.is_owner, round(extract(epoch FROM p.expires_at - now()) / 86400)::int"
        " FROM platform.tenants t JOIN platform.users u ON u.tenant_id = t.id"
        " JOIN platform.tenant_plans p ON p.tenant_id = t.id WHERE t.id = %s",
        tenant,
    )
    assert found == [(asked["company_name"], True, 30)]
    assert world.identity.sign_in_passwords[asked["email"]] == PASSWORD

    again = company(world, email=asked["email"])
    assert refused(call(world, "join_company", again["new_tenant_id"], **again)) == "email_in_use"


def test_a_company_whose_owners_password_is_refused_is_not_kept(world):
    asked = company(world, password="short")
    tenant = asked["new_tenant_id"]
    assert refused(call(world, "join_company", tenant, **asked)) == "weak_password"
    assert rows(world, "SELECT 1 FROM platform.tenants WHERE id = %s", tenant) == []
    assert call(world, "join_company", tenant, **{**asked, "password": PASSWORD})["ok"]


def test_staff_may_invite_only_what_their_role_allows(world):
    def ask(user_id=world.boss, tenant=world.own, **args):
        return call(world, "staff_invite", tenant, user_id=user_id, **args)

    assert ask()["result"]["role"] == "product_owner"
    assert ask(kind="company", trial_days=30)["ok"]
    assert ask(kind="company", trial_days=30, note="Invited: a@example.com")["ok"]
    noted = "SELECT count(*) FROM platform.staff_log WHERE detail = 'Invited: a@example.com'"
    assert rows(world, noted) == [(1,)]
    assert refused(ask(kind="company", trial_days=61, note="No")) == "trial_length"
    assert refused(ask(kind="staff", role="boss")) == "invalid_role"
    assert refused(ask(world.people["owner"], world.other)) == "not_found"

    colleague = {
        "invitation_id": new_id(),
        "invited_by": world.boss,
        "email": email(),
        "first_name": "Leo",
        "last_name": "Park",
        "role": "support",
        "password": PASSWORD,
    }
    joined = call(world, "join_staff", world.own, **colleague)
    assert joined["ok"], joined
    assert call(world, "join_staff", world.own, **colleague) == joined
    leo = joined["result"]["user_id"]
    with world.db.admin() as conn:
        conn.execute("UPDATE platform.users SET status = 1 WHERE id = %s", (leo,))
    assert refused(ask(leo)) == "second_step_needed"
    with world.db.admin() as conn:
        conn.execute("UPDATE platform.users SET second_step_at = now() WHERE id = %s", (leo,))
    assert ask(leo, kind="company", trial_days=14)["ok"]
    assert refused(ask(leo, kind="company", trial_days=30)) == "trial_length"
    assert refused(ask(leo, kind="staff", role="support")) == "forbidden"
    more = {**colleague, "invitation_id": new_id(), "email": email(), "invited_by": leo}
    assert refused(call(world, "join_staff", world.own, **more)) == "forbidden"


def test_the_internal_app_needs_only_the_settings_its_function_has(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The internal function reads no tokens, so it is given no issuer, client or key address."""
    for name in ("REGION", "COGNITO_ISSUER", "COGNITO_CLIENT_ID", "JWKS_URL"):
        monkeypatch.delenv(f"GETAUDITS_{name}", raising=False)
    monkeypatch.setenv("GETAUDITS_DATABASE_URL", "postgresql://unused")
    monkeypatch.setenv("GETAUDITS_IDENTITY", "fake")
    monkeypatch.setenv("GETAUDITS_STAFF_TENANT", "OWN")
    monkeypatch.setenv("AWS_REGION", "test-region")
    internal_app._joining_config.cache_clear()
    try:
        assert internal_app._joining_config().staff_tenant == "OWN"
    finally:
        internal_app._joining_config.cache_clear()
    assert InternalSettings().region == "test-region"
