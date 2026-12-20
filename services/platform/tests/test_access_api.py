"""Roles, permission sets and access preview (feature 002 T7; FR-002-16 to 29; AC-002-08 to 15).

AC-002-12 (role assignment above the caller's access) is covered in test_users_api; AC-002-14
(per-set departments) in test_ceiling until the departments API arrives with T13.
"""

import pytest
from getaudits_shared.ids import new_id
from psycopg import sql

BASE = "/api/platform"


@pytest.fixture(scope="module")
def world(seed_factory):
    return seed_factory()


def _sql(db, tenant_id: str, query: str, params: tuple = ()):
    with db.admin() as conn, conn.transaction():
        conn.execute(sql.SQL("SET LOCAL app.tenant_id = {}").format(sql.Literal(tenant_id)))
        cur = conn.execute(query, params)
        return cur.fetchall() if cur.description else None


def _system_policy(db, tenant: dict, name: str) -> str:
    return _sql(
        db,
        tenant["tenant_id"],
        "SELECT id FROM platform.policies WHERE tenant_id = %s AND name = %s AND is_system",
        (tenant["tenant_id"], name),
    )[0][0]


def _admin(api, world):
    return api.as_user(world["a"], "admin")


def _policy(api, headers, **body):
    payload = {"name": f"Set {new_id()[:8]}", "licenceType": "FULL", "levels": {}, **body}
    return api.client.post(f"{BASE}/policies", json=payload, headers=headers)


def _role(api, headers, policy_ids, **body):
    payload = {"name": f"Role {new_id()[:8]}", "policyIds": policy_ids, **body}
    return api.client.post(f"{BASE}/roles", json=payload, headers=headers)


def _person(api, world, role_id: str, tier: str) -> tuple[str, str]:
    """Invite and sign in a user with the role; return (user id, auth subject)."""
    email = f"acc-{new_id()[:10]}@example.test"
    res = api.client.post(
        f"{BASE}/users/invite",
        json={
            "firstName": "A",
            "lastName": "B",
            "email": email,
            "licenceType": tier,
            "roleId": role_id,
        },
        headers=_admin(api, world),
    )
    assert res.status_code == 201, res.text
    sub = api.identity.users[email]["sub"]
    api.client.get(f"{BASE}/me", headers=api.headers(sub, world["a"]["tenant_id"]))
    return res.json()["id"], sub


@pytest.fixture(scope="module")
def limited(api, world):
    """A Full user whose one set covers company One only: manage sets, view users, view sites."""
    headers = _admin(api, world)
    policy = _policy(
        api,
        headers,
        name="Company One manager",
        levels={"feat:policies": "full", "feat:users": "read", "feat:locations": "read"},
        companyIds=[world["a"]["companies"][0]],
    )
    assert policy.status_code == 201, policy.text
    role = _role(api, headers, [policy.json()["id"]], name="Company One manager")
    assert role.status_code == 201, role.text
    user_id, sub = _person(api, world, role.json()["id"], "FULL")
    return {"id": user_id, "headers": api.headers(sub, world["a"]["tenant_id"])}


def test_policy_round_trips_levels_and_scope(api, world):
    res = _policy(
        api,
        _admin(api, world),
        levels={"feat:companies": "edit", "feat:locations": "read"},
        companyIds=[world["a"]["companies"][1]],
        locationTags=["north"],
    )
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["levels"]["feat:companies"] == "edit"
    assert body["levels"]["feat:locations"] == "read"
    assert body["levels"]["feat:users"] == "off"
    assert body["companyIds"] == [world["a"]["companies"][1]]
    assert body["locationTags"] == ["north"]
    got = api.client.get(f"{BASE}/policies/{body['id']}", headers=_admin(api, world))
    assert got.json()["levels"] == body["levels"]


