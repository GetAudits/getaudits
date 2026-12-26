"""Action configurations (006 T6; FR-006-04, FR-006-23; BR-006-04; plan A6, A9)."""

import pytest
from getaudits_actions.access import SETTINGS_ARCHIVE, SETTINGS_CREATE, SETTINGS_EDIT, SETTINGS_VIEW
from getaudits_shared.ids import new_id

BASE = "/api/actions/configurations"


def settings(**over) -> dict:
    body = {
        "priorityChoices": [
            {
                "id": "high",
                "label": "High",
                "color": "#c62828",
                "dueInValue": 1,
                "dueInUnit": "days",
            },
            {
                "id": "low",
                "label": "Low",
                "color": "#2e7d32",
                "dueInValue": 2,
                "dueInUnit": "weeks",
                "isDefault": True,
            },
        ],
        "evidenceRequirements": ["photo"],
        "resolutionRequirements": ["root_cause"],
    }
    body.update(over)
    return body


def body(**over) -> dict:
    data = {
        "name": "Safety findings",
        "actionType": "Corrective",
        "description": "Fix what the audit found",
        "applyMode": "on_failure",
        "scope": "all",
        "settings": settings(),
    }
    data.update(over)
    return data


def create(api, h, **over) -> dict:
    r = api.client.post(BASE, json=body(**over), headers=h)
    assert r.status_code == 201, r.text
    return r.json()


def test_create_read_and_list(api, tenant):
    h = api.as_user(tenant)
    made = create(api, h)
    assert made["version"] == 1
    assert made["status"] == "active"
    assert made["isDefault"] is False
    assert made["priorityLevels"] == 2
    assert made["createdByName"] == "Ada Lovelace"
    assert made["settings"]["priorityChoices"][1]["isDefault"] is True
    got = api.client.get(f"{BASE}/{made['id']}", headers=h).json()
    assert got == made
    page = api.client.get(BASE, headers=h).json()
    assert [c["id"] for c in page["items"]] == [made["id"]]


def test_ensure_default_is_idempotent_and_follows_q12(api, tenant):
    h = api.as_user(tenant, [SETTINGS_VIEW])
    first = api.client.post(f"{BASE}/ensure-default", headers=h)
    second = api.client.post(f"{BASE}/ensure-default", headers=h)
    assert first.status_code == second.status_code == 200
    assert first.json()["id"] == second.json()["id"]
    made = first.json()
    assert made["isDefault"] is True
    assert made["applyMode"] == "manual"
    labels = [
        (p["label"], p["dueInValue"], p["isDefault"]) for p in made["settings"]["priorityChoices"]
    ]
    assert labels == [("High", 1, False), ("Medium", 3, True), ("Low", 7, False)]
    assert made["settings"]["resolutionRequirements"] == ["root_cause", "resolution_summary"]
    assert made["settings"]["repeatDetectionRules"]["enabled"] is False
    assert api.client.get(BASE, headers=h).json()["total"] == 1


