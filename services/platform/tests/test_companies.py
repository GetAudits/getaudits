"""Companies API (FR-001-10, 11; AC-001-07 through the API)."""

import pytest
from getaudits_shared.ids import new_id

URL = "/api/platform/companies"


@pytest.fixture(scope="module")
def world(seed_factory):
    return seed_factory()


def test_list_has_the_paging_shape_and_only_tenant_rows(api, world):
    a, b = world["a"], world["b"]
    r = api.client.get(URL, headers=api.as_user(a, "admin"))
    assert r.status_code == 200, r.text
    body = r.json()
    assert set(body) == {"items", "total", "totalPages", "page", "size"}
    ids = {c["id"] for c in body["items"]}
    assert set(a["companies"]) <= ids
    assert not ids & set(b["companies"])
    item = body["items"][0]
    assert set(item) == {
        "id",
        "name",
        "code",
        "description",
        "status",
        "createdAt",
        "updatedAt",
    }


def test_paging_splits_results(api, world):
    a = world["a"]
    h = api.as_user(a, "admin")
    first = api.client.get(URL, params={"page": 1, "size": 1}, headers=h).json()
    second = api.client.get(URL, params={"page": 2, "size": 1}, headers=h).json()
    assert first["size"] == 1
    assert first["total"] >= 2
    assert first["totalPages"] == first["total"]
    assert first["items"][0]["id"] != second["items"][0]["id"]


def test_size_over_100_is_422(api, world):
    r = api.client.get(URL, params={"size": 101}, headers=api.as_user(world["a"], "admin"))
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "validation_error"


@pytest.mark.parametrize("field", ["search", "name", "code"])
def test_filters(api, world, field):
    a = world["a"]
    value = "One" if field != "code" else "CO-00001"
    r = api.client.get(URL, params={field: value}, headers=api.as_user(a, "admin"))
    assert [c["id"] for c in r.json()["items"]] == [a["companies"][0]]


def test_like_wildcards_are_literal(api, world):
    r = api.client.get(URL, params={"search": "%"}, headers=api.as_user(world["a"], "admin"))
    assert r.json()["total"] == 0


def test_create_generates_a_code_and_logs(api, world):
    a = world["a"]
    r = api.client.post(URL, json={"name": "Fresh Co"}, headers=api.as_user(a, "admin"))
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["code"] == f"{a['code']}-CO-00003"
    assert body["status"] == 1
    assert body["createdAt"].endswith("Z") or body["createdAt"].endswith("+00:00")
    r2 = api.client.post(URL, json={"name": "Fresh Co 2"}, headers=api.as_user(a, "admin"))
    assert r2.json()["code"] == f"{a['code']}-CO-00004"


def test_duplicate_code_is_409(api, world):
    a = world["a"]
    h = api.as_user(a, "admin")
    r = api.client.post(URL, json={"name": "Dup", "code": f"{a['code']}-CO-00001"}, headers=h)
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "duplicate_code"


def test_same_code_in_another_tenant_is_allowed(api, world):
    a, b = world["a"], world["b"]
    code = f"SHARED-{new_id()[:6]}"
    for tenant in (a, b):
        r = api.client.post(
            URL, json={"name": "Shared", "code": code}, headers=api.as_user(tenant, "admin")
        )
        assert r.status_code == 201, r.text


def test_get_update_and_archive(api, world):
    a = world["a"]
    h = api.as_user(a, "admin")
    created = api.client.post(URL, json={"name": "Edit Me"}, headers=h).json()
    url = f"{URL}/{created['id']}"
    assert api.client.get(url, headers=h).json()["name"] == "Edit Me"
    updated = api.client.put(url, json={"name": "Edited", "description": "d"}, headers=h)
    assert updated.status_code == 200, updated.text
    assert updated.json()["name"] == "Edited"
    assert updated.json()["code"] == created["code"]
    archived = api.client.post(f"{url}/archive", headers=h)
    assert archived.json()["status"] == 2
    active_ids = {c["id"] for c in api.client.get(URL, headers=h).json()["items"]}
    archived_list = api.client.get(URL, params={"status": 2}, headers=h).json()["items"]
    assert created["id"] not in active_ids
    assert created["id"] in {c["id"] for c in archived_list}


def test_other_tenants_company_is_not_found(api, world):
    a, b = world["a"], world["b"]
    r = api.client.get(f"{URL}/{b['companies'][0]}", headers=api.as_user(a, "admin"))
    assert r.status_code == 404
    r = api.client.put(
        f"{URL}/{b['companies'][0]}", json={"name": "x"}, headers=api.as_user(a, "admin")
    )
    assert r.status_code == 404


def test_auditor_without_the_action_is_403(api, world):
    a = world["a"]
    h = api.as_user(a, "auditor")
    assert api.client.get(URL, headers=h).json()["error"]["code"] == "forbidden"
    r = api.client.post(URL, json={"name": "No"}, headers=h)
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "forbidden"


def test_scoped_user_sees_and_edits_only_the_entitled_company(api, world):
    a = world["a"]
    h = api.as_user(a, "scoped")
    items = api.client.get(URL, headers=h).json()["items"]
    assert [c["id"] for c in items] == [a["companies"][0]]
    r = api.client.get(f"{URL}/{a['companies'][1]}", headers=h)
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "out_of_scope"
    r = api.client.put(f"{URL}/{a['companies'][1]}", json={"name": "x"}, headers=h)
    assert r.json()["error"]["code"] == "out_of_scope"
    # The policy grants edit but not create or archive.
    assert api.client.post(URL, json={"name": "x"}, headers=h).status_code == 403
    r = api.client.post(f"{URL}/{a['companies'][0]}/archive", headers=h)
    assert r.json()["error"]["code"] == "forbidden"


def test_company_header_outside_entitlement_is_403(api, world):
    a, b = world["a"], world["b"]
    r = api.client.get(URL, headers=api.as_user(a, "scoped", company_id=a["companies"][1]))
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "company_not_entitled"
    r = api.client.get(URL, headers=api.as_user(a, "admin", company_id=b["companies"][0]))
    assert r.json()["error"]["code"] == "company_not_entitled"
    r = api.client.get(URL, headers=api.as_user(a, "admin", company_id="not-an-id"))
    assert r.status_code == 400
    ok = api.client.get(URL, headers=api.as_user(a, "scoped", company_id=a["companies"][0]))
    assert ok.status_code == 200


def test_validation_errors_are_422(api, world):
    h = api.as_user(world["a"], "admin")
    assert api.client.post(URL, json={"name": ""}, headers=h).status_code == 422
    assert (
        api.client.post(URL, json={"name": "x", "code": "bad code"}, headers=h).status_code == 422
    )
