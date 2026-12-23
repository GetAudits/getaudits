"""A question marked action required raises its action under a manual configuration
(019 T2; FR-019-06; AC-019-05; plan A5)."""

from .helpers import NOW, configuration, submitted_event
from .test_raise_automatic import actions_of, handle

OPEN = {"settings": {"assignmentRules": {"allowCreatingWithoutAssignee": True}}}


def test_ac_019_05_action_required_raises_under_a_manual_configuration(
    api, tenant, platform, in_tenant, db_rows
):
    configuration(api, api.as_user(tenant), **OPEN)  # applyMode manual
    place = platform.add_place(tenant)
    event = submitted_event(tenant, place, at=NOW, failed=[("q1", "Door shut?"), ("q2", "Bin?")])
    event.data["failed_questions"][0]["action_required"] = True
    handle(in_tenant, platform, event)
    [action] = actions_of(db_rows, tenant)
    assert (action["question_id"], action["title"], action["source"]) == (
        "q1",
        "Door shut?",
        "automatic",
    )


def test_events_from_before_019_still_raise_nothing_under_manual(
    api, tenant, platform, in_tenant, db_rows
):
    configuration(api, api.as_user(tenant), **OPEN)
    place = platform.add_place(tenant)
    handle(in_tenant, platform, submitted_event(tenant, place, at=NOW))
    assert actions_of(db_rows, tenant) == []
