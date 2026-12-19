"""Schedules access (004 T2; FR-004-04, FR-004-29; plan A6, A7).

The schedules grant carries company and location scope, and `GET /users/responsible` lists,
per location, the active users responsible for it whose schedules access covers it.
"""

import pytest
from getaudits_shared.access_grant import GrantVerifier, jwks_of
from getaudits_shared.auth import Claims
from getaudits_shared.ids import new_id
from psycopg import sql
from psycopg.types.json import Jsonb

BASE = "/api/platform"
VIEW = "schedule:portal:view"


@pytest.fixture(scope="module")
def world(seed_factory):
    return seed_factory()


def _sql(db, tenant_id: str, query: str, params: tuple = ()):
    with db.admin() as conn, conn.transaction():
        conn.execute(sql.SQL("SET LOCAL app.tenant_id = {}").format(sql.Literal(tenant_id)))
        cur = conn.execute(query, params)
        return cur.fetchall() if cur.description else None


def _grant(api, world, kind: str):
    tenant = world["a"]
    res = api.client.get(
        f"{BASE}/me/access-grant",
        params={"service": "schedules"},
        headers=api.as_user(tenant, kind),
    )
    assert res.status_code == 200, res.text
    claims = Claims(
        sub=tenant["users"][kind]["sub"], tenant_id=tenant["tenant_id"], token_use="access", exp=0
    )
    verifier = GrantVerifier("schedules", jwks_fetcher=lambda: jwks_of(api.grant_signer))
    return verifier.verify(res.json()["grant"], claims)


def _limited_user(db, world, *, entity_ids=(), location_ids=(), grants=(VIEW,), responsible=()):
    """A LITE user with one set limited to the given companies or locations."""
    tenant = world["a"]
    tid = tenant["tenant_id"]
    policy, role, user = new_id(), new_id(), new_id()
    payload = {
        "entityIds": list(entity_ids),
        "locationIds": list(location_ids),
        "policies": {"feat:schedules": {"actionScopes": {a: {} for a in grants}}},
    }
    _sql(
        db,
        tid,
        "INSERT INTO platform.policies (id, tenant_id, name, licence_type, policy_payload)"
        " VALUES (%s, %s, %s, 'LITE', %s)",
        (policy, tid, f"Sched {policy[:6]}", Jsonb(payload)),
    )
    _sql(
        db,
        tid,
        "INSERT INTO platform.roles (id, tenant_id, name, licence_type)"
        " VALUES (%s, %s, %s, 'LITE')",
        (role, tid, f"Sched {role[:6]}"),
    )
    _sql(
        db,
        tid,
        "INSERT INTO platform.role_policies (tenant_id, role_id, policy_id) VALUES (%s, %s, %s)",
        (tid, role, policy),
    )
    sub = f"sched-{user[:8]}"
    _sql(
        db,
        tid,
        "INSERT INTO platform.users (id, tenant_id, auth_subject, name, licence_type,"
        " responsible_location_ids) VALUES (%s, %s, %s, %s, 'LITE', %s)",
        (user, tid, sub, f"Person {user[:6]}", list(responsible)),
    )
    _sql(
        db,
        tid,
        "INSERT INTO platform.user_roles (tenant_id, user_id, role_id) VALUES (%s, %s, %s)",
        (tid, user, role),
    )
    return {"id": user, "sub": sub}


def test_admin_schedules_grant_has_the_row_and_no_scope(api, world):
    grant = _grant(api, world, "admin")
    assert {f for c in grant.capsules for f in c.grants} == {"feat:schedules"}
    actions = {a for c in grant.capsules for a in c.grants["feat:schedules"]}
    assert VIEW in actions
    assert "schedule:portal:skip" in actions
    assert all(not c.entity_ids and not c.location_ids for c in grant.capsules)


