"""What a schedule's author may pick (004 T11; FR-004-03; plan A6).

`GET /schedule-picks` serves the schedule wizard: active locations of one company inside the
caller's schedules scope, and the people they may assign. A schedule author needs neither
location nor user view access to use it.
"""

import pytest

BASE = "/api/platform"
CREATE = "schedule:portal:create"
OTHERS = "schedule:portal:others"


@pytest.fixture(scope="module")
def world(seed_factory):
    return seed_factory()


def _picks(api, headers, company_id):
    return api.client.get(
        f"{BASE}/schedule-picks", params={"companyId": company_id}, headers=headers
    )


def test_admin_gets_the_company_locations_and_active_people(api, world):
    tenant = world["a"]
    res = _picks(api, api.as_user(tenant, "admin"), tenant["companies"][0])
    assert res.status_code == 200, res.text
    body = res.json()
    assert [p["id"] for p in body["locations"]] == [tenant["locations"][0]]
    place = body["locations"][0]
    assert place["timeZone"] == "Asia/Kolkata"
    assert place["companyId"] == tenant["companies"][0]
    assert place["tags"] == ["demo"]
    # Codes and emails let the CSV import resolve rows (004 T14; plan A12).
    assert place["code"] == f"{tenant['code']}-LOC-00001"
    people = {p["id"]: p for p in body["users"]}
    assert tenant["users"]["admin"]["id"] in people
    assert tenant["users"]["auditor"]["id"] in people
    assert people[tenant["users"]["admin"]["id"]]["email"] == "admin.a@example.test"
    assert all(set(p) == {"id", "name", "email", "tags"} for p in body["users"])


def test_location_scope_limits_the_locations(api, world, schedules_user):
    tenant = world["a"]
    person = schedules_user(
        tenant,
        (CREATE,),
        entity_ids=[tenant["companies"][1]],
        location_ids=[tenant["locations"][1]],
    )
    headers = api.headers(person["sub"], tenant["tenant_id"])
    inside = _picks(api, headers, tenant["companies"][1])
    assert inside.status_code == 200, inside.text
    assert [p["id"] for p in inside.json()["locations"]] == [tenant["locations"][1]]
    outside = _picks(api, headers, tenant["companies"][0])
    assert outside.status_code == 200, outside.text
    assert outside.json()["locations"] == []


def test_without_others_only_the_caller_can_be_assigned(api, world, schedules_user):
    tenant = world["a"]
    alone = schedules_user(tenant, (CREATE,))
    res = _picks(api, api.headers(alone["sub"], tenant["tenant_id"]), tenant["companies"][0])
    assert res.status_code == 200, res.text
    assert [p["id"] for p in res.json()["users"]] == [alone["id"]]
    lead = schedules_user(tenant, (CREATE, OTHERS))
    res = _picks(api, api.headers(lead["sub"], tenant["tenant_id"]), tenant["companies"][0])
    assert {tenant["users"]["admin"]["id"], lead["id"]} <= {p["id"] for p in res.json()["users"]}


def test_refused_without_create_or_edit_on_schedules(api, world, schedules_user):
    tenant = world["a"]
    viewer = schedules_user(tenant, ("schedule:portal:view",))
    res = _picks(api, api.headers(viewer["sub"], tenant["tenant_id"]), tenant["companies"][0])
    assert res.status_code == 403
    assert res.json()["error"]["code"] == "forbidden"


def test_company_id_must_be_an_id(api, world):
    tenant = world["a"]
    res = _picks(api, api.as_user(tenant, "admin"), "not-an-id")
    assert res.status_code == 422
    assert res.json()["error"]["code"] == "invalid_company"


def test_other_tenant_company_gives_nothing(api, world):
    res = _picks(api, api.as_user(world["a"], "admin"), world["b"]["companies"][0])
    assert res.status_code == 200, res.text
    assert res.json()["locations"] == []


def test_reassigning_alone_is_enough(api, world, schedules_user):
    tenant = world["a"]
    mover = schedules_user(tenant, ("schedule:portal:reassign", OTHERS))
    res = _picks(api, api.headers(mover["sub"], tenant["tenant_id"]), tenant["companies"][0])
    assert res.status_code == 200, res.text
    assert tenant["users"]["admin"]["id"] in {p["id"] for p in res.json()["users"]}
