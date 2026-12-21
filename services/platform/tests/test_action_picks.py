"""Pick lists for raising an action (006 T13; FR-006-01, 02, 20).

`GET /action-picks` serves the Create action dialog: the active locations of one company the
caller may raise actions at, and the active people they may assign. It is gated on
`action:portal:create`, because people who raise actions need not hold location or user view
access.
"""

import pytest
from getaudits_shared.ids import new_id
from psycopg import sql
from psycopg.types.json import Jsonb

BASE = "/api/platform"
CREATE = "action:portal:create"


@pytest.fixture(scope="module")
def world(seed_factory):
    return seed_factory()


@pytest.fixture
def actions_user(schedules_user):
    def make(tenant, grants, *, entity_ids=(), location_ids=()):
        return schedules_user(
            tenant, grants, entity_ids=entity_ids, location_ids=location_ids, feature="feat:actions"
        )

    return make


def _picks(api, headers, company_id):
    return api.client.get(f"{BASE}/action-picks", params={"companyId": company_id}, headers=headers)


def test_admin_gets_the_company_locations_and_everyone_active(api, world):
    tenant = world["a"]
    res = _picks(api, api.as_user(tenant, "admin"), tenant["companies"][0])
    assert res.status_code == 200, res.text
    body = res.json()
    assert tenant["locations"][0] in {p["id"] for p in body["locations"]}
    assert all(p["companyId"] == tenant["companies"][0] for p in body["locations"])
    assert {"id", "name", "code", "timeZone", "companyId", "tags"} <= set(body["locations"][0])
    assert tenant["users"]["admin"]["id"] in {p["id"] for p in body["users"]}


def test_scope_limits_locations_but_anyone_active_can_be_assigned(api, world, actions_user):
    tenant = world["a"]
    person = actions_user(
        tenant,
        (CREATE,),
        entity_ids=[tenant["companies"][1]],
        location_ids=[tenant["locations"][1]],
    )
    headers = api.headers(person["sub"], tenant["tenant_id"])
    inside = _picks(api, headers, tenant["companies"][1])
    assert inside.status_code == 200, inside.text
    assert [p["id"] for p in inside.json()["locations"]] == [tenant["locations"][1]]
    # Assigning other people is what raising an action is for (FR-006-01).
    assert tenant["users"]["admin"]["id"] in {p["id"] for p in inside.json()["users"]}
    assert _picks(api, headers, tenant["companies"][0]).json()["locations"] == []


def test_picks_refused_without_create(api, world, actions_user):
    tenant = world["a"]
    viewer = actions_user(tenant, ("action:portal:view",))
    res = _picks(api, api.headers(viewer["sub"], tenant["tenant_id"]), tenant["companies"][0])
    assert res.status_code == 403
    assert res.json()["error"]["code"] == "forbidden"


def test_company_must_be_an_id_and_other_tenants_give_nothing(api, world):
    tenant = world["a"]
    bad = _picks(api, api.as_user(tenant, "admin"), "nope")
    assert bad.status_code == 422
    assert bad.json()["error"]["code"] == "invalid_company"
    other = _picks(api, api.as_user(tenant, "admin"), world["b"]["companies"][0])
    assert other.status_code == 200, other.text
    assert other.json()["locations"] == []
    assert world["b"]["users"]["admin"]["id"] not in {p["id"] for p in other.json()["users"]}


def _field(db, tenant, name, *, field_type="text", options=(), status=1):
    fid = new_id()
    with db.admin() as conn, conn.transaction():
        conn.execute(
            sql.SQL("SET LOCAL app.tenant_id = {}").format(sql.Literal(tenant["tenant_id"]))
        )
        conn.execute(
            "INSERT INTO platform.custom_fields (id, tenant_id, field_name, display_name,"
            " field_type, options, mandatory, status) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
            (
                fid,
                tenant["tenant_id"],
                name,
                f"{name} shown",
                field_type,
                Jsonb(list(options)),
                False,
                status,
            ),
        )
    return fid