def test_system_policies_show_their_levels(api, migrated_db, world):
    pid = _system_policy(migrated_db, world["a"], "Admin")
    got = api.client.get(f"{BASE}/policies/{pid}", headers=_admin(api, world)).json()
    assert got["isSystem"] is True
    assert got["levels"]["feat:users"] == "full"
    assert got["levels"]["feat:companies"] == "full"
    assert got["levels"]["feat:checklists"] == "full"  # shipped in 003 (plan A9)
    assert got["levels"]["feat:reports"] == "full"  # shipped in 006 (FR-006-44)
    assert got["levels"]["feat:analytics"] == "full"  # shipped in 007 (FR-007-39)
    assert got["levels"]["feat:audit_types"] == "off"  # coming soon: never granted


def test_lite_sets_cannot_get_configuration_access(api, world):
    """AC-002-10."""
    res = _policy(api, _admin(api, world), licenceType="LITE", levels={"feat:companies": "read"})
    assert res.status_code == 422
    assert res.json()["error"]["code"] == "above_licence"
    res = _policy(api, _admin(api, world), levels={"feat:companies": "delete"})
    assert res.status_code == 422
    res = _policy(api, _admin(api, world), licenceType="LITE", levels={"feat:checklists": "edit"})
    assert res.status_code == 422
    assert res.json()["error"]["code"] == "above_licence"
    res = _policy(api, _admin(api, world), licenceType="LITE", levels={"feat:checklists": "read"})
    assert res.status_code == 201, res.text


def test_system_records_cannot_be_edited_or_archived(api, migrated_db, world):
    """AC-002-09."""
    headers = _admin(api, world)
    role = world["a"]["roles"]["Admin"]
    res = api.client.put(
        f"{BASE}/roles/{role}", json={"name": "X", "policyIds": []}, headers=headers
    )
    assert res.status_code == 403
    assert res.json()["error"]["code"] == "system_record"
    assert api.client.post(f"{BASE}/roles/{role}/archive", headers=headers).status_code == 403
    pid = _system_policy(migrated_db, world["a"], "Admin")
    res = api.client.put(
        f"{BASE}/policies/{pid}", json={"name": "X", "licenceType": "FULL"}, headers=headers
    )
    assert res.status_code == 403
    assert api.client.post(f"{BASE}/policies/{pid}/archive", headers=headers).status_code == 403


def test_role_tier_change_lists_users_and_needs_confirmation(api, migrated_db, world):
    """AC-002-08 and FR-002-20."""
    headers = _admin(api, world)
    lite, full = (_system_policy(migrated_db, world["a"], n) for n in ("Auditor", "Admin"))
    role = _role(api, headers, [lite]).json()
    assert role["licenceType"] == "LITE"
    user_id, _ = _person(api, world, role["id"], "LITE")

    res = api.client.post(f"{BASE}/roles/{role['id']}/archive", headers=headers)
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "role_in_use"

    change = {"name": role["name"], "policyIds": [lite, full]}
    res = api.client.put(f"{BASE}/roles/{role['id']}", json=change, headers=headers)
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "tier_change"
    assert [u["id"] for u in res.json()["error"]["details"]["users"]] == [user_id]
    unchanged = api.client.get(f"{BASE}/roles/{role['id']}", headers=headers).json()
    assert unchanged["licenceType"] == "LITE"
    assert len(unchanged["policies"]) == 1

    res = api.client.put(
        f"{BASE}/roles/{role['id']}", params={"confirm": "true"}, json=change, headers=headers
    )
    assert res.status_code == 200, res.text
    assert res.json()["licenceType"] == "FULL"
    assert res.json()["userCount"] == 0
    user = api.client.get(f"{BASE}/users/{user_id}", headers=headers).json()
    assert user["roleId"] is None
    assert api.client.post(f"{BASE}/roles/{role['id']}/archive", headers=headers).status_code == 200


def test_a_limited_admin_cannot_save_above_their_access(api, migrated_db, world, limited):
    """AC-002-11."""
    other = _policy(
        api,
        limited["headers"],
        name="Other company",
        levels={"feat:locations": "read"},
        companyIds=[world["a"]["companies"][1]],
    )
    assert other.status_code == 403
    assert other.json()["error"]["code"] == "above_your_access"
    higher = _policy(
        api,
        limited["headers"],
        name="Higher level",
        levels={"feat:locations": "edit"},
        companyIds=[world["a"]["companies"][0]],
    )
    assert higher.status_code == 403
    saved = _sql(
        migrated_db,
        world["a"]["tenant_id"],
        "SELECT count(*) FROM platform.policies WHERE name IN ('Other company', 'Higher level')",
    )
    assert saved == [(0,)]
    within = _policy(
        api,
        limited["headers"],
        name="Within",
        levels={"feat:locations": "read"},
        companyIds=[world["a"]["companies"][0]],
    )
    assert within.status_code == 201, within.text


