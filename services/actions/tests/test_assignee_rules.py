"""Assignee rules (006 T6; FR-006-20, FR-006-24; plan A9)."""

import pytest
from getaudits_actions.access import SETTINGS_VIEW
from getaudits_shared.ids import new_id

BASE = "/api/actions/assignee-rules"
ADA = {"userId": "1" * 32, "name": "Ada Lovelace"}
SAM = {"email": "Sam@Example.com", "name": "Sam Contractor"}


def body(**over) -> dict:
    data = {
        "name": "Site leads",
        "ruleType": "location",
        "locationIds": [new_id()],
        "assignees": [ADA],
    }
    data.update(over)
    return data


def create(api, h, **over) -> dict:
    r = api.client.post(BASE, json=body(**over), headers=h)
    assert r.status_code == 201, r.text
    return r.json()


def test_create_with_a_person_and_a_third_party(api, tenant):
    h = api.as_user(tenant)
    made = create(api, h, assignees=[ADA, SAM])
    assert made["assignees"][1] == {
        "userId": None,
        "email": "sam@example.com",
        "name": "Sam Contractor",
    }
    assert made["status"] == "active"
    assert made["isDefault"] is False
    assert api.client.get(f"{BASE}/{made['id']}", headers=h).json() == made


def test_list_filters_by_type_and_status(api, tenant):
    h = api.as_user(tenant)
    location = create(api, h)
    checklist = create(
        api, h, name="Kitchen", ruleType="checklist", locationIds=[], checklistIds=[new_id()]
    )
    page = api.client.get(BASE, params={"ruleType": "checklist"}, headers=h).json()
    assert [r["id"] for r in page["items"]] == [checklist["id"]]
    api.client.post(f"{BASE}/{location['id']}/archive", headers=h)
    assert api.client.get(BASE, headers=h).json()["total"] == 1
    archived = api.client.get(BASE, params={"status": "archived"}, headers=h).json()
    assert [r["id"] for r in archived["items"]] == [location["id"]]


def test_edit_archive_restore_and_change_log(api, tenant):
    h = api.as_user(tenant)
    made = create(api, h)
    r = api.client.put(f"{BASE}/{made['id']}", json=body(name="Leads", assignees=[SAM]), headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["name"] == "Leads"
    assert api.client.post(f"{BASE}/{made['id']}/archive", headers=h).json()["status"] == "archived"
    r = api.client.put(f"{BASE}/{made['id']}", json=body(), headers=h)
    assert r.json()["error"]["code"] == "archived"
    assert api.client.post(f"{BASE}/{made['id']}/restore", headers=h).json()["status"] == "active"
    log = api.client.get(f"{BASE}/{made['id']}/activity", headers=h).json()
    assert [a["action"] for a in log["items"]] == ["restore", "archive", "update", "create"]
    assert api.client.get(f"{BASE}/activity", headers=h).json()["total"] == 4


def test_the_default_rule_moves_and_cannot_be_archived(api, tenant):
    h = api.as_user(tenant)
    first, second = create(api, h), create(api, h, name="Fallback")
    assert api.client.post(f"{BASE}/{first['id']}/make-default", headers=h).json()["isDefault"]
    api.client.post(f"{BASE}/{second['id']}/make-default", headers=h)
    assert api.client.get(f"{BASE}/{first['id']}", headers=h).json()["isDefault"] is False
    r = api.client.post(f"{BASE}/{second['id']}/archive", headers=h)
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "default_cannot_archive"


@pytest.mark.parametrize(
    "change",
    [
        {"assignees": []},
        {"assignees": [{"name": "Nobody"}]},
        {"assignees": [{"userId": "1" * 32, "email": "a@b.c", "name": "Both"}]},
        {"assignees": [ADA, ADA]},
        {"assignees": [{"email": "not-an-email", "name": "X"}]},
        {"ruleType": "location", "locationIds": []},
        {"ruleType": "checklist", "locationIds": [], "checklistIds": []},
        {"ruleType": "checklist_location", "checklistIds": [new_id()], "locationIds": []},
        {"ruleType": "location", "checklistIds": [new_id()]},
        {"ruleType": "somewhere"},
    ],
)
def test_invalid_rules_are_refused(api, tenant, change):
    r = api.client.post(BASE, json=body(**change), headers=api.as_user(tenant))
    assert r.status_code == 422


def test_rules_need_settings_permissions(api, tenant):
    viewer = api.as_user(tenant, [SETTINGS_VIEW])
    assert api.client.get(BASE, headers=viewer).status_code == 200
    assert api.client.post(BASE, json=body(), headers=viewer).status_code == 403


def test_most_specific_rule_wins_then_the_default(api, tenant):
    """FR-006-24 and plan A9."""
    h = api.as_user(tenant)
    checklist, location = new_id(), new_id()
    default = create(api, h, name="Everyone else", ruleType="ad_hoc", locationIds=[])
    api.client.post(f"{BASE}/{default['id']}/make-default", headers=h)
    by_location = create(api, h, name="Site", locationIds=[location])
    by_checklist = create(
        api, h, name="Checklist", ruleType="checklist", locationIds=[], checklistIds=[checklist]
    )
    both = create(
        api,
        h,
        name="Both",
        ruleType="checklist_location",
        locationIds=[location],
        checklistIds=[checklist],
    )
    ad_hoc = create(api, h, name="Ad hoc at the site", ruleType="ad_hoc", locationIds=[location])

    def match(**params) -> str | None:
        r = api.client.get(f"{BASE}/match", params=params, headers=h)
        assert r.status_code == 200, r.text
        return r.json()["id"] if r.json() else None

    assert match(checklistId=checklist, locationId=location) == both["id"]
    assert match(checklistId=checklist, locationId=new_id()) == by_checklist["id"]
    assert match(checklistId=new_id(), locationId=location) == by_location["id"]
    assert match(checklistId=new_id(), locationId=new_id()) == default["id"]
    # An ad hoc action has no checklist: an ad hoc rule for its place comes first.
    assert match(locationId=location) == ad_hoc["id"]
    api.client.post(f"{BASE}/{ad_hoc['id']}/archive", headers=h)
    # The default is itself an ad hoc rule for every location, so it still ranks first.
    assert match(locationId=location) == default["id"]
    api.client.post(f"{BASE}/{both['id']}/archive", headers=h)
    assert match(checklistId=checklist, locationId=location) == by_checklist["id"]


def test_matching_needs_a_location(api, tenant):
    r = api.client.get(f"{BASE}/match", headers=api.as_user(tenant))
    assert r.status_code == 422


def test_search_finds_by_name_and_reads_wildcards_as_text(api, tenant):
    h = api.as_user(tenant)
    create(api, h, name="Site leads")
    create(api, h, name="50% on call")

    def found(search: str) -> list[str]:
        r = api.client.get(BASE, params={"search": search}, headers=h)
        assert r.status_code == 200, r.text
        assert r.json()["total"] == len(r.json()["items"])
        return [c["name"] for c in r.json()["items"]]

    assert found("LEADS") == ["Site leads"]
    assert found("50%") == ["50% on call"]
    assert found("O'Brien") == []
