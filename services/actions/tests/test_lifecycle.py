"""Working and closing actions (006 T8; FR-006-08 to 11, 14, 15; BR-006-03; AC-006-02, 03)."""

import pytest
from getaudits_actions.access import ARCHIVE, CREATE, EDIT, OTHERS, REOPEN, REVIEW, VIEW

from .helpers import configuration, rule

ACTIONS = "/api/actions/actions"
WORKER = (VIEW, EDIT)
REVIEWER = (VIEW, EDIT, OTHERS, REVIEW)


def raised(api, tenant, platform, *, settings=None, assignee_name="Bea Brown"):
    """An open ad hoc action assigned to one person; returns (action, place, assignee id)."""
    admin = api.as_user(tenant)
    if settings is not None:
        configuration(api, admin, settings=settings)
    place = platform.add_place(tenant)
    person = platform.add_person(tenant, assignee_name)
    rule(
        api,
        admin,
        [{"userId": person, "name": assignee_name}],
        locationIds=[place["location_id"]],
    )
    r = api.client.post(
        ACTIONS,
        json={"source": "ad_hoc", "locationId": place["location_id"], "title": "Fix the gate"},
        headers=admin,
    )
    assert r.status_code == 201, r.text
    return r.json(), place, person


def worker(api, tenant, person, actions=WORKER):
    return api.as_user(tenant, actions, user_id=person, name="Bea Brown")


def reviewer(api, tenant, actions=REVIEWER):
    return api.as_user(tenant, actions, user_id="3" * 32, name="Rae Reviewer")


def post(api, path, headers, body=None):
    return api.client.post(f"{ACTIONS}/{path}", json=body or {}, headers=headers)


def resolve(api, action, headers, **fields):
    body = {"rootCause": "Worn hinge", "resolutionSummary": "Replaced the hinge", **fields}
    return api.client.put(f"{ACTIONS}/{action['id']}/resolution", json=body, headers=headers)


def submitted(api, tenant, platform, **kw):
    action, _place, person = raised(api, tenant, platform, **kw)
    h = worker(api, tenant, person)
    r = resolve(api, action, h)
    assert r.status_code == 200, r.text
    r = post(api, f"{action['id']}/submit", h)
    assert r.status_code == 200, r.text
    return r.json(), person


def test_assignee_starts_resolves_and_submits(api, tenant, platform, db_rows):
    """FR-006-08, 09: open, in progress, submitted; the resolution the default asks for."""
    action, _, person = raised(api, tenant, platform)
    h = worker(api, tenant, person)
    r = post(api, f"{action['id']}/start", h)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "in_progress"
    r = post(api, f"{action['id']}/submit", h)
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "missing_items"
    assert r.json()["error"]["details"]["missing"] == ["root_cause", "resolution_summary"]
    r = resolve(api, action, h, estimatedCost=120.5)
    assert r.status_code == 200, r.text
    assert r.json()["resolution"]["root_cause"] == "Worn hinge"
    r = post(api, f"{action['id']}/submit", h)
    assert r.status_code == 200, r.text
    done = r.json()
    assert done["status"] == "submitted"
    assert done["submittedByName"] == "Bea Brown"
    changes = [
        r["data"]["data"]["change"]
        for r in db_rows(
            tenant,
            "SELECT data FROM actions.outbox WHERE data->'data'->>'action_id' = %s",
            (action["id"],),
        )
    ]
    assert sorted(changes) == ["raised", "started", "submitted"]


def test_only_assignees_work_an_action_unless_granted_others(api, tenant, platform):
    """BR-006-03: someone else in scope without `others` cannot see or work it."""
    action, _, _ = raised(api, tenant, platform)
    stranger = api.as_user(tenant, WORKER, user_id="4" * 32, name="Sam Stranger")
    assert post(api, f"{action['id']}/start", stranger).status_code == 404
    helper = api.as_user(tenant, (VIEW, EDIT, OTHERS), user_id="5" * 32, name="Hal Helper")
    assert post(api, f"{action['id']}/start", helper).status_code == 200
    viewer = api.as_user(tenant, (VIEW, OTHERS), user_id="6" * 32, name="Vi Viewer")
    assert post(api, f"{action['id']}/start", viewer).status_code == 403


def test_raiser_without_others_does_not_work_an_action_assigned_to_someone_else(
    api, tenant, platform
):
    action, _, _ = raised(api, tenant, platform)
    raiser = api.as_user(tenant, (VIEW, EDIT, CREATE))
    r = post(api, f"{action['id']}/start", raiser)
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "not_assignee"


def test_required_photo_names_what_is_missing(api, tenant, platform):
    """AC-006-02: a configuration that asks for a photo and a root cause."""
    action, _, person = raised(
        api,
        tenant,
        platform,
        settings={"evidenceRequirements": ["photo"], "resolutionRequirements": ["root_cause"]},
    )
    h = worker(api, tenant, person)
    assert resolve(api, action, h, resolutionSummary=None).status_code == 200
    r = post(api, f"{action['id']}/submit", h)
    assert r.status_code == 422
    assert r.json()["error"]["details"]["missing"] == ["photo"]
    assert "photo" in r.json()["error"]["message"]