def test_an_edit_makes_a_new_version_and_keeps_the_old_one(api, tenant):
    """BR-006-04: actions keep the version they were raised under."""
    h = api.as_user(tenant)
    made = create(api, h)
    r = api.client.put(f"{BASE}/{made['id']}", json=body(name="Safety v2", version=1), headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["version"] == 2
    assert r.json()["updatedByName"] == "Ada Lovelace"
    old = api.client.get(f"{BASE}/{made['id']}/versions/1", headers=h).json()
    assert old["name"] == "Safety findings"
    assert api.client.get(f"{BASE}/{made['id']}/versions/2", headers=h).json()["name"] == (
        "Safety v2"
    )
    assert api.client.get(f"{BASE}/{made['id']}/versions/3", headers=h).status_code == 404


def test_a_stale_edit_is_refused(api, tenant):
    h = api.as_user(tenant)
    made = create(api, h)
    assert (
        api.client.put(f"{BASE}/{made['id']}", json=body(version=1), headers=h).status_code == 200
    )
    r = api.client.put(f"{BASE}/{made['id']}", json=body(version=1), headers=h)
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "version_conflict"


def test_default_cannot_be_archived_but_others_can_and_come_back(api, tenant):
    h = api.as_user(tenant)
    default = api.client.post(f"{BASE}/ensure-default", headers=h).json()
    r = api.client.post(f"{BASE}/{default['id']}/archive", headers=h)
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "default_cannot_archive"
    other = create(api, h)
    archived = api.client.post(f"{BASE}/{other['id']}/archive", headers=h).json()
    assert archived["status"] == "archived"
    assert api.client.get(BASE, headers=h).json()["total"] == 1
    assert api.client.get(BASE, params={"status": "archived"}, headers=h).json()["total"] == 1
    r = api.client.put(f"{BASE}/{other['id']}", json=body(version=1), headers=h)
    assert r.json()["error"]["code"] == "archived"
    restored = api.client.post(f"{BASE}/{other['id']}/restore", headers=h).json()
    assert restored["status"] == "active"


def test_make_default_moves_the_default(api, tenant):
    h = api.as_user(tenant)
    old = api.client.post(f"{BASE}/ensure-default", headers=h).json()
    new = create(api, h)
    moved = api.client.post(f"{BASE}/{new['id']}/make-default", headers=h).json()
    assert moved["isDefault"] is True
    assert api.client.get(f"{BASE}/{old['id']}", headers=h).json()["isDefault"] is False
    assert api.client.post(f"{BASE}/ensure-default", headers=h).json()["id"] == new["id"]


def test_names_are_unique_among_active_configurations(api, tenant):
    h = api.as_user(tenant)
    create(api, h)
    r = api.client.post(BASE, json=body(name="SAFETY findings "), headers=h)
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "name_taken"


@pytest.mark.parametrize(
    "change",
    [
        {"scope": "checklists"},
        {"scope": "all", "scopeDepartmentIds": [new_id()]},
        {"settings": settings(priorityChoices=[])},
        {"settings": settings(mandatoryFields=["nothing"])},
        {"settings": settings(allowReopen=True, reopenPermissions=[])},
        {"settings": settings(allowExtensionRequests=False, allowThirdPartyExtensions=True)},
        {"settings": settings(evidenceRequirements=["photo", "photo"])},
        {"applyMode": "always"},
        {"unknown": 1},
    ],
)
def test_invalid_configurations_are_refused(api, tenant, change):
    r = api.client.post(BASE, json=body(**change), headers=api.as_user(tenant))
    assert r.status_code == 422


def test_exactly_one_default_priority(api, tenant):
    choices = settings()["priorityChoices"]
    choices[0]["isDefault"] = True
    r = api.client.post(
        BASE, json=body(settings=settings(priorityChoices=choices)), headers=api.as_user(tenant)
    )
    assert r.status_code == 422


def test_settings_need_their_own_permissions(api, tenant):
    viewer = api.as_user(tenant, [SETTINGS_VIEW])
    assert api.client.post(BASE, json=body(), headers=viewer).status_code == 403
    creator = api.as_user(tenant, [SETTINGS_VIEW, SETTINGS_CREATE])
    made = create(api, creator)
    assert (
        api.client.put(f"{BASE}/{made['id']}", json=body(version=1), headers=creator).status_code
        == 403
    )
    assert api.client.post(f"{BASE}/{made['id']}/archive", headers=creator).status_code == 403
    editor = api.as_user(tenant, [SETTINGS_EDIT, SETTINGS_ARCHIVE])
    assert api.client.get(BASE, headers=editor).status_code == 403


def test_other_tenants_configurations_are_not_found(api, tenant):
    made = create(api, api.as_user(tenant))
    other = api.as_user(new_id())
    assert api.client.get(f"{BASE}/{made['id']}", headers=other).status_code == 404
    assert api.client.get(BASE, headers=other).json()["total"] == 0


def test_change_log_records_every_change(api, tenant):
    h = api.as_user(tenant)
    made = create(api, h)
    api.client.put(f"{BASE}/{made['id']}", json=body(name="Renamed", version=1), headers=h)
    api.client.post(f"{BASE}/{made['id']}/archive", headers=h)
    own = api.client.get(f"{BASE}/{made['id']}/activity", headers=h).json()
    assert [a["action"] for a in own["items"]] == ["archive", "update", "create"]
    assert own["items"][1]["before"]["name"] == "Safety findings"
    assert own["items"][1]["after"]["name"] == "Renamed"
    every = api.client.get(f"{BASE}/activity", headers=h).json()
    assert every["total"] == 3
    assert {a["entityId"] for a in every["items"]} == {made["id"]}


def test_matching_follows_checklist_then_department_then_default(api, tenant):
    """FR-006-04 and plan A9."""
    h = api.as_user(tenant)
    checklist, department = new_id(), new_id()
    default = api.client.post(f"{BASE}/ensure-default", headers=h).json()
    by_department = create(
        api, h, name="By department", scope="departments", scopeDepartmentIds=[department]
    )
    by_checklist = create(
        api, h, name="By checklist", scope="checklists", scopeChecklistIds=[checklist]
    )

    def match(**params) -> str | None:
        r = api.client.get(f"{BASE}/match", params=params, headers=h)
        assert r.status_code == 200, r.text
        return r.json()["id"] if r.json() else None

    assert match(checklistId=checklist, departmentIds=[department]) == by_checklist["id"]
    assert match(checklistId=new_id(), departmentIds=[department]) == by_department["id"]
    assert match(checklistId=new_id()) == default["id"]
    assert match() == default["id"]
    api.client.post(f"{BASE}/{by_checklist['id']}/archive", headers=h)
    assert match(checklistId=checklist, departmentIds=[department]) == by_department["id"]


def test_matching_with_nothing_configured_is_empty(api, tenant):
    r = api.client.get(f"{BASE}/match", headers=api.as_user(tenant))
    assert r.status_code == 200
    assert r.json() is None


def test_search_finds_by_name_or_type_and_reads_wildcards_as_text(api, tenant):
    h = api.as_user(tenant)
    create(api, h, name="Safety findings")
    create(api, h, name="50% cleaner", actionType="Preventive")

    def found(search: str) -> list[str]:
        r = api.client.get(BASE, params={"search": search}, headers=h)
        assert r.status_code == 200, r.text
        assert r.json()["total"] == len(r.json()["items"])
        return [c["name"] for c in r.json()["items"]]

    assert found("safety") == ["Safety findings"]
    assert found("prevent") == ["50% cleaner"]
    assert found("50%") == ["50% cleaner"]
    assert found("O'Brien") == []
