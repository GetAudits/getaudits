"""Permission set list filters and data selections (feature 002 T10b; FR-002-21, 25)."""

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


def _policy(api, world, **body):
    payload = {"name": f"Set {new_id()[:8]}", "licenceType": "FULL", "levels": {}, **body}
    return api.client.post(f"{BASE}/policies", json=payload, headers=_admin(api, world))


def _ids(api, world, **params) -> set[str]:
    res = api.client.get(
        f"{BASE}/policies", params={"size": 100, **params}, headers=_admin(api, world)
    )
    assert res.status_code == 200, res.text
    return {p["id"] for p in res.json()["items"]}


def _location(db, world) -> str:
    tenant = world["a"]["tenant_id"]
    return _sql(
        db,
        tenant,
        "SELECT id FROM platform.locations WHERE tenant_id = %s AND status = 1 ORDER BY id LIMIT 1",
        (tenant,),
    )[0][0]


def _root(db, world) -> str:
    tenant = world["a"]["tenant_id"]
    return _sql(
        db,
        tenant,
        "SELECT id FROM platform.hierarchy_nodes WHERE tenant_id = %s AND parent_id IS NULL",
        (tenant,),
    )[0][0]


def test_filters_by_feature_scope_data_scope_and_use(api, migrated_db, world):
    """FR-002-21: filters for access, scope, data scope, roles and users."""
    by_node = _policy(
        api,
        world,
        levels={"feat:locations": "read"},
        hierarchyNodeIds=[_root(migrated_db, world)],
    )
    assert by_node.status_code == 201, by_node.text
    by_location = _policy(
        api, world, levels={"feat:companies": "read"}, locationIds=[_location(migrated_db, world)]
    )
    assert by_location.status_code == 201, by_location.text
    everything = _policy(api, world, levels={"feat:companies": "read"})
    node_id, loc_id, all_id = (r.json()["id"] for r in (by_node, by_location, everything))

    locations = _ids(api, world, feature="feat:locations")
    assert node_id in locations
    assert loc_id not in locations
    assert any(_system(api, world, i) for i in locations), "system sets with the feature match"

    limited = _ids(api, world, scope="limited")
    assert {node_id, loc_id} <= limited
    assert all_id not in limited
    assert all_id in _ids(api, world, scope="all")

    assert node_id in _ids(api, world, dataScope="hierarchy")
    assert loc_id not in _ids(api, world, dataScope="hierarchy")
    assert loc_id in _ids(api, world, dataScope="locations")

    role = api.client.post(
        f"{BASE}/roles",
        json={"name": f"Role {new_id()[:8]}", "policyIds": [node_id]},
        headers=_admin(api, world),
    )
    assert role.status_code == 201, role.text
    assert node_id in _ids(api, world, roles="used")
    assert node_id not in _ids(api, world, roles="unused")
    assert all_id in _ids(api, world, roles="unused")
    assert all_id in _ids(api, world, users="without")
    bad = api.client.get(
        f"{BASE}/policies", params={"dataScope": "planets"}, headers=_admin(api, world)
    )
    assert bad.status_code == 422


def _system(api, world, policy_id: str) -> bool:
    res = api.client.get(f"{BASE}/policies/{policy_id}", headers=_admin(api, world))
    return res.json()["isSystem"]


def test_new_selections_must_be_active_records(api, migrated_db, world):
    """FR-002-25: specific locations and hierarchy nodes must exist and be active."""
    tenant = world["a"]["tenant_id"]
    unknown = _policy(api, world, locationIds=["f" * 32])
    assert unknown.status_code == 422
    assert unknown.json()["error"]["code"] == "invalid_location"
    node = api.client.post(
        f"{BASE}/hierarchy-nodes",
        json={
            "hierarchyTypeId": _sql(
                migrated_db,
                tenant,
                "SELECT id FROM platform.hierarchy_types WHERE tenant_id = %s LIMIT 1",
                (tenant,),
            )[0][0],
            "parentId": _root(migrated_db, world),
            "name": "Selectable",
            "code": f"S{new_id()[:8]}",
        },
        headers=_admin(api, world),
    )
    assert node.status_code == 201, node.text
    node_id = node.json()["id"]
    kept = _policy(api, world, hierarchyNodeIds=[node_id])
    assert kept.status_code == 201, kept.text
    archived = api.client.post(
        f"{BASE}/hierarchy-nodes/{node_id}/archive", headers=_admin(api, world)
    )
    assert archived.status_code == 200, archived.text
    refused = _policy(api, world, hierarchyNodeIds=[node_id])
    assert refused.status_code == 422
    assert refused.json()["error"]["code"] == "invalid_hierarchy_node"
    body = {
        "name": kept.json()["name"],
        "licenceType": "FULL",
        "levels": {},
        "hierarchyNodeIds": [node_id],
    }
    still = api.client.put(
        f"{BASE}/policies/{kept.json()['id']}", json=body, headers=_admin(api, world)
    )
    assert still.status_code == 200, still.text
    assert still.json()["hierarchyNodeIds"] == [node_id]


def test_checklist_selection_by_id_department_and_tag(api, migrated_db, world):
    """FR-002-25, plan A18: checklists all, specific, by department or by tag."""
    tenant = world["a"]["tenant_id"]
    tag = _sql(
        migrated_db,
        tenant,
        "SELECT id FROM platform.tags WHERE tenant_id = %s ORDER BY id LIMIT 1",
        (tenant,),
    )[0][0]
    dept = api.client.post(
        f"{BASE}/departments", json={"name": f"Dept {new_id()[:6]}"}, headers=_admin(api, world)
    ).json()["id"]
    checklist = new_id()
    res = _policy(
        api,
        world,
        levels={"feat:checklists": "read"},
        checklistIds=[checklist],
        departmentIds=[dept],
        checklistTagIds=[tag],
    )
    assert res.status_code == 201, res.text
    body = res.json()
    assert (body["checklistIds"], body["departmentIds"], body["checklistTagIds"]) == (
        [checklist],
        [dept],
        [tag],
    )
    stored = _sql(
        migrated_db,
        tenant,
        "SELECT policy_payload FROM platform.policies WHERE id = %s",
        (body["id"],),
    )[0][0]
    assert stored["checklistTagIds"] == [tag]
    bad = _policy(api, world, checklistTagIds=[new_id()])
    assert bad.status_code == 422
    assert bad.json()["error"]["code"] == "invalid_tag"
