"""Public API v1 users and departments (feature 011 T5; FR-011-03, 17 to 19; AC-011-03, 07)."""

import uuid

import pytest
from psycopg import sql

USERS = ("users:write",)
LOCATIONS = ("locations:write",)
DEPTS = ("departments:write",)


@pytest.fixture(scope="module")
def world(seed_factory):
    return seed_factory()


def _sql(db, tenant_id: str, query: str, params: tuple = ()):
    with db.admin() as conn, conn.transaction():
        conn.execute(sql.SQL("SET LOCAL app.tenant_id = {}").format(sql.Literal(tenant_id)))
        cur = conn.execute(query, params)
        return cur.fetchall() if cur.description else None


def _seats(db, tenant: dict, tier: str, seats: int | None) -> None:
    tid = tenant["tenant_id"]
    _sql(
        db,
        tid,
        "DELETE FROM platform.licence_seats WHERE tenant_id = %s AND licence_type = %s",
        (tid, tier),
    )
    if seats is not None:
        _sql(
            db,
            tid,
            "INSERT INTO platform.licence_seats (tenant_id, licence_type, seats)"
            " VALUES (%s, %s, %s)",
            (tid, tier, seats),
        )


def _used(db, tenant: dict, tier: str) -> int:
    tid = tenant["tenant_id"]
    return _sql(
        db,
        tid,
        "SELECT count(*) FROM platform.users WHERE tenant_id = %s AND licence_type = %s"
        " AND status IN (1, 3)",
        (tid, tier),
    )[0][0]


def place(tenant: dict, **over) -> dict:
    return {
        "name": "Riverside depot",
        "companyId": tenant["companies"][0],
        "timeZone": "Europe/London",
        **over,
    }


def person(**over) -> dict:
    tag = uuid.uuid4().hex[:8]
    return {
        "firstName": "Priya",
        "lastName": "Shah",
        "email": f"priya.{tag}@example.test",
        "licenceType": "LITE",
        "roleName": "Auditor",
        **over,
    }


def logs(db, tenant: dict, entity_id: str) -> list[tuple]:
    tid = tenant["tenant_id"]
    return _sql(
        db,
        tid,
        "SELECT action, user_name FROM platform.activity_log WHERE tenant_id = %s"
        " AND entity_id = %s ORDER BY at, id",
        (tid, entity_id),
    )


# Users (FR-011-17)


def test_put_user_invites_then_keeps_updates_archives_and_restores(
    migrated_db, world, make_key, api
):
    tenant = world["a"]
    assert make_key(tenant)("PUT", "/v1/users/E-1", json=person()).status_code == 403
    key = make_key(tenant, USERS)
    body = person()
    first = key("PUT", "/v1/users/E-1", json=body)
    assert first.status_code == 201, first.text
    made = first.json()
    assert (made["externalId"], made["status"], made["roleName"]) == ("E-1", "invited", "Auditor")
    assert api.identity.users[body["email"]]["enabled"] is True

    assert key("PUT", "/v1/users/E-1", json=body).json()["updatedAt"] == made["updatedAt"]
    renamed = key("PUT", "/v1/users/E-1", json={**body, "lastName": "Mehta"})
    assert renamed.json()["name"] == "Priya Mehta"
    archived = key("PUT", "/v1/users/E-1", json={**body, "lastName": "Mehta", "active": False})
    assert (archived.json()["active"], archived.json()["status"]) == (False, "archived")
    assert api.identity.users[body["email"]]["enabled"] is False
    restored = key("PUT", "/v1/users/E-1", json={**body, "lastName": "Mehta"})
    assert restored.json()["status"] == "invited"
    assert api.identity.users[body["email"]]["enabled"] is True

    rows = logs(migrated_db, tenant, made["id"])
    assert [r[0] for r in rows] == ["invite", "update", "archive", "restore"]
    assert all(r[1].startswith("API key: Sync") for r in rows)
    # The product's user log shows the key by name.
    log = api.client.get(
        f"/api/platform/users/{made['id']}/activity", headers=api.as_user(tenant, "admin")
    )
    assert log.status_code == 200, log.text
    assert {i["userName"] for i in log.json()["items"]} == {rows[0][1]}


