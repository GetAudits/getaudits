"""Automatic actions from submitted audits (006 T7; FR-006-03, 04, 06; AC-006-01, 06; plan A6,
A8, A10)."""

from datetime import timedelta

from getaudits_actions.consumer_app import HANDLERS, make_handlers
from getaudits_shared.events import kinds_for
from getaudits_shared.ids import new_id

from .helpers import NOW, audit_event, configuration, rule, submitted_event

AUTO = {"applyMode": "on_failure"}


def test_handlers_cover_the_kinds_actions_consumes():
    assert set(HANDLERS) == set(kinds_for("actions"))


def handle(in_tenant, platform, event):
    handlers = make_handlers(platform)
    return in_tenant(event.tenant_id, lambda cur: handlers[event.kind](cur, event))


def actions_of(db_rows, tenant):
    return db_rows(tenant, "SELECT * FROM actions.actions ORDER BY raised_at, number")


def test_ac_006_01_one_failed_answer_raises_one_routed_action(
    api, tenant, platform, in_tenant, db_rows
):
    h = api.as_user(tenant)
    place = platform.add_place(tenant)
    lead = platform.add_person(tenant, "Site Lead")
    configuration(api, h, **AUTO)
    rule(
        api,
        h,
        [{"userId": lead, "name": "Lead"}],
        ruleType="location",
        locationIds=[place["location_id"]],
    )
    event = submitted_event(tenant, place, at=NOW, failed=[("q1", "Is the fire door shut?")])
    handle(in_tenant, platform, event)
    [action] = actions_of(db_rows, tenant)
    assert action["number"] == "ACT-000001"
    assert action["source"] == "automatic"
    assert (action["audit_id"], action["question_id"], action["location_id"]) == (
        event.data["audit_id"],
        "q1",
        place["location_id"],
    )
    assert action["title"] == "Is the fire door shut?"
    assert action["priority_label"] == "Medium"
    assert action["due_at"] == NOW + timedelta(days=3)
    assert action["raised_by"] is None
    [assignee] = db_rows(tenant, "SELECT * FROM actions.action_assignees")
    assert (assignee["user_id"], assignee["name"]) == (lead, "Site Lead")
    shown = api.client.get(f"/api/actions/audits/{event.data['audit_id']}/actions", headers=h)
    assert [a["questionId"] for a in shown.json()] == ["q1"]


def test_each_failed_question_raises_one_and_a_resubmission_raises_none(
    api, tenant, platform, in_tenant, db_rows
):
    h = api.as_user(tenant)
    place = platform.add_place(tenant)
    configuration(
        api, h, **AUTO, settings={"assignmentRules": {"allowCreatingWithoutAssignee": True}}
    )
    event = submitted_event(tenant, place, at=NOW, failed=[("q1", "A"), ("q2", "B")])
    handle(in_tenant, platform, event)
    assert [a["question_id"] for a in actions_of(db_rows, tenant)] == ["q1", "q2"]
    again = submitted_event(
        tenant,
        place,
        at=NOW + timedelta(hours=1),
        audit_id=event.data["audit_id"],
        failed=[("q1", "A"), ("q2", "B")],
    )
    handle(in_tenant, platform, again)
    assert len(actions_of(db_rows, tenant)) == 2  # duplicate rule: open ones are not repeated


def test_manual_configurations_and_passing_audits_raise_nothing(
    api, tenant, platform, in_tenant, db_rows
):
    """The first event also makes the tenant's default configuration (plan A6)."""
    place = platform.add_place(tenant)
    handle(in_tenant, platform, submitted_event(tenant, place, at=NOW))
    handle(in_tenant, platform, submitted_event(tenant, place, at=NOW, failed=[]))
    assert actions_of(db_rows, tenant) == []
    [default] = db_rows(tenant, "SELECT * FROM actions.configurations")
    assert (default["is_default"], default["apply_mode"]) == (True, "manual")
    copies = db_rows(tenant, "SELECT * FROM actions.audit_results")
    assert len(copies) == 2


def test_the_configuration_scoped_to_the_checklist_applies(
    api, tenant, platform, in_tenant, db_rows
):
    """FR-006-04: the checklist's own configuration wins over the default."""
    h = api.as_user(tenant)
    place = platform.add_place(tenant)
    checklist = new_id()
    configuration(api, h, settings={"assignmentRules": {"allowCreatingWithoutAssignee": True}})
    scoped = configuration(
        api,
        h,
        **AUTO,
        scope="checklists",
        scopeChecklistIds=[checklist],
        actionType="Preventive",
        settings={"assignmentRules": {"allowCreatingWithoutAssignee": True}},
    )
    handle(in_tenant, platform, submitted_event(tenant, place, at=NOW))
    assert actions_of(db_rows, tenant) == []
    handle(in_tenant, platform, submitted_event(tenant, place, at=NOW, checklist_id=checklist))
    [action] = actions_of(db_rows, tenant)
    assert (action["configuration_id"], action["action_type"]) == (scoped["id"], "Preventive")