def test_a_tag_scoped_set_reaches_new_tagged_locations(api, migrated_db, world):
    """AC-002-13: dynamic selections are resolved when access is loaded, not when saved."""
    headers = _admin(api, world)
    # Tags come from the catalogue (FR-002-35): add the label before choosing it.
    cats = api.client.get(f"{BASE}/tag-categories", headers=headers).json()
    uncategorised = next(c["id"] for c in cats if c["name"] == "Uncategorised")
    added = api.client.post(
        f"{BASE}/tags", json={"categoryId": uncategorised, "name": "coastal"}, headers=headers
    )
    assert added.status_code in (201, 409), added.text
    policy = _policy(api, headers, levels={"feat:locations": "read"}, locationTags=["coastal"])
    role = _role(api, headers, [policy.json()["id"]])
    _, sub = _person(api, world, role.json()["id"], "FULL")
    tid = world["a"]["tenant_id"]
    as_user = api.headers(sub, tid)
    plain = world["a"]["locations"][0]
    assert api.client.get(f"{BASE}/locations/{plain}", headers=as_user).status_code == 403
    new = new_id()
    _sql(
        migrated_db,
        tid,
        "INSERT INTO platform.locations (id, tenant_id, company_id, name, code, tags, time_zone)"
        " VALUES (%s, %s, %s, 'Pier', %s, '{coastal}', 'UTC')",
        (new, tid, world["a"]["companies"][1], f"PIER-{new[:6]}"),
    )
    assert api.client.get(f"{BASE}/locations/{new}", headers=as_user).status_code == 200
    assert api.client.get(f"{BASE}/locations/{plain}", headers=as_user).status_code == 403


def test_preview_masks_what_the_viewer_does_not_hold(api, world, limited):
    """AC-002-15."""
    admin = world["a"]["users"]["admin"]["id"]
    res = api.client.post(
        f"{BASE}/access-preview", json={"userIds": [admin]}, headers=limited["headers"]
    )
    assert res.status_code == 200, res.text
    subject = res.json()["subjects"][0]
    by_company = {c["companyId"]: c for c in subject["companies"]}
    one, two = world["a"]["companies"]
    rows_one = {r["feature"]: r["level"] for r in by_company[one]["rows"]}
    assert rows_one["feat:policies"] == "full"
    assert rows_one["feat:locations"] == "outside"
    assert rows_one["feat:users"] == "outside"
    assert {r["level"] for r in by_company[two]["rows"]} == {"outside"}


def test_preview_limits_and_needs_the_view_action(api, world):
    headers = _admin(api, world)
    ids = [new_id() for _ in range(6)]
    assert (
        api.client.post(f"{BASE}/access-preview", json={"userIds": ids}, headers=headers)
    ).status_code == 422
    auditor = api.as_user(world["a"], "auditor")
    res = api.client.post(
        f"{BASE}/access-preview",
        json={"userIds": [world["a"]["users"]["admin"]["id"]]},
        headers=auditor,
    )
    assert res.status_code == 403


def test_lists_put_system_records_first_and_count_use(api, world):
    headers = _admin(api, world)
    roles = api.client.get(f"{BASE}/roles", params={"size": 100}, headers=headers).json()["items"]
    flags = [r["isSystem"] for r in roles]
    assert flags == sorted(flags, reverse=True)
    admin_role = next(r for r in roles if r["name"] == "Admin")
    assert admin_role["userCount"] >= 1
    policies = api.client.get(f"{BASE}/policies", params={"licence": "LITE"}, headers=headers)
    assert policies.status_code == 200, policies.text
    assert all(p["licenceType"] == "LITE" for p in policies.json()["items"])
