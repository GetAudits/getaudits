"""Users API (feature 002 T5; FR-002-05 to 15; AC-002-01, 03 to 07; plan A6, A7, A9)."""

import pytest
from getaudits_shared.ids import new_id
from psycopg import sql

BASE = "/api/platform"


@pytest.fixture(scope="module")
def world(seed_factory):
    """A tenant pair of this module's own, because these tests add and change users."""
    return seed_factory()


def _sql(db, tenant_id: str, query: str, params: tuple = ()):
    with db.admin() as conn, conn.transaction():
        conn.execute(sql.SQL("SET LOCAL app.tenant_id = {}").format(sql.Literal(tenant_id)))
        cur = conn.execute(query, params)
        return cur.fetchall() if cur.description else None


def _set_seats(db, tenant_id: str, tier: str, seats: int | None) -> None:
    _sql(db, tenant_id, "DELETE FROM platform.licence_seats WHERE licence_type = %s", (tier,))
    if seats is not None:
        _sql(
            db,
            tenant_id,
            "INSERT INTO platform.licence_seats (tenant_id, licence_type, seats)"
            " VALUES (%s, %s, %s)",
            (tenant_id, tier, seats),
        )


def _email() -> str:
    return f"person-{new_id()[:10]}@example.test"


def _invite(api, world, *, tier="LITE", role="Auditor", who="admin", **extra):
    tenant = world["a"]
    body = {
        "firstName": "Pat",
        "lastName": "Doe",
        "email": extra.pop("email", None) or _email(),
        "licenceType": tier,
        "roleId": tenant["roles"][role],
        **extra,
    }
    return api.client.post(f"{BASE}/users/invite", json=body, headers=api.as_user(tenant, who))


def test_invite_creates_an_invited_user_an_account_and_a_log_row(api, migrated_db, world):
    """AC-002-01."""
    email = _email()
    res = _invite(api, world, email=email, tags=["night"])
    assert res.status_code == 201, res.text
    user = res.json()
    assert user["status"] == 3
    assert user["displayStatus"] == "invited"
    assert user["name"] == "Pat Doe"
    assert user["roleName"] == "Auditor"
    assert user["tags"] == ["night"]
    assert api.identity.users[email]["enabled"] is True
    rows = _sql(
        migrated_db,
        world["a"]["tenant_id"],
        "SELECT action FROM platform.activity_log WHERE entity_type = 'user' AND entity_id = %s",
        (user["id"],),
    )
    assert [r[0] for r in rows] == ["invite"]


def test_first_sign_in_of_an_invited_user_makes_them_active(api, world):
    """AC-002-03."""
    email = _email()
    user = _invite(api, world, email=email).json()
    sub = api.identity.users[email]["sub"]
    me = api.client.get(f"{BASE}/me", headers=api.headers(sub, world["a"]["tenant_id"]))
    assert me.status_code == 200, me.text
    got = api.client.get(f"{BASE}/users/{user['id']}", headers=api.as_user(world["a"], "admin"))
    assert got.json()["displayStatus"] == "active"
    assert got.json()["lastActiveAt"] is not None


def test_invite_refuses_a_role_of_another_tier(api, world):
    res = _invite(api, world, tier="FULL", role="Auditor")
    assert res.status_code == 422
    assert res.json()["error"]["code"] == "role_licence_mismatch"


def test_the_owner_role_cannot_be_given(api, world):
    res = _invite(api, world, tier="FULL", role="Owner")
    assert res.status_code == 422
    assert res.json()["error"]["code"] == "role_not_assignable"


def test_invite_refuses_a_duplicate_email(api, world):
    email = _email()
    assert _invite(api, world, email=email).status_code == 201
    res = _invite(api, world, email=email.upper())
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "duplicate_email"


def test_identity_failure_leaves_no_user_row(api, migrated_db, world):
    email = _email()
    api.identity.users[email] = {"sub": "taken", "enabled": True, "tenant_id": "x"}
    res = _invite(api, world, email=email)
    assert res.status_code == 409
    rows = _sql(
        migrated_db,
        world["a"]["tenant_id"],
        "SELECT id FROM platform.users WHERE email = %s",
        (email,),
    )
    assert rows == []


def test_invite_refused_when_the_tier_has_no_seats(api, migrated_db, world):
    """AC-002-07."""
    tenant = world["a"]["tenant_id"]
    _set_seats(migrated_db, tenant, "FULL", 0)
    try:
        res = _invite(api, world, tier="FULL", role="Admin")
        assert res.status_code == 409
        assert res.json()["error"]["code"] == "no_seats"
        assert "Full" in res.json()["error"]["message"]
        seats = api.client.get(f"{BASE}/licence-seats", headers=api.as_user(world["a"], "admin"))
        full = next(s for s in seats.json()["tiers"] if s["licenceType"] == "FULL")
        assert full["seats"] == 0
        assert full["available"] == 0
        assert full["used"] >= 2
    finally:
        _set_seats(migrated_db, tenant, "FULL", None)