def test_location_scope_travels_in_the_schedules_grant(api, world, migrated_db):
    tenant = world["a"]
    company = tenant["companies"][0]
    location = tenant["locations"][1]
    person = _limited_user(migrated_db, world, entity_ids=[company], location_ids=[location])
    res = api.client.get(
        f"{BASE}/me/access-grant",
        params={"service": "schedules"},
        headers=api.headers(person["sub"], tenant["tenant_id"]),
    )
    assert res.status_code == 200, res.text
    claims = Claims(sub=person["sub"], tenant_id=tenant["tenant_id"], token_use="access", exp=0)
    verifier = GrantVerifier("schedules", jwks_fetcher=lambda: jwks_of(api.grant_signer))
    grant = verifier.verify(res.json()["grant"], claims)
    assert [c.entity_ids for c in grant.capsules] == [[company]]
    assert grant.capsules[0].location_ids == [location]


def _responsible(api, world, location_ids, who="admin", headers=None):
    return api.client.get(
        f"{BASE}/users/responsible",
        params={"locationIds": location_ids},
        headers=headers or api.as_user(world["a"], who),
    )


def test_responsible_users_are_grouped_by_location(api, world, migrated_db):
    """FR-004-04: responsible for the location and schedules access covering it."""
    tenant = world["a"]
    one, two = tenant["locations"]
    both = _limited_user(migrated_db, world, responsible=[one, two])
    only_two = _limited_user(migrated_db, world, location_ids=[two], responsible=[one, two])
    _limited_user(migrated_db, world, responsible=[])  # not responsible anywhere
    no_access = _limited_user(migrated_db, world, grants=(), responsible=[one])
    res = _responsible(api, world, [one, two])
    assert res.status_code == 200, res.text
    items = {i["locationId"]: {u["id"] for u in i["users"]} for i in res.json()["items"]}
    assert set(items) == {one, two}
    assert both["id"] in items[one]
    assert both["id"] in items[two]
    assert only_two["id"] not in items[one]
    assert only_two["id"] in items[two]
    assert no_access["id"] not in items[one]
    names = [u["name"] for u in res.json()["items"][0]["users"]]
    assert names == sorted(names)


def test_archived_users_are_not_responsible(api, world, migrated_db):
    tenant = world["a"]
    one = tenant["locations"][0]
    gone = _limited_user(migrated_db, world, responsible=[one])
    _sql(
        migrated_db,
        tenant["tenant_id"],
        "UPDATE platform.users SET status = 2 WHERE id = %s",
        (gone["id"],),
    )
    res = _responsible(api, world, [one])
    assert gone["id"] not in {u["id"] for u in res.json()["items"][0]["users"]}


def test_responsible_needs_a_users_or_schedules_action(api, world):
    tenant = world["a"]
    res = _responsible(api, world, [tenant["locations"][0]], who="scoped")
    assert res.status_code == 403
    assert _responsible(api, world, [tenant["locations"][0]], who="auditor").status_code == 403


def test_responsible_refuses_locations_outside_the_callers_scope(api, world, migrated_db):
    tenant = world["a"]
    one, two = tenant["locations"]
    caller = _limited_user(
        migrated_db, world, location_ids=[one], grants=(VIEW, "schedule:portal:create")
    )
    headers = api.headers(caller["sub"], tenant["tenant_id"])
    assert _responsible(api, world, [one], headers=headers).status_code == 200
    res = _responsible(api, world, [one, two], headers=headers)
    assert res.status_code == 403
    assert res.json()["error"]["code"] == "out_of_scope"


def test_responsible_refuses_unknown_and_foreign_locations(api, world):
    foreign = world["b"]["locations"][0]
    res = _responsible(api, world, [foreign])
    assert res.status_code == 422
    assert res.json()["error"]["code"] == "unknown_location"
    assert res.json()["error"]["details"]["locationIds"] == [foreign]


def test_responsible_validates_the_list(api, world):
    assert _responsible(api, world, []).status_code == 422
    assert _responsible(api, world, ["not-an-id"]).status_code == 422
