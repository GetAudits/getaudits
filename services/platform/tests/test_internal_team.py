"""Platform internal `team` and location regions for the management view (009 T11; FR-009-14,
16; plan A9)."""

import asyncio

import pytest
from fastapi.testclient import TestClient
from getaudits_platform.internal_app import create_platform_internal_app
from getaudits_shared.ids import new_id


@pytest.fixture(scope="module")
def tenants(seed_factory):
    return seed_factory()


@pytest.fixture(scope="module")
def client(migrated_db):
    app = create_platform_internal_app(database_url=migrated_db.app_url, open_timeout=5)
    loop = {"loop_factory": asyncio.SelectorEventLoop}
    with TestClient(app, backend_options=loop, raise_server_exceptions=False) as c:
        yield c


def call(client, tenant_id, op, **args):
    return client.post("/invoke", json={"op": op, "tenant_id": tenant_id, "args": args}).json()


@pytest.fixture(scope="module")
def regions(migrated_db, tenants):
    """Tenant A gets a Region spine with a North node; one location and the admin move there,
    and the auditor and the multi user report to the admin; the scoped user (archived) too."""
    a = tenants["a"]
    t = a["tenant_id"]
    users = {kind: u["id"] for kind, u in a["users"].items()}
    with migrated_db.admin() as conn, conn.transaction():
        conn.execute(f"SET LOCAL app.tenant_id = '{t}'")
        root = conn.execute(
            "SELECT id FROM platform.hierarchy_nodes WHERE tenant_id = %s AND code = 'GLOBAL'",
            (t,),
        ).fetchone()[0]
        conn.execute(
            "UPDATE platform.hierarchy_types SET is_analytics_spine = false WHERE tenant_id = %s",
            (t,),
        )
        kind, north = new_id(), new_id()
        conn.execute(
            "INSERT INTO platform.hierarchy_types (id, tenant_id, type, name, is_analytics_spine)"
            " VALUES (%s, %s, 'REGION', 'Region', true)",
            (kind, t),
        )
        conn.execute(
            "INSERT INTO platform.hierarchy_nodes (id, tenant_id, hierarchy_type_id, parent_id,"
            " name, code, path) VALUES (%s, %s, %s, %s, 'North', %s, %s)",
            # A path is the parent's path plus the node's own id; the root's path is "/".
            (north, t, kind, root, f"N-{north[:6]}", f"/{north}/"),
        )
        conn.execute(
            "UPDATE platform.locations SET hierarchy_node_id = %s WHERE id = %s",
            (north, a["locations"][0]),
        )
        conn.execute(
            "UPDATE platform.users SET hierarchy_node_id = %s WHERE id = %s",
            (north, users["admin"]),
        )
        conn.execute(
            "UPDATE platform.users SET reports_to_user_id = %s WHERE id = ANY(%s)",
            (users["admin"], [users["auditor"], users["multi"], users["scoped"]]),
        )
        conn.execute("UPDATE platform.users SET status = 2 WHERE id = %s", (users["scoped"],))
    return {"north": north, "users": users}


def test_team_lists_managers_with_their_region_and_direct_reports(client, tenants, regions):
    users = regions["users"]
    got = call(client, tenants["a"]["tenant_id"], "team")
    assert got["ok"] is True, got
    assert got["result"]["managers"] == [
        {
            "id": users["admin"],
            "name": "Demo admin A",
            "region": {"id": regions["north"], "name": "North"},
            # Archived people are not in the team.
            "teamIds": sorted([users["auditor"], users["multi"]]),
        }
    ]


def test_locations_carry_their_region(client, tenants, regions):
    a = tenants["a"]
    rows = call(client, a["tenant_id"], "locations")["result"]["locations"]
    by_id = {r["id"]: r["region"] for r in rows}
    assert by_id[a["locations"][0]] == {"id": regions["north"], "name": "North"}
    # The other location's node (the root) is above the spine level: no region.
    assert by_id[a["locations"][1]] is None


def test_team_stays_in_the_tenant(client, tenants, regions):
    got = call(client, tenants["b"]["tenant_id"], "team")
    assert got["result"]["managers"] == []


def test_users_without_a_role(client, migrated_db, tenants, regions):
    """009 T12 (FR-009-17): an active person with no role is listed; archived people are not."""
    a = tenants["a"]
    owner = a["users"]["owner"]["id"]
    with migrated_db.admin() as conn, conn.transaction():
        conn.execute(f"SET LOCAL app.tenant_id = '{a['tenant_id']}'")
        conn.execute("DELETE FROM platform.user_roles WHERE user_id = %s", (owner,))
    got = call(client, a["tenant_id"], "users_without_role")["result"]["users"]
    assert got == [{"id": owner, "name": "Demo owner A"}]
    assert call(client, tenants["b"]["tenant_id"], "users_without_role")["result"]["users"] == []


def test_a_location_under_a_child_of_the_root_is_in_the_root_region(client, migrated_db, tenants):
    """CodeAnt on #412: the root's id is not in its descendants' paths, but its path "/" is a
    prefix of every path, so the default Organisation spine puts every location in the root."""
    b = tenants["b"]
    t = b["tenant_id"]
    child = new_id()
    with migrated_db.admin() as conn, conn.transaction():
        conn.execute(f"SET LOCAL app.tenant_id = '{t}'")
        root = conn.execute(
            "SELECT id FROM platform.hierarchy_nodes WHERE tenant_id = %s AND code = 'GLOBAL'",
            (t,),
        ).fetchone()[0]
        kind = new_id()
        conn.execute(
            "INSERT INTO platform.hierarchy_types (id, tenant_id, type, name, is_analytics_spine)"
            " VALUES (%s, %s, 'SITE', 'Site', false)",
            (kind, t),
        )
        conn.execute(
            "INSERT INTO platform.hierarchy_nodes (id, tenant_id, hierarchy_type_id, parent_id,"
            " name, code, path) VALUES (%s, %s, %s, %s, 'Child', %s, %s)",
            (child, t, kind, root, f"C-{child[:6]}", f"/{child}/"),
        )
        conn.execute(
            "UPDATE platform.locations SET hierarchy_node_id = %s WHERE id = %s",
            (child, b["locations"][0]),
        )
    got = call(client, t, "locations", ids=[b["locations"][0]], status="all")
    assert got["ok"] is True, got
    [location] = got["result"]["locations"]
    assert location["region"] == {"id": root, "name": "Global Root"}