def test_a_limited_admin_cannot_invite_above_their_access(api, migrated_db, world):
    """The ceiling: a user who may manage users but holds little else cannot hand out Admin."""
    tenant = world["a"]
    policy, role = new_id(), new_id()
    payload = (
        '{"entityIds": [], "locationIds": [], "departmentIds": [], "checklistIds": [],'
        ' "flags": {}, "policies": {"feat:users": {"actionScopes": {'
        '"user:portal:view": {}, "user:portal:create": {}}}}}'
    )
    tid = tenant["tenant_id"]
    _sql(
        migrated_db,
        tid,
        "INSERT INTO platform.policies (id, tenant_id, name, licence_type, policy_payload)"
        " VALUES (%s, %s, 'User clerk', 'FULL', %s::jsonb)",
        (policy, tid, payload),
    )
    _sql(
        migrated_db,
        tid,
        "INSERT INTO platform.roles (id, tenant_id, name, licence_type)"
        " VALUES (%s, %s, 'User clerk', 'FULL')",
        (role, tid),
    )
    _sql(
        migrated_db,
        tid,
        "INSERT INTO platform.role_policies (tenant_id, role_id, policy_id) VALUES (%s, %s, %s)",
        (tid, role, policy),
    )
    sub = f"clerk-{new_id()[:8]}"
    clerk = new_id()
    _sql(
        migrated_db,
        tid,
        "INSERT INTO platform.users (id, tenant_id, auth_subject, name, licence_type)"
        " VALUES (%s, %s, %s, 'Clerk', 'FULL')",
        (clerk, tid, sub),
    )
    _sql(
        migrated_db,
        tid,
        "INSERT INTO platform.user_roles (tenant_id, user_id, role_id) VALUES (%s, %s, %s)",
        (tid, clerk, role),
    )
    body = {
        "firstName": "Up",
        "lastName": "Grade",
        "email": _email(),
        "licenceType": "FULL",
        "roleId": tenant["roles"]["Admin"],
    }
    res = api.client.post(f"{BASE}/users/invite", json=body, headers=api.headers(sub, tid))
    assert res.status_code == 403
    assert res.json()["error"]["code"] == "above_your_access"
    assert res.json()["error"]["details"]["violations"]


def test_users_without_the_action_are_refused(api, world):
    res = api.client.get(f"{BASE}/users", headers=api.as_user(world["a"], "auditor"))
    assert res.status_code == 403


def test_resend_only_while_invited(api, world):
    headers = api.as_user(world["a"], "admin")
    user = _invite(api, world).json()
    res = api.client.post(f"{BASE}/users/{user['id']}/resend-invite", headers=headers)
    assert res.status_code == 200, res.text
    active = world["a"]["users"]["auditor"]["id"]
    res = api.client.post(f"{BASE}/users/{active}/resend-invite", headers=headers)
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "not_invited"


def test_archive_stops_sign_in_frees_the_seat_and_restore_gives_access_back(api, world):
    """AC-002-04."""
    headers = api.as_user(world["a"], "admin")
    email = _email()
    user = _invite(api, world, email=email).json()
    sub = api.identity.users[email]["sub"]
    tid = world["a"]["tenant_id"]
    assert api.client.get(f"{BASE}/me", headers=api.headers(sub, tid)).status_code == 200

    def lite_used() -> int:
        seats = api.client.get(f"{BASE}/licence-seats", headers=headers).json()["tiers"]
        return next(s for s in seats if s["licenceType"] == "LITE")["used"]

    before = lite_used()
    res = api.client.post(f"{BASE}/users/{user['id']}/archive", headers=headers)
    assert res.status_code == 200, res.text
    assert res.json()["displayStatus"] == "archived"
    assert api.identity.users[email]["enabled"] is False
    assert api.client.get(f"{BASE}/me", headers=api.headers(sub, tid)).status_code == 403
    assert lite_used() == before - 1

    res = api.client.post(f"{BASE}/users/{user['id']}/restore", headers=headers)
    assert res.status_code == 200, res.text
    assert res.json()["displayStatus"] == "active"
    assert res.json()["roleName"] == "Auditor"
    assert api.identity.users[email]["enabled"] is True
    assert api.client.get(f"{BASE}/me", headers=api.headers(sub, tid)).status_code == 200


def test_restore_refused_when_the_tier_is_full(api, migrated_db, world):
    headers = api.as_user(world["a"], "admin")
    user = _invite(api, world).json()
    api.client.post(f"{BASE}/users/{user['id']}/archive", headers=headers)
    tid = world["a"]["tenant_id"]
    _set_seats(migrated_db, tid, "LITE", 0)
    try:
        res = api.client.post(f"{BASE}/users/{user['id']}/restore", headers=headers)
        assert res.status_code == 409
        assert res.json()["error"]["code"] == "no_seats"
    finally:
        _set_seats(migrated_db, tid, "LITE", None)