def test_field_ids_return_the_active_definitions_asked_for(api, migrated_db, world):
    """A configuration names custom fields by id (FR-006-23); the dialog shows them."""
    tenant = world["a"]
    shift = _field(
        migrated_db, tenant, "shift", field_type="single_choice", options=("Day", "Night")
    )
    gone = _field(migrated_db, tenant, "old", status=2)
    _field(migrated_db, tenant, "unasked")
    res = api.client.get(
        f"{BASE}/action-picks",
        params={"companyId": tenant["companies"][0], "fieldIds": [shift, gone]},
        headers=api.as_user(tenant, "admin"),
    )
    assert res.status_code == 200, res.text
    fields = res.json()["fields"]
    assert [f["id"] for f in fields] == [shift]
    assert fields[0]["fieldType"] == "single_choice"
    assert fields[0]["options"] == ["Day", "Night"]
    assert fields[0]["displayName"] == "shift shown"
    bad = api.client.get(
        f"{BASE}/action-picks",
        params={"companyId": tenant["companies"][0], "fieldIds": ["x"]},
        headers=api.as_user(tenant, "admin"),
    )
    assert bad.status_code == 422
    assert _picks(api, api.as_user(tenant, "admin"), tenant["companies"][0]).json()["fields"] == []


# Action settings (006 T15; FR-006-23, 24): the configuration editor and the assignee rules
# screen pick locations across companies, people and custom fields. Gated on settings view.

SETTINGS_VIEW = "action_setting:portal:view"


def _setting_picks(api, headers):
    return api.client.get(f"{BASE}/action-setting-picks", headers=headers)


def test_settings_admin_gets_locations_of_every_company_people_and_fields(api, world):
    tenant = world["a"]
    res = _setting_picks(api, api.as_user(tenant, "admin"))
    assert res.status_code == 200, res.text
    body = res.json()
    companies = {p["companyId"] for p in body["locations"]}
    assert {tenant["companies"][0], tenant["companies"][1]} <= companies
    assert {"id", "name", "code", "timeZone", "companyId", "companyName", "tags"} <= set(
        body["locations"][0]
    )
    assert tenant["users"]["admin"]["id"] in {p["id"] for p in body["users"]}
    assert isinstance(body["fields"], list)


def test_settings_scope_limits_locations(api, world, schedules_user):
    tenant = world["a"]
    person = schedules_user(
        tenant,
        (SETTINGS_VIEW,),
        entity_ids=[tenant["companies"][1]],
        location_ids=[tenant["locations"][1]],
        feature="feat:action_settings",
    )
    res = _setting_picks(api, api.headers(person["sub"], tenant["tenant_id"]))
    assert res.status_code == 200, res.text
    assert [p["id"] for p in res.json()["locations"]] == [tenant["locations"][1]]


def test_setting_picks_refused_without_settings_view(api, world, actions_user):
    tenant = world["a"]
    raiser = actions_user(tenant, (CREATE,))
    res = _setting_picks(api, api.headers(raiser["sub"], tenant["tenant_id"]))
    assert res.status_code == 403
    assert res.json()["error"]["code"] == "forbidden"


# Action schedules (009 T24; FR-009-29): the schedule editor picks a location in scope of
# adding or changing schedules, and people. Gated on schedule create or edit.


def _schedule_picks(api, headers):
    return api.client.get(f"{BASE}/action-schedule-picks", headers=headers)


def test_schedule_editors_get_locations_in_their_scope_and_people(api, world, schedules_user):
    tenant = world["a"]
    person = schedules_user(
        tenant,
        ("action_schedule:portal:edit",),
        entity_ids=[tenant["companies"][1]],
        location_ids=[tenant["locations"][1]],
        feature="feat:action_schedules",
    )
    res = _schedule_picks(api, api.headers(person["sub"], tenant["tenant_id"]))
    assert res.status_code == 200, res.text
    body = res.json()
    assert [p["id"] for p in body["locations"]] == [tenant["locations"][1]]
    assert body["locations"][0]["companyName"]
    assert tenant["users"]["admin"]["id"] in {p["id"] for p in body["users"]}
    assert "fields" not in body


def test_schedule_picks_refused_to_viewers(api, world, schedules_user):
    tenant = world["a"]
    viewer = schedules_user(
        tenant, ("action_schedule:portal:view",), feature="feat:action_schedules"
    )
    res = _schedule_picks(api, api.headers(viewer["sub"], tenant["tenant_id"]))
    assert res.status_code == 403
    assert res.json()["error"]["code"] == "forbidden"