def test_user_rules_email_role_manager_and_locations(migrated_db, world, make_key):
    tenant = world["a"]
    key = make_key(tenant, (*USERS, *LOCATIONS))
    boss = person(licenceType="FULL", roleName="Admin")
    assert key("PUT", "/v1/users/BOSS", json=boss).status_code == 201
    key("PUT", "/v1/locations/U-SITE", json=place(tenant))
    worker = person(
        managerExternalId="BOSS",
        locationExternalIds=["U-SITE"],
        locationIds=[tenant["locations"][0]],
    )
    res = key("PUT", "/v1/users/WORKER", json=worker)
    assert res.status_code == 201, res.text
    got = res.json()
    assert got["managerExternalId"] == "BOSS"
    assert len(got["locationIds"]) == 2

    cases = [
        ({**worker, "email": "other@example.test"}, 422, "email_locked"),
        ({**worker, "roleName": "Admin"}, 422, "role_licence_mismatch"),
        ({**worker, "roleName": "Owner", "licenceType": "FULL"}, 422, "role_not_assignable"),
        ({**worker, "roleName": "Nobody"}, 422, "invalid_role"),
        ({**worker, "managerExternalId": "GHOST"}, 422, "unknown_manager"),
        ({**worker, "locationExternalIds": ["NOWHERE"]}, 422, "unknown_location"),
        ({**worker, "roleId": "f" * 32}, 422, "validation_error"),  # both role id and name
    ]
    for body, status, code in cases:
        res = key("PUT", "/v1/users/WORKER", json=body)
        assert (res.status_code, res.json()["error"]["code"]) == (status, code), body
    loop = key("PUT", "/v1/users/BOSS", json={**boss, "managerExternalId": "WORKER"})
    assert (loop.status_code, loop.json()["error"]["code"]) == (422, "invalid_reports_to")
    taken = key("PUT", "/v1/users/TWIN", json={**worker, "managerExternalId": None})
    assert (taken.status_code, taken.json()["error"]["code"]) == (409, "duplicate_email")
    leaver = key("PUT", "/v1/users/LEAVER", json=person(active=False))
    assert (leaver.status_code, leaver.json()["error"]["code"]) == (422, "inactive_not_created")


def test_the_owner_is_locked(world, make_key):
    tenant = world["a"]
    key = make_key(tenant, USERS)
    owner_id = tenant["users"]["owner"]["id"]
    assert (
        key("POST", f"/v1/users/{owner_id}/external-id", json={"externalId": "OWN"}).status_code
        == 200
    )
    got = key("GET", "/v1/users/OWN").json()
    body = {
        "firstName": got["firstName"] or "Demo",
        "lastName": got["lastName"] or "Owner",
        "email": got["email"],
        "licenceType": "FULL",
        "roleName": "Admin",
    }
    res = key("PUT", "/v1/users/OWN", json=body)
    assert (res.status_code, res.json()["error"]["code"]) == (403, "owner_locked")
    # Keeping the Owner role, the Owner's own details can still change (CodeAnt on #400).
    kept = key("PUT", "/v1/users/OWN", json={**body, "roleName": "Owner", "phone": "5550100"})
    assert kept.status_code == 200, kept.text
    assert (kept.json()["phone"], kept.json()["roleName"]) == ("5550100", "Owner")


def test_seat_limit_reached(migrated_db, world, make_key):
    tenant = world["b"]
    key = make_key(tenant, USERS)
    _seats(migrated_db, tenant, "LITE", _used(migrated_db, tenant, "LITE") + 1)
    try:
        assert key("PUT", "/v1/users/S-1", json=person()).status_code == 201
        res = key("PUT", "/v1/users/S-2", json=person())
        assert (res.status_code, res.json()["error"]["code"]) == (409, "seat_limit_reached")
    finally:
        _seats(migrated_db, tenant, "LITE", None)


