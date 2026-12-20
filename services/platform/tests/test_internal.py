"""Platform internal function: recipients and one user (006 T2; plan A4, A20; FR-006-31, 35).

Recipients are resolved at send time from users, roles and the location's people at a level of
the location hierarchy; only active people with a current licence are returned, each once, and
row-level security keeps every lookup inside the caller's tenant.
"""

import asyncio
import json
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from getaudits_platform.internal_app import create_platform_internal_app
from getaudits_shared.ids import new_id
from psycopg import sql


@pytest.fixture(scope="module")
def tenants(seed_factory):
    return seed_factory()


@pytest.fixture(scope="module")
def client(migrated_db):
    app = create_platform_internal_app(database_url=migrated_db.app_url, open_timeout=5)
    loop = {"loop_factory": asyncio.SelectorEventLoop}
    with TestClient(app, backend_options=loop, raise_server_exceptions=False) as c:
        yield c


def _call(client, op, tenant_id, **args):
    return client.post("/invoke", json={"op": op, "tenant_id": tenant_id, "args": args}).json()


def _admin(migrated_db, tenant_id):
    conn = migrated_db.admin()
    conn.execute("BEGIN")
    conn.execute(sql.SQL("SET LOCAL app.tenant_id = {}").format(sql.Literal(tenant_id)))
    return conn


@pytest.fixture(scope="module")
def area(migrated_db, tenants):
    """Region R > area A; Site One sits on A. Region people: one active, one archived, one with
    an expired licence. Area person: one active."""
    t = tenants["a"]
    tid = t["tenant_id"]
    region_type, area_type, region, area_node = new_id(), new_id(), new_id(), new_id()
    people = {k: new_id() for k in ("lead", "gone", "expired", "area")}
    conn = _admin(migrated_db, tid)
    try:
        for type_id, kind in ((region_type, "region"), (area_type, "area")):
            conn.execute(
                "INSERT INTO platform.hierarchy_types (id, tenant_id, type, name)"
                " VALUES (%s, %s, %s, %s)",
                (type_id, tid, f"{kind}-{type_id[:6]}", kind.title()),
            )
        root_path = conn.execute(
            "SELECT path FROM platform.hierarchy_nodes WHERE id = %s", (t["root_node"],)
        ).fetchone()[0]
        for node, type_id, parent, path in (
            (region, region_type, t["root_node"], f"{root_path}{region}/"),
            (area_node, area_type, region, f"{root_path}{region}/{area_node}/"),
        ):
            conn.execute(
                "INSERT INTO platform.hierarchy_nodes (id, tenant_id, hierarchy_type_id,"
                " parent_id, name, code, path) VALUES (%s, %s, %s, %s, %s, %s, %s)",
                (node, tid, type_id, parent, f"Node {node[:6]}", f"N-{node[:8]}", path),
            )
        conn.execute(
            "UPDATE platform.locations SET hierarchy_node_id = %s WHERE id = %s",
            (area_node, t["locations"][0]),
        )
        past = datetime.now(UTC) - timedelta(days=1)
        for key, node, status, expires in (
            ("lead", region, 1, None),
            ("gone", region, 2, None),
            ("expired", region, 1, past),
            ("area", area_node, 1, None),
        ):
            conn.execute(
                "INSERT INTO platform.users (id, tenant_id, auth_subject, name, email,"
                " licence_type, hierarchy_node_id, status, licence_expires_at)"
                " VALUES (%s, %s, %s, %s, %s, 'LITE', %s, %s, %s)",
                (
                    people[key],
                    tid,
                    f"int-{people[key][:8]}",
                    f"Person {key}",
                    f"{key}.{people[key][:6]}@example.test",
                    node,
                    status,
                    expires,
                ),
            )
        conn.execute("COMMIT")
    finally:
        conn.close()
    return {"region_type": region_type, "area_type": area_type, "people": people}


def _ids(answer):
    assert answer["ok"] is True, answer
    return [r["id"] for r in answer["result"]]


def test_users_are_returned_once_with_name_and_email(client, tenants):
    t = tenants["a"]
    owner, auditor = t["users"]["owner"]["id"], t["users"]["auditor"]["id"]
    answer = _call(client, "recipients", t["tenant_id"], users=[owner, auditor, owner])
    assert sorted(_ids(answer)) == sorted([owner, auditor])
    row = next(r for r in answer["result"] if r["id"] == owner)
    assert set(row) == {"id", "name", "email"}
    assert row["email"].endswith("@example.test")


