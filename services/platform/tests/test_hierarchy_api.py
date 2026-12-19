"""Hierarchy API (feature 002 T16; FR-002-44; AC-002-26; plan A14)."""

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


def _tree(api, world, status: int = 1) -> list[dict]:
    res = api.client.get(f"{BASE}/hierarchy", params={"status": status}, headers=_admin(api, world))
    assert res.status_code == 200, res.text
    return res.json()


def _root(api, world) -> dict:
    return next(n for n in _tree(api, world) if n["parentId"] is None)


def _types(api, world) -> list[dict]:
    res = api.client.get(f"{BASE}/hierarchy-types", headers=_admin(api, world))
    assert res.status_code == 200, res.text
    return res.json()


def _node(api, world, parent_id: str, **over) -> dict:
    body = {
        "hierarchyTypeId": _types(api, world)[0]["id"],
        "parentId": parent_id,
        "name": f"Node {new_id()[:6]}",
        "code": f"N{new_id()[:8].upper()}",
        "tags": [],
        **over,
    }
    res = api.client.post(f"{BASE}/hierarchy-nodes", json=body, headers=_admin(api, world))
    assert res.status_code == 201, res.text
    return res.json()


def _actions(db, world, entity_type: str, entity_id: str) -> list[str]:
    rows = _sql(
        db,
        world["a"]["tenant_id"],
        "SELECT action FROM platform.activity_log WHERE entity_type = %s AND entity_id = %s"
        " ORDER BY at",
        (entity_type, entity_id),
    )
    return [r[0] for r in rows]


def test_types_and_one_analytics_spine(api, migrated_db, world):
    """FR-002-44: hierarchy types; only one is the analytics spine (A14)."""
    name = f"Region {new_id()[:6]}"
    res = api.client.post(
        f"{BASE}/hierarchy-types", json={"name": name}, headers=_admin(api, world)
    )
    assert res.status_code == 201, res.text
    created = res.json()
    assert created["name"] == name
    assert created["isAnalyticsSpine"] is False
    again = api.client.post(
        f"{BASE}/hierarchy-types", json={"name": name}, headers=_admin(api, world)
    )
    assert again.status_code == 409
    assert again.json()["error"]["code"] == "duplicate_name"
    spine = api.client.put(
        f"{BASE}/hierarchy-types/{created['id']}",
        json={"name": name, "isAnalyticsSpine": True},
        headers=_admin(api, world),
    )
    assert spine.status_code == 200, spine.text
    spines = [t["id"] for t in _types(api, world) if t["isAnalyticsSpine"]]
    assert spines == [created["id"]]
    assert _actions(migrated_db, world, "hierarchy_type", created["id"]) == ["create", "update"]


def test_create_and_rename_keep_paths(api, world):
    root = _root(api, world)
    a = _node(api, world, root["id"])
    b = _node(api, world, a["id"])
    assert a["path"] == f"{root['path']}{a['id']}/"
    assert b["path"] == f"{a['path']}{b['id']}/"
    renamed = api.client.put(
        f"{BASE}/hierarchy-nodes/{a['id']}",
        json={"name": "Renamed", "code": a["code"], "tags": ["demo"]},
        headers=_admin(api, world),
    )
    assert renamed.status_code == 200, renamed.text
    assert renamed.json()["path"] == a["path"]
    assert renamed.json()["tags"] == ["demo"]
    dup = api.client.post(
        f"{BASE}/hierarchy-nodes",
        json={
            "hierarchyTypeId": a["hierarchyTypeId"],
            "parentId": root["id"],
            "name": "Copy",
            "code": a["code"],
        },
        headers=_admin(api, world),
    )
    assert dup.status_code == 409
    assert dup.json()["error"]["code"] == "duplicate_code"
    unknown_tag = api.client.put(
        f"{BASE}/hierarchy-nodes/{b['id']}",
        json={"name": b["name"], "code": b["code"], "tags": ["no such tag"]},
        headers=_admin(api, world),
    )
    assert unknown_tag.status_code == 422
    assert unknown_tag.json()["error"]["code"] == "unknown_tag"
    bad_parent = api.client.post(
        f"{BASE}/hierarchy-nodes",
        json={
            "hierarchyTypeId": a["hierarchyTypeId"],
            "parentId": "f" * 32,
            "name": "Orphan",
            "code": f"O{new_id()[:8]}",
        },
        headers=_admin(api, world),
    )
    assert bad_parent.status_code == 422
    assert bad_parent.json()["error"]["code"] == "invalid_parent"


