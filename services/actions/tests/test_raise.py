"""Raising actions by hand (006 T7; FR-006-01, 02, 05, 07, 19, 20; plan A8)."""

from datetime import timedelta

import pytest
from getaudits_actions.access import CREATE, VIEW
from getaudits_shared.ids import new_id

from .helpers import NOW, configuration, rule

ACTIONS = "/api/actions/actions"


def ad_hoc(place: dict, **over) -> dict:
    return {"source": "ad_hoc", "locationId": place["location_id"], "title": "Fix the gate", **over}


def raise_ok(api, h, body) -> dict:
    r = api.client.post(ACTIONS, json=body, headers=h)
    assert r.status_code == 201, r.text
    return r.json()


def test_ad_hoc_action_copies_the_place_and_follows_the_default_configuration(
    api, tenant, platform, db_rows
):
    """FR-006-02, 05, 07; spec Q12 default (Medium, due in 3 days)."""
    h = api.as_user(tenant)
    place = platform.add_place(tenant, time_zone="Asia/Kolkata")
    person = platform.add_person(tenant, "Bea Brown")
    rule(api, h, [{"userId": person, "name": "Old name"}], default=True)
    made = raise_ok(api, h, ad_hoc(place, description="Hinge broken"))
    assert made["number"] == "ACT-000001"
    assert made["source"] == "ad_hoc"
    assert made["status"] == "open"
    assert made["overdue"] is False
    assert (made["companyName"], made["locationName"], made["timeZone"]) == (
        "Company One",
        place["location_name"],
        "Asia/Kolkata",
    )
    assert made["priority"]["label"] == "Medium"
    assert made["dueAt"].startswith((NOW + timedelta(days=3)).strftime("%Y-%m-%dT%H:%M"))
    assert made["assignees"] == [{"userId": person, "email": None, "name": "Bea Brown"}]
    assert made["raisedByName"] == "Ada Lovelace"
    assert made["configurationVersion"] == 1
    second = raise_ok(api, h, ad_hoc(place))
    assert second["number"] == "ACT-000002"
    [event] = db_rows(
        tenant,
        "SELECT data FROM actions.outbox WHERE data->>'kind' = 'action.changed'"
        " AND data->'data'->>'action_id' = %s",
        (made["id"],),
    )
    assert event["data"]["data"]["change"] == "raised"
    assert event["data"]["data"]["assignees"][0]["user_id"] == person
    log = db_rows(
        tenant, "SELECT action FROM actions.activity_log WHERE entity_id = %s", (made["id"],)
    )
    assert [r["action"] for r in log] == ["raise"]


def test_chosen_assignees_are_checked(api, tenant, platform):
    h = api.as_user(tenant)
    place = platform.add_place(tenant)
    person = platform.add_person(tenant)

    def refused(assignees) -> str:
        r = api.client.post(ACTIONS, json=ad_hoc(place, assignees=assignees), headers=h)
        assert r.status_code == 422, r.text
        return r.json()["error"]["code"]

    assert refused([]) == "assignee_required"
    assert refused([{"userId": new_id(), "name": "Ghost"}]) == "unknown_assignee"
    assert refused([{"email": "sam@example.com", "name": "Sam"}]) == "third_party_not_allowed"
    made = raise_ok(api, h, ad_hoc(place, assignees=[{"userId": person, "name": "x"}]))
    assert made["assignees"][0]["userId"] == person


def test_third_parties_and_unassigned_follow_the_configuration(api, tenant, platform):
    """FR-006-05 and FR-006-20."""
    h = api.as_user(tenant)
    place = platform.add_place(tenant)
    configuration(
        api,
        h,
        settings={
            "assignmentRules": {
                "allowIndependentActions": True,
                "allowCreatingWithoutAssignee": True,
                "allowMultipleAssignees": False,
            }
        },
    )
    sam = raise_ok(api, h, ad_hoc(place, assignees=[{"email": "Sam@Example.com", "name": "Sam"}]))
    assert sam["assignees"] == [{"userId": None, "email": "sam@example.com", "name": "Sam"}]
    nobody = raise_ok(api, h, ad_hoc(place))
    assert nobody["assignees"] == []
    r = api.client.post(
        ACTIONS,
        json=ad_hoc(
            place,
            assignees=[
                {"email": "a@example.com", "name": "A"},
                {"email": "b@example.com", "name": "B"},
            ],
        ),
        headers=h,
    )
    assert r.json()["error"]["code"] == "one_assignee_only"


def test_rules_only_configuration_refuses_chosen_assignees(api, tenant, platform):
    h = api.as_user(tenant)
    place = platform.add_place(tenant)
    person = platform.add_person(tenant)
    configuration(api, h, settings={"assignmentRules": {"createAssigneesWhileRaising": False}})
    rule(
        api,
        h,
        [{"userId": person, "name": "P"}],
        ruleType="location",
        locationIds=[place["location_id"]],
    )
    r = api.client.post(
        ACTIONS, json=ad_hoc(place, assignees=[{"userId": person, "name": "P"}]), headers=h
    )
    assert r.json()["error"]["code"] == "assignees_from_rules"
    assert raise_ok(api, h, ad_hoc(place))["assignees"][0]["userId"] == person