def test_roles_expand_to_their_active_members(client, tenants):
    t = tenants["a"]
    answer = _call(client, "recipients", t["tenant_id"], roles=[t["roles"]["Company One editor"]])
    assert t["users"]["scoped"]["id"] in _ids(answer)


def test_hierarchy_level_finds_people_on_that_level_above_the_location(client, tenants, area):
    t = tenants["a"]
    region = _call(
        client,
        "recipients",
        t["tenant_id"],
        location_id=t["locations"][0],
        hierarchy_level=area["region_type"],
    )
    assert _ids(region) == [area["people"]["lead"]]  # archived and expired people left out
    own = _call(
        client,
        "recipients",
        t["tenant_id"],
        location_id=t["locations"][0],
        hierarchy_level=area["area_type"],
    )
    assert _ids(own) == [area["people"]["area"]]
    elsewhere = _call(
        client,
        "recipients",
        t["tenant_id"],
        location_id=t["locations"][1],
        hierarchy_level=area["region_type"],
    )
    assert _ids(elsewhere) == []


def test_level_without_a_location_is_refused(client, tenants, area):
    answer = _call(
        client, "recipients", tenants["a"]["tenant_id"], hierarchy_level=area["region_type"]
    )
    assert answer["ok"] is False
    assert answer["error"]["code"] == "invalid_request"


def test_another_tenants_people_are_never_returned(client, tenants, area):
    a, b = tenants["a"], tenants["b"]
    answer = _call(
        client,
        "recipients",
        b["tenant_id"],
        users=[a["users"]["owner"]["id"]],
        roles=[a["roles"]["Company One editor"]],
        location_id=a["locations"][0],
        hierarchy_level=area["region_type"],
    )
    assert _ids(answer) == []


def test_one_user_and_refusals(client, tenants, area):
    a, b = tenants["a"], tenants["b"]
    owner = a["users"]["owner"]["id"]
    got = _call(client, "user", a["tenant_id"], user_id=owner)
    assert got["ok"] is True
    assert got["result"]["id"] == owner
    assert got["result"]["active"] is True
    gone = _call(client, "user", a["tenant_id"], user_id=area["people"]["gone"])
    assert gone["result"]["active"] is False
    other = _call(client, "user", b["tenant_id"], user_id=owner)
    assert other == {"ok": False, "error": {"code": "not_found", "message": "No such user."}}
    bad = _call(client, "user", a["tenant_id"], user_id="nope")
    assert bad["error"]["code"] == "invalid_request"


def test_user_names_the_manager_and_active_roles(migrated_db, client, tenants, area):
    """009 T3: approval levels may name the submitter's manager or limit to their roles."""
    a = tenants["a"]
    person, lead = area["people"]["area"], area["people"]["lead"]
    role = a["roles"]["Company One editor"]
    conn = _admin(migrated_db, a["tenant_id"])
    try:
        conn.execute(
            "UPDATE platform.users SET reports_to_user_id = %s WHERE id = %s", (lead, person)
        )
        conn.execute(
            "INSERT INTO platform.user_roles (tenant_id, user_id, role_id) VALUES (%s, %s, %s)"
            " ON CONFLICT DO NOTHING",
            (a["tenant_id"], person, role),
        )
        conn.execute("COMMIT")
    finally:
        conn.close()
    try:
        got = _call(client, "user", a["tenant_id"], user_id=person)["result"]
        assert (got["manager_id"], got["role_ids"]) == (lead, [role])
        alone = _call(client, "user", a["tenant_id"], user_id=lead)["result"]
        assert (alone["manager_id"], alone["role_ids"]) == (None, [])
    finally:
        # The module's other tests share these people: put them back.
        conn = _admin(migrated_db, a["tenant_id"])
        try:
            conn.execute(
                "UPDATE platform.users SET reports_to_user_id = NULL WHERE id = %s", (person,)
            )
            conn.execute(
                "DELETE FROM platform.user_roles WHERE user_id = %s AND role_id = %s",
                (person, role),
            )
            conn.execute("COMMIT")
        finally:
            conn.close()


