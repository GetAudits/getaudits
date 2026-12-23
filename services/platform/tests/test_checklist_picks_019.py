"""People and roles a checklist author may name on a question (019 T4; FR-019-05).

`GET /checklist-picks` serves the builder's "When it fails" settings: every active person and
role in the tenant, names only. It is gated on `checklist:portal:edit`, because authors need not
hold user or role view access.
"""

import pytest

BASE = "/api/platform"


@pytest.fixture(scope="module")
def world(seed_factory):
    return seed_factory()


def _picks(api, headers):
    return api.client.get(f"{BASE}/checklist-picks", headers=headers)


def test_an_author_gets_people_and_roles_of_their_tenant_only(api, world, schedules_user):
    tenant = world["a"]
    author = schedules_user(tenant, ("checklist:portal:edit",), feature="feat:checklists")
    res = _picks(api, api.headers(author["sub"], tenant["tenant_id"]))
    assert res.status_code == 200, res.text
    body = res.json()
    assert set(body) == {"users", "roles"}
    ids = {p["id"] for p in body["users"]}
    assert tenant["users"]["admin"]["id"] in ids
    assert world["b"]["users"]["admin"]["id"] not in ids
    assert set(body["users"][0]) == {"id", "name"}  # names only, no addresses
    assert {"id", "name"} == set(body["roles"][0])


def test_refused_without_checklist_edit(api, world, schedules_user):
    tenant = world["a"]
    viewer = schedules_user(tenant, ("checklist:portal:view",), feature="feat:checklists")
    res = _picks(api, api.headers(viewer["sub"], tenant["tenant_id"]))
    assert res.status_code == 403
    assert res.json()["error"]["code"] == "forbidden"