def test_place_must_be_active_and_in_scope(api, tenant, platform):
    place = platform.add_place(tenant)
    closed = platform.add_place(tenant, active=False)
    h = api.as_user(tenant)
    assert api.client.post(ACTIONS, json=ad_hoc(closed), headers=h).json()["error"]["code"] == (
        "unknown_location"
    )
    other_tenant = api.client.post(ACTIONS, json=ad_hoc(place), headers=api.as_user(new_id()))
    assert other_tenant.json()["error"]["code"] == "unknown_location"
    elsewhere = api.as_user(tenant, location_ids=[new_id()])
    r = api.client.post(ACTIONS, json=ad_hoc(place), headers=elsewhere)
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "out_of_scope"
    viewer = api.as_user(tenant, [VIEW])
    assert api.client.post(ACTIONS, json=ad_hoc(place), headers=viewer).status_code == 403


def test_platform_down_is_a_503_and_nothing_is_raised(api, tenant, platform, db_rows):
    place = platform.add_place(tenant)
    platform.down = True
    r = api.client.post(ACTIONS, json=ad_hoc(place), headers=api.as_user(tenant))
    assert r.status_code == 503
    assert r.json()["error"]["code"] == "platform_unavailable"
    assert db_rows(tenant, "SELECT id FROM actions.actions") == []


@pytest.mark.parametrize(
    ("change", "code"),
    [
        ({"priorityId": "urgent"}, "unknown_priority"),
        ({"dueAt": (NOW - timedelta(hours=1)).isoformat()}, "due_in_past"),
    ],
)
def test_priority_and_due_date_are_checked(api, tenant, platform, change, code):
    h = api.as_user(tenant)
    place = platform.add_place(tenant)
    person = platform.add_person(tenant)
    body = ad_hoc(place, assignees=[{"userId": person, "name": "P"}], **change)
    r = api.client.post(ACTIONS, json=body, headers=h)
    assert r.status_code == 422
    assert r.json()["error"]["code"] == code


def test_chosen_priority_and_due_date_are_kept(api, tenant, platform):
    h = api.as_user(tenant)
    place = platform.add_place(tenant)
    person = platform.add_person(tenant)
    due = (NOW + timedelta(days=10)).isoformat()
    made = raise_ok(
        api,
        h,
        ad_hoc(place, priorityId="high", dueAt=due, assignees=[{"userId": person, "name": "P"}]),
    )
    assert made["priority"] == {"id": "high", "label": "High", "color": "#c62828"}
    assert made["dueAt"].startswith(due[:16])


def test_mandatory_and_custom_fields(api, tenant, platform):
    """FR-006-23: mandatory fields and custom fields from 002."""
    h = api.as_user(tenant)
    place = platform.add_place(tenant)
    person = platform.add_person(tenant)
    cost = platform.add_field(tenant, "number")
    area = platform.add_field(tenant, "single_choice", ["Kitchen", "Yard"])
    configuration(
        api,
        h,
        settings={
            "customFields": [cost, area],
            "mandatoryFields": ["description", cost],
        },
    )
    who = [{"userId": person, "name": "P"}]
    r = api.client.post(ACTIONS, json=ad_hoc(place, assignees=who), headers=h)
    assert r.json()["error"]["code"] == "missing_fields"
    assert set(r.json()["error"]["details"]["fields"]) == {"description", cost}
    r = api.client.post(
        ACTIONS,
        json=ad_hoc(
            place, assignees=who, description="d", customFields={cost: "ten", area: "Roof"}
        ),
        headers=h,
    )
    assert r.json()["error"]["code"] == "invalid_custom_fields"
    assert set(r.json()["error"]["details"]["fields"]) == {cost, area}
    r = api.client.post(
        ACTIONS,
        json=ad_hoc(place, assignees=who, description="d", customFields={new_id(): 1}),
        headers=h,
    )
    assert r.json()["error"]["code"] == "unknown_custom_fields"
    made = raise_ok(
        api,
        h,
        ad_hoc(place, assignees=who, description="d", customFields={cost: 12.5, area: "Yard"}),
    )
    assert made["customFields"] == {cost: 12.5, area: "Yard"}