def test_batch_of_three_users_with_one_bad_email(migrated_db, world, make_key, api):
    """AC-011-03."""
    tenant = world["b"]
    key = make_key(tenant, USERS)
    good = [person(), person()]
    rows = [
        {"externalId": "BATCH-1", **good[0]},
        {"externalId": "BATCH-2", **person(email="not an email")},
        {"externalId": "BATCH-3", **good[1]},
    ]
    res = key("POST", "/v1/users/batch", json={"items": rows})
    assert res.status_code == 200, res.text
    body = res.json()
    assert (body["created"], body["failed"]) == (2, 1)
    failed = body["items"][1]
    assert (failed["externalId"], failed["outcome"]) == ("BATCH-2", "failed")
    assert failed["error"]["code"] == "validation_error"
    for item, sent in ((body["items"][0], good[0]), (body["items"][2], good[1])):
        assert item["outcome"] == "created"
        assert sent["email"] in api.identity.users
        assert logs(migrated_db, tenant, item["id"])[0][1].startswith("API key: Sync")


def test_users_list_and_cross_tenant(world, make_key):
    a_key, b_key = make_key(world["a"], USERS), make_key(world["b"], USERS)
    assert a_key("PUT", "/v1/users/ONLY-A", json=person()).status_code == 201
    assert b_key("GET", "/v1/users/ONLY-A").status_code == 404
    listed = a_key("GET", "/v1/users", params={"limit": 2})
    assert listed.status_code == 200, listed.text
    assert listed.json()["items"][0]["externalId"] == "ONLY-A"
    assert listed.json()["nextCursor"]
    every = b_key("GET", "/v1/users", params={"limit": 200}).json()["items"]
    assert all(u["externalId"] != "ONLY-A" for u in every)


# Departments (FR-011-18)


def test_departments_put_list_batch_and_link(migrated_db, world, make_key):
    tenant = world["a"]
    assert make_key(tenant, USERS)("GET", "/v1/departments").status_code == 403
    key = make_key(tenant, DEPTS)
    made = key("PUT", "/v1/departments/D-1", json={"name": "Kitchens", "icon": "kitchen"})
    assert made.status_code == 201, made.text
    same = key("PUT", "/v1/departments/D-1", json={"name": "Kitchens", "icon": "kitchen"})
    assert same.status_code == 200
    assert same.json()["updatedAt"] == made.json()["updatedAt"]
    off = key(
        "PUT", "/v1/departments/D-1", json={"name": "Kitchens", "icon": "kitchen", "active": False}
    )
    assert off.json()["active"] is False
    dup = key("PUT", "/v1/departments/D-2", json={"name": "Kitchens"})
    assert (dup.status_code, dup.json()["error"]["code"]) == (409, "duplicate_name")
    rows = logs(migrated_db, tenant, made.json()["id"])
    assert [r[0] for r in rows] == ["create", "archive"]

    batch = key(
        "POST",
        "/v1/departments/batch",
        json={
            "items": [
                {"externalId": "D-3", "name": "Stores"},
                {"externalId": "D-4", "name": "Stores"},
                {"externalId": "D-5", "icon": "boat", "name": "Boats"},
            ]
        },
    )
    assert batch.status_code == 200, batch.text
    assert [i["outcome"] for i in batch.json()["items"]] == ["created", "failed", "failed"]
    assert batch.json()["items"][1]["error"]["code"] == "duplicate_name"

    listed = key("GET", "/v1/departments", params={"active": "true", "limit": 200}).json()
    assert "D-3" in {d["externalId"] for d in listed["items"]}
    assert "D-1" not in {d["externalId"] for d in listed["items"]}

    other = make_key(world["b"], DEPTS)
    assert other("GET", "/v1/departments/D-3").status_code == 404
    product = _sql(
        migrated_db,
        tenant["tenant_id"],
        "INSERT INTO platform.departments (id, tenant_id, name) VALUES (%s, %s, 'Made in product')"
        " RETURNING id",
        (uuid.uuid4().hex, tenant["tenant_id"]),
    )[0][0]
    linked = key("POST", f"/v1/departments/{product}/external-id", json={"externalId": "D-9"})
    assert linked.status_code == 200, linked.text
    assert key("GET", "/v1/departments/D-9").json()["id"] == product