def test_place_names_the_location_company_and_time_zone(client, tenants):
    """006 T7: actions copies authoritative names and the time zone when raising."""
    a, b = tenants["a"], tenants["b"]
    location = a["locations"][0]
    got = _call(client, "place", a["tenant_id"], location_id=location)
    assert got["ok"] is True, got
    place = got["result"]
    assert set(place) == {
        "location_id",
        "location_name",
        "location_code",
        "company_id",
        "company_name",
        "time_zone",
        "active",
        "address",
    }
    assert place["location_id"] == location
    # 006 T19: the report header shows the address; parts not set come back as None.
    assert set(place["address"]) == {"street", "city", "state", "postcode", "country"}
    assert place["active"] is True
    assert place["time_zone"]
    other = _call(client, "place", b["tenant_id"], location_id=location)
    assert other["error"]["code"] == "not_found"


def test_custom_fields_are_returned_by_id(client, migrated_db, tenants):
    t = tenants["a"]
    tid = t["tenant_id"]
    text, choice, archived = new_id(), new_id(), new_id()
    conn = _admin(migrated_db, tid)
    try:
        for fid, name, ftype, options, status in (
            (text, f"Cost {text[:6]}", "number", [], 1),
            (choice, f"Area {choice[:6]}", "single_choice", ["Kitchen", "Yard"], 1),
            (archived, f"Old {archived[:6]}", "text", [], 2),
        ):
            conn.execute(
                "INSERT INTO platform.custom_fields (id, tenant_id, field_name, field_type,"
                " options, mandatory, status) VALUES (%s, %s, %s, %s, %s::jsonb, true, %s)",
                (fid, tid, name, ftype, json.dumps(options), status),
            )
        conn.execute("COMMIT")
    finally:
        conn.close()
    got = _call(client, "custom_fields", tid, ids=[choice, text, archived, new_id()])
    assert got["ok"] is True, got
    by_id = {f["id"]: f for f in got["result"]}
    assert set(by_id) == {text, choice, archived}
    assert by_id[choice]["field_type"] == "single_choice"
    assert by_id[choice]["options"] == ["Kitchen", "Yard"]
    assert by_id[choice]["label"] == f"Area {choice[:6]}"
    assert by_id[archived]["active"] is False
    assert by_id[text]["active"] is True
    assert _call(client, "custom_fields", tenants["b"]["tenant_id"], ids=[text])["result"] == []


def test_audience_counts_everyone_roles_and_the_people_of_locations(client, tenants, area):
    """006 T25 (FR-006-39): broadcast audiences; only active people with a current licence."""
    t = tenants["a"]
    tid = t["tenant_id"]
    everyone = _call(client, "audience", tid)
    assert everyone["ok"] is True, everyone
    users = set(everyone["result"]["user_ids"])
    assert t["users"]["owner"]["id"] in users and area["people"]["lead"] in users
    assert area["people"]["gone"] not in users and area["people"]["expired"] not in users
    assert everyone["result"]["count"] == len(users)

    role = _call(client, "audience", tid, roles=[t["roles"]["Company One editor"]])
    assert t["users"]["scoped"]["id"] in role["result"]["user_ids"]
    assert area["people"]["lead"] not in role["result"]["user_ids"]

    # Site One sits on the area node under the region: both their people are its people.
    site = _call(client, "audience", tid, location_ids=[t["locations"][0]])
    assert sorted(site["result"]["user_ids"]) == sorted(
        [area["people"]["lead"], area["people"]["area"]]
    )
    elsewhere = _call(client, "audience", tid, location_ids=[t["locations"][1]])
    assert area["people"]["lead"] not in elsewhere["result"]["user_ids"]

    # One person: is this user in the audience?
    one = _call(
        client, "audience", tid, location_ids=[t["locations"][0]], user_id=area["people"]["area"]
    )
    assert one["result"] == {"user_ids": [area["people"]["area"]], "count": 1}
    out = _call(
        client,
        "audience",
        tid,
        roles=[t["roles"]["Company One editor"]],
        user_id=area["people"]["area"],
    )
    assert out["result"] == {"user_ids": [], "count": 0}

    # Another tenant's roles and locations match nobody there.
    b = tenants["b"]["tenant_id"]
    assert _call(client, "audience", b, location_ids=[t["locations"][0]])["result"]["count"] == 0