def test_raise_from_a_submitted_audit_takes_its_details_from_the_copy(
    api, tenant, platform, in_tenant
):
    """Plan A8: the caller's audit fields are ignored for a submitted audit."""
    from getaudits_actions.consumer_app import make_handlers

    from .helpers import submitted_event

    h = api.as_user(tenant)
    place = platform.add_place(tenant)
    person = platform.add_person(tenant)
    event = submitted_event(tenant, place, at=NOW, failed=[("q7", "Exit sign lit?")])
    handlers = make_handlers(platform)
    in_tenant(tenant, lambda cur: handlers["audit.submitted"](cur, event))
    audit_id = event.data["audit_id"]
    made = raise_ok(
        api,
        h,
        {
            "source": "audit",
            "auditId": audit_id,
            "questionId": "q7",
            "locationId": new_id(),
            "checklistId": new_id(),
            "assignees": [{"userId": person, "name": "P"}],
        },
    )
    assert made["source"] == "audit"
    assert (made["auditId"], made["reportNo"], made["questionText"]) == (
        audit_id,
        "AUD-000001",
        "Exit sign lit?",
    )
    assert made["title"] == "Exit sign lit?"
    assert made["checklistId"] == event.data["checklist_id"]
    assert made["locationId"] == place["location_id"]
    listed = api.client.get(f"/api/actions/audits/{audit_id}/actions", headers=h).json()
    assert [a["id"] for a in listed] == [made["id"]]
    again = api.client.post(
        ACTIONS,
        json={
            "source": "audit",
            "auditId": audit_id,
            "questionId": "q7",
            "assignees": [{"userId": person, "name": "P"}],
        },
        headers=h,
    )
    assert again.status_code == 409
    assert again.json()["error"]["code"] == "duplicate_action"
    assert again.json()["error"]["details"]["actionId"] == made["id"]


def test_duplicate_rule_raise_and_link(api, tenant, platform, in_tenant):
    from getaudits_actions.consumer_app import make_handlers

    from .helpers import submitted_event

    h = api.as_user(tenant)
    place = platform.add_place(tenant)
    person = platform.add_person(tenant)
    configuration(api, h, settings={"duplicateRules": {"modeOnExistingAction": "link"}})
    event = submitted_event(tenant, place, at=NOW)
    handlers = make_handlers(platform)
    in_tenant(tenant, lambda cur: handlers["audit.submitted"](cur, event))
    body = {
        "source": "audit",
        "auditId": event.data["audit_id"],
        "questionId": "q1",
        "assignees": [{"userId": person, "name": "P"}],
    }
    first = raise_ok(api, h, body)
    second = raise_ok(api, h, body)
    assert second["duplicateOf"] == first["id"]


def test_raise_from_an_audit_in_progress_needs_its_details_and_scope(api, tenant, platform):
    h = api.as_user(tenant)
    place = platform.add_place(tenant)
    person = platform.add_person(tenant)
    checklist = new_id()
    body = {
        "source": "audit",
        "auditId": new_id(),
        "questionId": "q2",
        "assignees": [{"userId": person, "name": "P"}],
    }
    r = api.client.post(ACTIONS, json=body, headers=h)
    assert r.json()["error"]["code"] == "audit_details_required"
    full = {
        **body,
        "locationId": place["location_id"],
        "checklistId": checklist,
        "checklistName": "Fire safety",
        "versionId": new_id(),
        "reportNo": "AUD-000042",
        "auditDate": "2027-01-06",
        "questionText": "Extinguisher in date?",
    }
    made = raise_ok(api, h, full)
    assert (made["reportNo"], made["checklistName"]) == ("AUD-000042", "Fire safety")
    other_checklists = api.as_user(tenant, checklist_ids=[new_id()])
    r = api.client.post(ACTIONS, json={**full, "auditId": new_id()}, headers=other_checklists)
    assert r.json()["error"]["code"] == "out_of_scope"


def test_archived_audit_takes_no_new_actions(api, tenant, platform, in_tenant):
    from getaudits_actions.consumer_app import make_handlers

    from .helpers import audit_event, submitted_event

    h = api.as_user(tenant)
    place = platform.add_place(tenant)
    event = submitted_event(tenant, place, at=NOW)
    handlers = make_handlers(platform)
    in_tenant(tenant, lambda cur: handlers["audit.submitted"](cur, event))
    archived = audit_event(
        "audit.archived",
        tenant,
        event.data["audit_id"],
        NOW,
        archived=True,
        reason="Duplicate audit",
    )
    in_tenant(tenant, lambda cur: handlers["audit.archived"](cur, archived))
    r = api.client.post(
        ACTIONS,
        json={"source": "audit", "auditId": event.data["audit_id"], "questionId": "q1"},
        headers=h,
    )
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "audit_archived"


def test_only_people_involved_see_an_action_without_others(api, tenant, platform):
    """FR-006-16, BR-006-03."""
    h = api.as_user(tenant)
    place = platform.add_place(tenant)
    bea = platform.add_person(tenant, "Bea")
    made = raise_ok(api, h, ad_hoc(place, assignees=[{"userId": bea, "name": "Bea"}]))
    url = f"{ACTIONS}/{made['id']}"
    assert api.client.get(url, headers=h).status_code == 200
    stranger = api.as_user(tenant, [VIEW, CREATE], user_id=new_id())
    assert api.client.get(url, headers=stranger).status_code == 404
    assignee = api.as_user(tenant, [VIEW], user_id=bea)
    assert api.client.get(url, headers=assignee).json()["id"] == made["id"]
    raiser_only = api.as_user(tenant, [VIEW, CREATE], user_id="1" * 32)
    assert api.client.get(url, headers=raiser_only).status_code == 200
    assert api.client.get(url, headers=api.as_user(new_id())).status_code == 404