def test_reviewer_closes_and_rejects_with_a_reason(api, tenant, platform, db_rows):
    """FR-006-10; AC-006-03: reject needs a reason of 3 to 500 characters."""
    action, person = submitted(api, tenant, platform)
    rev = reviewer(api, tenant)
    for bad in ({}, {"reason": "no"}, {"reason": "x" * 501}):
        assert post(api, f"{action['id']}/reject", rev, bad).status_code == 422
    r = post(api, f"{action['id']}/reject", rev, {"reason": "Photo is blurred"})
    assert r.status_code == 200, r.text
    assert (r.json()["status"], r.json()["rejectedReason"]) == ("rejected", "Photo is blurred")
    [event] = db_rows(
        tenant,
        "SELECT data FROM actions.outbox WHERE data->'data'->>'change' = 'rejected'"
        " AND data->'data'->>'action_id' = %s",
        (action["id"],),
    )
    assert event["data"]["data"]["reason"] == "Photo is blurred"
    assert event["data"]["data"]["assignees"][0]["user_id"] == person
    h = worker(api, tenant, person)
    assert post(api, f"{action['id']}/submit", h).status_code == 200
    r = post(api, f"{action['id']}/close", rev)
    assert r.status_code == 200, r.text
    closed = r.json()
    assert (closed["status"], closed["closedByName"]) == ("closed", "Rae Reviewer")
    assert closed["closedAt"] is not None


def test_nobody_reviews_their_own_submission(api, tenant, platform):
    """BR-006-03."""
    action, person = submitted(api, tenant, platform)
    both = worker(api, tenant, person, REVIEWER)
    r = post(api, f"{action['id']}/close", both)
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "own_submission"


def test_review_needs_the_review_grant_or_a_raiser_allowed_to_review(api, tenant, platform):
    action, _ = submitted(api, tenant, platform)
    no_review = reviewer(api, tenant, (VIEW, EDIT, OTHERS))
    assert post(api, f"{action['id']}/close", no_review).status_code == 403
    raiser = api.as_user(tenant, (VIEW, CREATE))
    assert post(api, f"{action['id']}/close", raiser).status_code == 403

    allowed, _ = submitted(api, tenant, platform, settings={"raisersMayReview": True})
    assert post(api, f"{allowed['id']}/close", raiser).status_code == 200


def test_status_rules(api, tenant, platform):
    action, _, _person = raised(api, tenant, platform)
    rev = reviewer(api, tenant)
    r = post(api, f"{action['id']}/close", rev)
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "wrong_status"
    r = post(api, f"{action['id']}/reopen", rev, {"reason": "Still broken"})
    assert r.status_code == 409


def test_reopen_needs_the_setting_and_the_permission(api, tenant, platform):
    """FR-006-11."""
    action, _person = submitted(api, tenant, platform)
    rev = reviewer(api, tenant, (*REVIEWER, REOPEN))
    assert post(api, f"{action['id']}/close", rev).status_code == 200
    plain = reviewer(api, tenant)
    assert post(api, f"{action['id']}/reopen", plain, {"reason": "Still broken"}).status_code == 403
    assert post(api, f"{action['id']}/reopen", rev, {}).status_code == 422
    r = post(api, f"{action['id']}/reopen", rev, {"reason": "Still broken"})
    assert r.status_code == 200, r.text
    assert (r.json()["status"], r.json()["closedAt"]) == ("open", None)

    off, _ = submitted(api, tenant, platform, settings={"allowReopen": False})
    assert post(api, f"{off['id']}/close", rev).status_code == 200
    r = post(api, f"{off['id']}/reopen", rev, {"reason": "Still broken"})
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "reopen_off"


def test_archived_actions_are_read_only_until_restored(api, tenant, platform):
    """FR-006-15."""
    action, _, person = raised(api, tenant, platform)
    h = worker(api, tenant, person)
    plain = api.as_user(tenant, (VIEW, EDIT, OTHERS), user_id="7" * 32)
    assert post(api, f"{action['id']}/archive", plain).status_code == 403
    admin = api.as_user(tenant, (VIEW, OTHERS, ARCHIVE))
    r = post(api, f"{action['id']}/archive", admin, {"reason": "Raised twice"})
    assert r.status_code == 200, r.text
    assert r.json()["archived"] is True
    r = post(api, f"{action['id']}/start", h)
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "archived"
    assert post(api, f"{action['id']}/restore", admin).status_code == 200
    assert post(api, f"{action['id']}/start", h).status_code == 200


def test_activity_lists_every_step_newest_first(api, tenant, platform):
    """FR-006-14."""
    action, _person = submitted(api, tenant, platform)
    rev = reviewer(api, tenant)
    assert (
        post(api, f"{action['id']}/reject", rev, {"reason": "Photo is blurred"}).status_code == 200
    )
    r = api.client.get(f"{ACTIONS}/{action['id']}/activity", headers=api.as_user(tenant))
    assert r.status_code == 200, r.text
    steps = [i["action"] for i in r.json()["items"]]
    assert steps == ["reject", "submit", "resolution", "raise"]
    assert r.json()["items"][0]["userName"] == "Rae Reviewer"


@pytest.mark.parametrize("field", ["rootCause", "resolutionSummary"])
def test_resolution_text_is_limited(api, tenant, platform, field):
    action, _, person = raised(api, tenant, platform)
    r = resolve(api, action, worker(api, tenant, person), **{field: "x" * 4001})
    assert r.status_code == 422


def test_resolution_is_refused_once_submitted(api, tenant, platform):
    action, person = submitted(api, tenant, platform)
    r = resolve(api, action, worker(api, tenant, person))
    assert r.status_code == 409