def test_move_rewrites_subtree_paths(api, migrated_db, world):
    """A14: a move rewrites the subtree's paths in one transaction."""
    root = _root(api, world)
    a = _node(api, world, root["id"])
    b = _node(api, world, a["id"])
    c = _node(api, world, b["id"])
    d = _node(api, world, root["id"])
    moved = api.client.post(
        f"{BASE}/hierarchy-nodes/{b['id']}/move",
        json={"parentId": d["id"]},
        headers=_admin(api, world),
    )
    assert moved.status_code == 200, moved.text
    assert moved.json()["parentId"] == d["id"]
    assert moved.json()["path"] == f"{d['path']}{b['id']}/"
    by_id = {n["id"]: n for n in _tree(api, world)}
    assert by_id[c["id"]]["path"] == f"{d['path']}{b['id']}/{c['id']}/"
    into_own = api.client.post(
        f"{BASE}/hierarchy-nodes/{d['id']}/move",
        json={"parentId": c["id"]},
        headers=_admin(api, world),
    )
    assert into_own.status_code == 422
    assert into_own.json()["error"]["code"] == "invalid_parent"
    root_move = api.client.post(
        f"{BASE}/hierarchy-nodes/{root['id']}/move",
        json={"parentId": a["id"]},
        headers=_admin(api, world),
    )
    assert root_move.status_code == 403
    assert root_move.json()["error"]["code"] == "system_record"
    assert _actions(migrated_db, world, "hierarchy_node", b["id"]) == ["create", "move"]


def test_archive_refused_while_node_holds_locations_or_children(api, migrated_db, world):
    """AC-002-26 and A14."""
    tenant = world["a"]["tenant_id"]
    root = _root(api, world)
    parent = _node(api, world, root["id"])
    child = _node(api, world, parent["id"])
    location_id = _sql(
        migrated_db,
        tenant,
        "SELECT id FROM platform.locations WHERE tenant_id = %s AND status = 1 LIMIT 1",
        (tenant,),
    )[0][0]
    _sql(
        migrated_db,
        tenant,
        "UPDATE platform.locations SET hierarchy_node_id = %s WHERE id = %s",
        (child["id"], location_id),
    )
    held = api.client.post(
        f"{BASE}/hierarchy-nodes/{child['id']}/archive", headers=_admin(api, world)
    )
    assert held.status_code == 409
    assert held.json()["error"]["code"] == "node_has_locations"
    has_child = api.client.post(
        f"{BASE}/hierarchy-nodes/{parent['id']}/archive", headers=_admin(api, world)
    )
    assert has_child.status_code == 409
    assert has_child.json()["error"]["code"] == "node_has_children"
    _sql(
        migrated_db,
        tenant,
        "UPDATE platform.locations SET hierarchy_node_id = %s WHERE id = %s",
        (root["id"], location_id),
    )
    for node in (child, parent):
        res = api.client.post(
            f"{BASE}/hierarchy-nodes/{node['id']}/archive", headers=_admin(api, world)
        )
        assert res.status_code == 200, res.text
        assert res.json()["status"] == 2
    assert child["id"] in [n["id"] for n in _tree(api, world, status=2)]
    orphan = api.client.post(
        f"{BASE}/hierarchy-nodes/{child['id']}/restore", headers=_admin(api, world)
    )
    assert orphan.status_code == 409
    assert orphan.json()["error"]["code"] == "parent_archived"
    root_archive = api.client.post(
        f"{BASE}/hierarchy-nodes/{root['id']}/archive", headers=_admin(api, world)
    )
    assert root_archive.status_code == 403
    for node in (parent, child):
        res = api.client.post(
            f"{BASE}/hierarchy-nodes/{node['id']}/restore", headers=_admin(api, world)
        )
        assert res.status_code == 200, res.text
    assert _actions(migrated_db, world, "hierarchy_node", child["id"]) == [
        "create",
        "archive",
        "restore",
    ]


def test_counts_and_permissions(api, world):
    """FR-002-44: node counts; nodes change only with hierarchy permissions."""
    root = _root(api, world)
    assert root["locationCount"] >= 1
    assert root["childCount"] >= 0
    auditor = api.as_user(world["a"], "auditor")
    denied = api.client.post(
        f"{BASE}/hierarchy-nodes",
        json={
            "hierarchyTypeId": root["hierarchyTypeId"],
            "parentId": root["id"],
            "name": "Nope",
            "code": f"X{new_id()[:8]}",
        },
        headers=auditor,
    )
    assert denied.status_code == 403
    assert api.client.get(f"{BASE}/hierarchy", headers=auditor).status_code == 403
