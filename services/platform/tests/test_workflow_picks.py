"""Pick lists for workflows and approvals (009 T5; FR-009-01, 02, 05).

`GET /workflow-picks` serves the workflows remote: companies and locations in the caller's
scope, every active person, role and department. It is gated on `workflow:portal:view` or
`approval:portal:view`, because neither brings user or role view access.
"""

import pytest

BASE = "/api/platform"


@pytest.fixture(scope="module")
def world(seed_factory):
    return seed_factory()


def _picks(api, headers):
    return api.client.get(f"{BASE}/workflow-picks", headers=headers)


def test_admin_gets_every_list(api, world):
    tenant = world["a"]
    res = _picks(api, api.as_user(tenant, "admin"))
    assert res.status_code == 200, res.text
    body = res.json()
    assert set(body) == {"companies", "locations", "users", "roles", "departments"}
    assert tenant["companies"][0] in {c["id"] for c in body["companies"]}
    assert tenant["locations"][0] in {loc["id"] for loc in body["locations"]}
    assert {"id", "name", "code", "companyId", "companyName"} <= set(body["locations"][0])
    assert tenant["users"]["admin"]["id"] in {p["id"] for p in body["users"]}
    assert {"id", "name"} <= set(body["roles"][0])
    # Nothing from another tenant (AC-009-10).
    assert world["b"]["users"]["admin"]["id"] not in {p["id"] for p in body["users"]}
    assert world["b"]["locations"][0] not in {loc["id"] for loc in body["locations"]}


def test_approver_is_scoped_to_their_locations(api, world, schedules_user):
    tenant = world["a"]
    person = schedules_user(
        tenant,
        ("approval:portal:view", "approval:portal:edit"),
        entity_ids=[tenant["companies"][1]],
        location_ids=[tenant["locations"][1]],
        feature="feat:approvals",
    )
    res = _picks(api, api.headers(person["sub"], tenant["tenant_id"]))
    assert res.status_code == 200, res.text
    body = res.json()
    assert [loc["id"] for loc in body["locations"]] == [tenant["locations"][1]]
    assert [c["id"] for c in body["companies"]] == [tenant["companies"][1]]
    # Approvers may sit outside the scope: every active person is named.
    assert tenant["users"]["admin"]["id"] in {p["id"] for p in body["users"]}


def test_workflow_view_is_enough(api, world, schedules_user):
    tenant = world["a"]
    person = schedules_user(tenant, ("workflow:portal:view",), feature="feat:workflows")
    res = _picks(api, api.headers(person["sub"], tenant["tenant_id"]))
    assert res.status_code == 200, res.text


def test_refused_without_workflow_or_approval_access(api, world, schedules_user):
    tenant = world["a"]
    other = schedules_user(tenant, ("schedule:portal:view",))
    res = _picks(api, api.headers(other["sub"], tenant["tenant_id"]))
    assert res.status_code == 403
    assert res.json()["error"]["code"] == "forbidden"