def test_ac_006_06_repeat_within_30_days_is_marked_and_raised_one_level(
    api, tenant, platform, in_tenant, db_rows
):
    h = api.as_user(tenant)
    place = platform.add_place(tenant)
    checklist = new_id()
    configuration(
        api,
        h,
        **AUTO,
        settings={
            "assignmentRules": {"allowCreatingWithoutAssignee": True},
            "repeatDetectionRules": {
                "enabled": True,
                "windowMode": "days",
                "windowDays": 30,
                "raisePriorityOnRepeat": True,
            },
        },
    )
    handle(
        in_tenant,
        platform,
        submitted_event(tenant, place, at=NOW - timedelta(days=20), checklist_id=checklist),
    )
    handle(in_tenant, platform, submitted_event(tenant, place, at=NOW, checklist_id=checklist))
    first, second = actions_of(db_rows, tenant)
    assert first["repeat_of"] is None
    assert first["priority_label"] == "Medium"
    assert second["repeat_of"] == first["id"]
    assert second["priority_label"] == "High"
    assert second["due_at"] == NOW + timedelta(days=1)
    # Outside the window, at another place, or for another question: not a repeat.
    later = NOW + timedelta(days=40)
    handle(in_tenant, platform, submitted_event(tenant, place, at=later, checklist_id=checklist))
    elsewhere = platform.add_place(tenant)
    handle(in_tenant, platform, submitted_event(tenant, elsewhere, at=NOW, checklist_id=checklist))
    [far] = db_rows(tenant, "SELECT * FROM actions.actions WHERE raised_at = %s", (later,))
    assert far["repeat_of"] is None  # 40 days after the last one: outside the window
    [other_place] = db_rows(
        tenant,
        "SELECT * FROM actions.actions WHERE location_id = %s",
        (elsewhere["location_id"],),
    )
    assert other_place["repeat_of"] is None


def test_repeat_by_number_of_audits(api, tenant, platform, in_tenant, db_rows):
    h = api.as_user(tenant)
    place = platform.add_place(tenant)
    checklist = new_id()
    configuration(
        api,
        h,
        **AUTO,
        settings={
            "assignmentRules": {"allowCreatingWithoutAssignee": True},
            "repeatDetectionRules": {"enabled": True, "windowMode": "audits", "windowAudits": 1},
        },
    )
    for days, failed in ((30, [("q1", "A")]), (20, []), (0, [("q1", "A")])):
        handle(
            in_tenant,
            platform,
            submitted_event(
                tenant, place, at=NOW - timedelta(days=days), checklist_id=checklist, failed=failed
            ),
        )
    first, last = actions_of(db_rows, tenant)
    # The last audit before this one passed, so the first action is outside a window of 1.
    assert last["repeat_of"] is None
    assert first["priority_label"] == last["priority_label"] == "Medium"


def test_reopen_and_archive_withdraw_the_copy_and_note_the_actions(
    api, tenant, platform, in_tenant, db_rows
):
    h = api.as_user(tenant)
    place = platform.add_place(tenant)
    configuration(
        api, h, **AUTO, settings={"assignmentRules": {"allowCreatingWithoutAssignee": True}}
    )
    event = submitted_event(tenant, place, at=NOW)
    audit_id = event.data["audit_id"]
    handle(in_tenant, platform, event)
    [action] = actions_of(db_rows, tenant)
    handle(
        in_tenant,
        platform,
        audit_event("audit.reopened", tenant, audit_id, NOW, reason="Wrong site"),
    )
    [copy] = db_rows(tenant, "SELECT withdrawn FROM actions.audit_results")
    assert copy["withdrawn"] is True
    handle(
        in_tenant,
        platform,
        audit_event("audit.archived", tenant, audit_id, NOW, archived=True, reason="Duplicate"),
    )
    handle(
        in_tenant,
        platform,
        audit_event("audit.archived", tenant, audit_id, NOW, archived=False, reason=""),
    )
    [copy] = db_rows(tenant, "SELECT withdrawn, data FROM actions.audit_results")
    assert (copy["withdrawn"], copy["data"]["archived"]) == (False, False)
    log = db_rows(
        tenant,
        "SELECT action, after FROM actions.activity_log WHERE entity_id = %s",
        (action["id"],),
    )
    assert sorted(r["action"] for r in log) == [
        "audit_archived",
        "audit_reopened",
        "audit_restored",
        "raise",
    ]
    notes = {r["action"]: r["after"] for r in log}
    assert notes["audit_reopened"] == {"auditId": audit_id, "reason": "Wrong site"}
    assert notes["audit_archived"]["reason"] == "Duplicate"


def test_rule_people_who_left_are_dropped_not_refused(api, tenant, platform, in_tenant, db_rows):
    """An automatic action is still raised; the activity log says what was left out."""
    h = api.as_user(tenant)
    place = platform.add_place(tenant)
    configuration(api, h, **AUTO)
    rule(api, h, [{"userId": new_id(), "name": "Gone"}], default=True)
    handle(in_tenant, platform, submitted_event(tenant, place, at=NOW))
    [action] = actions_of(db_rows, tenant)
    assert db_rows(tenant, "SELECT * FROM actions.action_assignees") == []
    [log] = db_rows(
        tenant, "SELECT after FROM actions.activity_log WHERE entity_id = %s", (action["id"],)
    )
    assert log["after"]["leftOut"] == ["assignee_required"]
