"""Departments API (feature 002 T14; FR-002-30 to 32; AC-002-16; plan A2)."""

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


def _admin(api, world):
    return api.as_user(world["a"], "admin")


def _name() -> str:
    return f"Dept {new_id()[:8]}"


def _create(api, world, **over):
    body = {"name": _name(), "icon": "factory", "tags": ["demo"], **over}
    return api.client.post(f"{BASE}/departments", json=body, headers=_admin(api, world))


def _policy_body(department_ids: list[str]) -> dict:
    return {
        "name": f"Set {new_id()[:8]}",
        "licenceType": "FULL",
        "levels": {"feat:companies": "read"},
        "departmentIds": department_ids,
    }


def test_create_lists_and_logs(api, migrated_db, world):
    """FR-002-30, 31."""
    res = _create(api, world)
    assert res.status_code == 201, res.text
    dept = res.json()
    assert dept["icon"] == "factory"
    assert dept["tags"] == ["demo"]
    assert dept["status"] == 1
    listed = api.client.get(
        f"{BASE}/departments", params={"search": dept["name"]}, headers=_admin(api, world)
    )
    assert listed.status_code == 200, listed.text
    assert [d["id"] for d in listed.json()["items"]] == [dept["id"]]
    by_tag = api.client.get(
        f"{BASE}/departments", params={"tag": "demo"}, headers=_admin(api, world)
    )
    assert dept["id"] in [d["id"] for d in by_tag.json()["items"]]
    rows = _sql(
        migrated_db,
        world["a"]["tenant_id"],
        "SELECT action FROM platform.activity_log WHERE entity_type = 'department'"
        " AND entity_id = %s",
        (dept["id"],),
    )
    assert [r[0] for r in rows] == ["create"]


def test_icons_lists_the_built_in_set(api, world):
    res = api.client.get(f"{BASE}/departments/icons", headers=_admin(api, world))
    assert res.status_code == 200
    assert "building" in res.json()
    assert "factory" in res.json()


def test_names_are_unique_and_icons_and_tags_are_checked(api, world):
    name = _name()
    assert _create(api, world, name=name).status_code == 201
    dup = _create(api, world, name=name)
    assert dup.status_code == 409
    assert dup.json()["error"]["code"] == "duplicate_name"
    assert _create(api, world, icon="rocket-ship").status_code == 422
    unknown = _create(api, world, tags=["not-in-catalogue"])
    assert unknown.status_code == 422
    assert unknown.json()["error"]["code"] == "unknown_tag"


def test_edit_archive_and_restore(api, migrated_db, world):
    dept = _create(api, world).json()
    url = f"{BASE}/departments/{dept['id']}"
    res = api.client.put(
        url,
        json={"name": dept["name"] + " B", "icon": "store", "tags": []},
        headers=_admin(api, world),
    )
    assert res.status_code == 200, res.text
    assert res.json()["icon"] == "store"
    archived = api.client.post(f"{url}/archive", headers=_admin(api, world))
    assert archived.json()["status"] == 2
    hidden = api.client.get(
        f"{BASE}/departments", params={"search": dept["name"]}, headers=_admin(api, world)
    )
    assert hidden.json()["items"] == []
    shown = api.client.get(
        f"{BASE}/departments",
        params={"search": dept["name"], "status": 2},
        headers=_admin(api, world),
    )
    assert [d["id"] for d in shown.json()["items"]] == [dept["id"]]
    restored = api.client.post(f"{url}/restore", headers=_admin(api, world))
    assert restored.json()["status"] == 1
    rows = _sql(
        migrated_db,
        world["a"]["tenant_id"],
        "SELECT action FROM platform.activity_log WHERE entity_type = 'department'"
        " AND entity_id = %s ORDER BY at",
        (dept["id"],),
    )
    assert [r[0] for r in rows] == ["create", "update", "archive", "restore"]


def test_an_archived_department_takes_no_new_tags_or_selections(api, world):
    """AC-002-16."""
    dept = _create(api, world, tags=[]).json()
    url = f"{BASE}/departments/{dept['id']}"
    api.client.post(f"{url}/archive", headers=_admin(api, world))
    edit = api.client.put(
        url,
        json={"name": dept["name"], "icon": "factory", "tags": ["demo"]},
        headers=_admin(api, world),
    )
    assert edit.status_code == 409
    assert edit.json()["error"]["code"] == "department_archived"
    chosen = api.client.post(
        f"{BASE}/policies", json=_policy_body([dept["id"]]), headers=_admin(api, world)
    )
    assert chosen.status_code == 422
    assert chosen.json()["error"]["code"] == "invalid_department"


def test_a_permission_set_keeps_a_department_archived_after_it_was_chosen(api, world):
    dept = _create(api, world).json()
    body = _policy_body([dept["id"]])
    created = api.client.post(f"{BASE}/policies", json=body, headers=_admin(api, world))
    assert created.status_code == 201, created.text
    api.client.post(f"{BASE}/departments/{dept['id']}/archive", headers=_admin(api, world))
    kept = api.client.put(
        f"{BASE}/policies/{created.json()['id']}",
        json={**body, "description": "still here"},
        headers=_admin(api, world),
    )
    assert kept.status_code == 200, kept.text
    unknown = api.client.post(
        f"{BASE}/policies", json=_policy_body([new_id()]), headers=_admin(api, world)
    )
    assert unknown.status_code == 422


def test_without_the_feature_or_in_another_tenant(api, world):
    assert _create(api, world).status_code == 201
    denied = api.client.post(
        f"{BASE}/departments",
        json={"name": _name(), "icon": "factory", "tags": []},
        headers=api.as_user(world["a"], "auditor"),
    )
    assert denied.status_code == 403
    dept = _create(api, world).json()
    other = api.client.post(
        f"{BASE}/departments/{dept['id']}/archive", headers=api.as_user(world["b"], "admin")
    )
    assert other.status_code == 404
