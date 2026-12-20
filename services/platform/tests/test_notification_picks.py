"""Pick lists for notification settings (006 T26; FR-006-31, 35, 39).

`GET /notification-picks` serves the notifications remote's rule, custom notification and
broadcast editors: companies and locations in the caller's scope, every active person, role,
hierarchy level and department. It is gated on `notification_setting:portal:view` or
`distribution:portal:view`, because notification administrators need not hold user or role view
access.
"""

import pytest

BASE = "/api/platform"


@pytest.fixture(scope="module")
def world(seed_factory):
    return seed_factory()


def _picks(api, headers):
    return api.client.get(f"{BASE}/notification-picks", headers=headers)


def test_admin_gets_every_list(api, world):
    tenant = world["a"]
    res = _picks(api, api.as_user(tenant, "admin"))
    assert res.status_code == 200, res.text
    body = res.json()
    assert set(body) == {"companies", "locations", "users", "roles", "levels", "departments"}
    assert tenant["companies"][0] in {c["id"] for c in body["companies"]}
    assert tenant["locations"][0] in {loc["id"] for loc in body["locations"]}
    assert {"id", "name", "code", "companyId", "companyName"} <= set(body["locations"][0])
    assert tenant["users"]["admin"]["id"] in {p["id"] for p in body["users"]}
    assert {"id", "name"} <= set(body["roles"][0])
    assert world["b"]["users"]["admin"]["id"] not in {p["id"] for p in body["users"]}


def test_distribution_only_user_is_scoped_to_their_locations(api, world, schedules_user):
    tenant = world["a"]
    person = schedules_user(
        tenant,
        ("distribution:portal:view",),
        entity_ids=[tenant["companies"][1]],
        location_ids=[tenant["locations"][1]],
        feature="feat:distribution",
    )
    res = _picks(api, api.headers(person["sub"], tenant["tenant_id"]))
    assert res.status_code == 200, res.text
    body = res.json()
    assert [loc["id"] for loc in body["locations"]] == [tenant["locations"][1]]
    assert [c["id"] for c in body["companies"]] == [tenant["companies"][1]]
    # Recipients may be anyone active: a rule sends reports to people outside the scope too.
    assert tenant["users"]["admin"]["id"] in {p["id"] for p in body["users"]}


def test_notification_setting_view_is_enough(api, world, schedules_user):
    tenant = world["a"]
    person = schedules_user(
        tenant, ("notification_setting:portal:view",), feature="feat:notifications_admin"
    )
    res = _picks(api, api.headers(person["sub"], tenant["tenant_id"]))
    assert res.status_code == 200, res.text


def test_refused_without_notification_access(api, world, schedules_user):
    tenant = world["a"]
    other = schedules_user(tenant, ("schedule:portal:view",))
    res = _picks(api, api.headers(other["sub"], tenant["tenant_id"]))
    assert res.status_code == 403
    assert res.json()["error"]["code"] == "forbidden"