def test_expired_users_are_listed_as_expired(api, migrated_db, world):
    """AC-002-05 (the refusal at sign-in is covered in test_user_status)."""
    user = _invite(api, world, tier="GUEST", role="Guest").json()
    _sql(
        migrated_db,
        world["a"]["tenant_id"],
        "UPDATE platform.users SET licence_expires_at = now() - interval '1 day' WHERE id = %s",
        (user["id"],),
    )
    res = api.client.get(
        f"{BASE}/users", params={"status": "expired"}, headers=api.as_user(world["a"], "admin")
    )
    assert res.status_code == 200, res.text
    assert [u["id"] for u in res.json()["items"]] == [user["id"]]
    assert res.json()["items"][0]["displayStatus"] == "expired"


def test_the_owner_cannot_be_changed_or_archived(api, world):
    """AC-002-06."""
    tenant = world["a"]
    owner = tenant["users"]["owner"]["id"]
    for who in ("admin", "owner"):
        headers = api.as_user(tenant, who)
        res = api.client.put(
            f"{BASE}/users/{owner}",
            json={"licenceType": "LITE", "roleId": tenant["roles"]["Auditor"]},
            headers=headers,
        )
        assert res.status_code == 403
        assert res.json()["error"]["code"] == "owner_locked"
        res = api.client.post(f"{BASE}/users/{owner}/archive", headers=headers)
        assert res.status_code == 403
        assert res.json()["error"]["code"] == "owner_locked"
    res = api.client.put(
        f"{BASE}/users/{owner}", json={"firstName": "Olive"}, headers=api.as_user(tenant, "owner")
    )
    assert res.status_code == 200, res.text
    assert res.json()["firstName"] == "Olive"


def test_edit_changes_role_and_licence_and_logs_it(api, migrated_db, world):
    headers = api.as_user(world["a"], "admin")
    user = _invite(api, world).json()
    res = api.client.put(
        f"{BASE}/users/{user['id']}",
        json={"licenceType": "FULL", "roleId": world["a"]["roles"]["Admin"]},
        headers=headers,
    )
    assert res.status_code == 200, res.text
    assert res.json()["licenceType"] == "FULL"
    assert res.json()["roleName"] == "Admin"
    activity = api.client.get(f"{BASE}/users/{user['id']}/activity", headers=headers)
    assert [a["action"] for a in activity.json()["items"]] == ["update", "invite"]
    mismatch = api.client.put(
        f"{BASE}/users/{user['id']}", json={"licenceType": "LITE"}, headers=headers
    )
    assert mismatch.status_code == 422
    assert mismatch.json()["error"]["code"] == "role_licence_mismatch"


def test_reports_to_cannot_make_a_loop(api, world):
    headers = api.as_user(world["a"], "admin")
    first = _invite(api, world).json()
    second = _invite(api, world, reportsToUserId=first["id"]).json()
    assert second["reportsToUserId"] == first["id"]
    res = api.client.put(
        f"{BASE}/users/{first['id']}", json={"reportsToUserId": second["id"]}, headers=headers
    )
    assert res.status_code == 422
    assert res.json()["error"]["code"] == "invalid_reports_to"
    tree = api.client.get(f"{BASE}/users/people-tree", headers=headers).json()
    node = next(n for n in tree["items"] if n["id"] == second["id"])
    assert node["reportsToUserId"] == first["id"]


def test_list_filters_sort_and_page_sizes(api, world):
    headers = api.as_user(world["a"], "admin")
    res = api.client.get(
        f"{BASE}/users", params={"licence": "LITE", "sort": "-name", "size": 10}, headers=headers
    )
    assert res.status_code == 200, res.text
    names = [u["name"] for u in res.json()["items"]]
    assert names == sorted(names, reverse=True)
    assert all(u["licenceType"] == "LITE" for u in res.json()["items"])
    assert api.client.get(f"{BASE}/users", params={"size": 12}, headers=headers).status_code == 422
    assert api.client.get(f"{BASE}/users", params={"sort": "x"}, headers=headers).status_code == 422
    found = api.client.get(f"{BASE}/users", params={"search": "owner.a@"}, headers=headers)
    assert [u["isOwner"] for u in found.json()["items"]] == [True]


def test_no_access_count_counts_users_whose_role_has_no_sets(api, migrated_db, world):
    tid = world["a"]["tenant_id"]
    role = new_id()
    _sql(
        migrated_db,
        tid,
        "INSERT INTO platform.roles (id, tenant_id, name, licence_type)"
        " VALUES (%s, %s, 'Empty role', 'LITE')",
        (role, tid),
    )
    headers = api.as_user(world["a"], "admin")
    before = api.client.get(f"{BASE}/licence-seats", headers=headers).json()["noAccessCount"]
    email = _email()
    user = _invite(api, world, email=email).json()
    sub = api.identity.users[email]["sub"]
    api.client.get(f"{BASE}/me", headers=api.headers(sub, tid))  # first sign-in: now active
    api.client.put(f"{BASE}/users/{user['id']}", json={"roleId": role}, headers=headers)
    after = api.client.get(f"{BASE}/licence-seats", headers=headers).json()["noAccessCount"]
    assert after == before + 1
    res = api.client.get(f"{BASE}/users", params={"access": "none"}, headers=headers)
    assert user["id"] in [u["id"] for u in res.json()["items"]]
