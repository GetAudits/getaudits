"""Locations API and hierarchy nodes (FR-001-10, 11, 15)."""

import pytest
from getaudits_shared.ids import new_id

URL = "/api/platform/locations"
OUT_KEYS = {
    "id",
    "companyId",
    "name",
    "code",
    "tags",
    "street",
    "city",
    "state",
    "postcode",
    "country",
    "latitude",
    "longitude",
    "timeZone",
    "hierarchyNodeId",
    "status",
    "createdAt",
    "updatedAt",
}


@pytest.fixture(scope="module")
def world(seed_factory):
    return seed_factory()


def body(world_tenant, **over):
    base = {
        "name": "New Site",
        "companyId": world_tenant["companies"][0],
        "tags": ["north", "cold", "north"],
        "street": "1 Main Road",
        "city": "Pune",
        "country": "India",
        "latitude": 18.52,
        "longitude": 73.85,
        "timeZone": "Asia/Kolkata",
        "hierarchyNodeId": world_tenant["root_node"],
    }
    return {**base, **over}


def test_list_shape_and_tenant_isolation(api, world):
    a, b = world["a"], world["b"]
    r = api.client.get(URL, headers=api.as_user(a, "admin"))
    assert r.status_code == 200, r.text
    items = r.json()["items"]
    assert set(items[0]) == OUT_KEYS
    ids = {i["id"] for i in items}
    assert set(a["locations"]) <= ids
    assert not ids & set(b["locations"])


def test_create_with_generated_code_tags_and_zone(api, world):
    a = world["a"]
    r = api.client.post(URL, json=body(a), headers=api.as_user(a, "admin"))
    assert r.status_code == 201, r.text
    out = r.json()
    assert out["code"].startswith(f"{a['code']}-LOC-")
    assert out["tags"] == ["north", "cold"]
    assert out["timeZone"] == "Asia/Kolkata"
    assert out["hierarchyNodeId"] == a["root_node"]


@pytest.mark.parametrize(
    "override",
    [
        {"timeZone": "Mars/Base"},
        {"timeZone": "../etc/passwd"},
        {"latitude": 91},
        {"latitude": -90.5},
        {"longitude": 180.5},
        {"name": ""},
        {"companyId": "nope"},
    ],
)
def test_bad_values_are_422(api, world, override):
    a = world["a"]
    r = api.client.post(URL, json=body(a, **override), headers=api.as_user(a, "admin"))
    assert r.status_code == 422, r.text


def test_unknown_or_foreign_refs_are_422(api, world):
    a, b = world["a"], world["b"]
    h = api.as_user(a, "admin")
    r = api.client.post(URL, json=body(a, companyId=b["companies"][0]), headers=h)
    assert r.json()["error"]["code"] == "unknown_company"
    r = api.client.post(URL, json=body(a, hierarchyNodeId=b["root_node"]), headers=h)
    assert r.json()["error"]["code"] == "unknown_hierarchy_node"
    r = api.client.post(URL, json=body(a, hierarchyNodeId=new_id()), headers=h)
    assert r.status_code == 422


def test_filters(api, world):
    a = world["a"]
    h = api.as_user(a, "admin")

    def ids(**params):
        r = api.client.get(URL, params=params, headers=h)
        assert r.status_code == 200, r.text
        return {i["id"] for i in r.json()["items"]}

    assert ids(company_id=a["companies"][1]) == {a["locations"][1]}
    assert ids(code="LOC-00002") == {a["locations"][1]}
    assert ids(search="Site Two") == {a["locations"][1]}
    assert ids(name="Site One") == {a["locations"][0]}
    assert ids(address="City Two") == {a["locations"][1]}
    assert set(a["locations"]) <= ids(tags=["demo"])
    assert ids(tags=["no-such-tag"]) == set()


def test_company_header_narrows_the_list(api, world):
    a = world["a"]
    h = api.as_user(a, "admin", company_id=a["companies"][0])
    items = api.client.get(URL, headers=h).json()["items"]
    assert {i["companyId"] for i in items} == {a["companies"][0]}
    other = api.client.get(URL, params={"company_id": a["companies"][1]}, headers=h).json()
    assert other["items"] == []


def test_update_and_archive(api, world):
    a = world["a"]
    h = api.as_user(a, "admin")
    created = api.client.post(URL, json=body(a, name="Change Me"), headers=h).json()
    url = f"{URL}/{created['id']}"
    r = api.client.put(url, json=body(a, name="Changed", timeZone="Europe/London"), headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["name"] == "Changed"
    assert r.json()["timeZone"] == "Europe/London"
    assert r.json()["code"] == created["code"]
    assert api.client.post(f"{url}/archive", headers=h).json()["status"] == 2
    archived = api.client.get(URL, params={"status": 2}, headers=h).json()["items"]
    assert created["id"] in {i["id"] for i in archived}


def test_duplicate_code_is_409(api, world):
    a = world["a"]
    r = api.client.post(
        URL, json=body(a, code=f"{a['code']}-LOC-00001"), headers=api.as_user(a, "admin")
    )
    assert r.status_code == 409


def test_create_in_archived_company_is_422(api, world):
    a = world["a"]
    h = api.as_user(a, "admin")
    company = api.client.post(
        "/api/platform/companies", json={"name": "Soon archived"}, headers=h
    ).json()
    api.client.post(f"/api/platform/companies/{company['id']}/archive", headers=h)
    r = api.client.post(URL, json=body(a, companyId=company["id"]), headers=h)
    assert r.json()["error"]["code"] == "company_archived"


def test_other_tenants_location_is_not_found(api, world):
    a, b = world["a"], world["b"]
    r = api.client.get(f"{URL}/{b['locations'][0]}", headers=api.as_user(a, "admin"))
    assert r.status_code == 404


def test_auditor_cannot_list_locations(api, world):
    r = api.client.get(URL, headers=api.as_user(world["a"], "auditor"))
    assert r.status_code == 403


def test_hierarchy_nodes(api, world):
    a = world["a"]
    h = api.as_user(a, "admin")
    nodes = api.client.get("/api/platform/hierarchy-nodes", headers=h).json()
    assert [n["id"] for n in nodes] == [a["root_node"]]
    assert nodes[0]["code"] == "GLOBAL"
    assert nodes[0]["hierarchyType"] == "ORGANISATION"
    none = api.client.get(
        "/api/platform/hierarchy-nodes", params={"hierarchy_type": "OTHER"}, headers=h
    )
    assert none.json() == []
    denied = api.client.get("/api/platform/hierarchy-nodes", headers=api.as_user(a, "auditor"))
    assert denied.status_code == 403
