"""Submit, reopen, archive, restore, cancel and activity (005 T8; FR-005-17 to 21, 25, 27;
AC-005-01, 03, 08, 12)."""

from getaudits_audits.access import ARCHIVE, CREATE, EDIT, VIEW
from getaudits_shared.ids import new_id

from .conftest import NOW
from .helpers import OTHER, checklist, content
from .test_audits_api import URL, save, started


def three_question_checklist(in_tenant, tenant) -> dict:
    """AC-005-01: three Yes (1) / No (0, failed) / N/A single choice questions."""
    doc, _ = content()
    section = doc["pages"][0]["sections"][0]
    first = section["questions"][0]
    questions = []
    for _ in range(3):
        q = {**first, "id": new_id(), "required": False}
        q["options"] = [{**o, "id": new_id(), "requireComment": False} for o in first["options"]]
        questions.append(q)
    section["questions"] = questions
    cl = checklist(in_tenant, tenant, doc=doc)
    cl["three"] = [(q["id"], q["options"][0]["id"], q["options"][1]["id"]) for q in questions]
    return cl


def post(api, tenant, audit, action, body=None, headers=None):
    return api.client.post(
        f"{URL}/audits/{audit['id']}/{action}",
        json=body if body is not None else {},
        headers=headers or api.as_user(tenant),
    )


def answer_all(api, tenant, audit, cl):
    q = cl["q"]
    r = save(
        api,
        tenant,
        audit,
        [{"questionId": q["q1"], "value": [q["yes"]]}, {"questionId": q["q3"], "value": 2}],
    )
    assert r.status_code == 200, r.text
    return audit | {"revision": r.json()["revision"]}


def test_submit_scores_and_closes_the_audit(api, tenant, in_tenant, db_rows):
    """AC-005-01: two Yes and one No give 2 of 3, 66.7 %, Poor and 1 failed answer."""
    cl = three_question_checklist(in_tenant, tenant)
    occurrence = new_id()
    audit = started(api, tenant, cl, occurrenceId=occurrence)
    (a, a_yes, _), (b, b_yes, _), (c, _, c_no) = cl["three"]
    changes = [
        {"questionId": a, "value": [a_yes]},
        {"questionId": b, "value": [b_yes]},
        {"questionId": c, "value": [c_no]},
    ]
    assert save(api, tenant, audit, changes).status_code == 200
    r = post(api, tenant, audit, "submit")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "submitted"
    assert (body["score"], body["maxScore"], body["percentage"]) == (2, 3, 66.7)
    assert (body["rating"], body["failedCount"]) == ("poor", 1)
    assert body["submittedAt"] is not None
    assert body["submittedByName"] == "Ada Lovelace"
    events = db_rows(
        tenant,
        "SELECT kind FROM audits.outbox WHERE kind <> 'activity.recorded' ORDER BY created_at, id",
    )
    assert [e["kind"] for e in events] == ["audit.started", "audit.submitted"]
    again = post(api, tenant, audit, "submit")
    assert again.status_code == 409
    assert again.json()["error"]["code"] == "not_in_progress"
    assert save(api, tenant, audit | {"revision": 1}, changes[:1]).status_code == 409


def test_submit_lists_every_problem_and_changes_nothing(api, tenant, in_tenant):
    """AC-005-03: visible mandatory questions unanswered; a required comment missing."""
    cl = checklist(in_tenant, tenant)
    q = cl["q"]
    audit = started(api, tenant, cl)
    r = post(api, tenant, audit, "submit")
    assert r.status_code == 422
    error = r.json()["error"]
    assert error["code"] == "incomplete"
    assert error["details"]["problems"] == [{"questionId": q["q1"], "code": "required"}]
    save(api, tenant, audit, [{"questionId": q["q1"], "value": [q["no"]]}])
    r = post(api, tenant, audit, "submit")
    assert r.json()["error"]["details"]["problems"] == [
        {"questionId": q["q1"], "code": "comment_required"},
        {"questionId": q["q2"], "code": "required"},
    ]
    body = api.client.get(f"{URL}/audits/{audit['id']}", headers=api.as_user(tenant)).json()
    assert body["status"] == "in_progress"


def test_rating_bands(api, tenant, in_tenant):
    from getaudits_audits.answers import rating

    assert [rating(p) for p in (None, 100, 90, 89.99, 70, 69.99, 0)] == [
        "not_scored",
        "good",
        "good",
        "needs_improvement",
        "needs_improvement",
        "poor",
        "poor",
    ]


def test_submit_scores_against_the_started_version(api, tenant, in_tenant):
    """AC-005-12: a newer version changes nothing for an audit already started."""
    cl = checklist(in_tenant, tenant)
    audit = answer_all(api, tenant, started(api, tenant, cl), cl)
    newer, _ = content()
    checklist(in_tenant, tenant, checklist_id=cl["id"], number=2, doc=newer, at=NOW)
    r = post(api, tenant, audit, "submit")
    assert r.status_code == 200, r.text
    assert (r.json()["versionNumber"], r.json()["percentage"]) == (1, 100)


def test_reopen_needs_the_capability_and_a_reason(api, tenant, in_tenant, db_rows):
    """AC-005-08."""
    cl = checklist(in_tenant, tenant)
    audit = answer_all(api, tenant, started(api, tenant, cl), cl)
    assert post(api, tenant, audit, "reopen", {"reason": "Too early"}).status_code == 409
    assert post(api, tenant, audit, "submit").status_code == 200
    no_reopen = api.as_user(tenant, [VIEW, CREATE, EDIT])
    r = post(api, tenant, audit, "reopen", {"reason": "Wrong site"}, headers=no_reopen)
    assert r.status_code == 403
    assert post(api, tenant, audit, "reopen", {"reason": "no"}).status_code == 422
    r = post(api, tenant, audit, "reopen", {"reason": "Wrong site"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert (body["status"], body["reopenedCount"], body["submittedAt"]) == (
        "in_progress",
        1,
        None,
    )
    assert body["answers"]  # kept
    [log] = db_rows(
        tenant,
        "SELECT after FROM audits.activity_log WHERE action = 'reopen' AND entity_id = %s",
        (audit["id"],),
    )
    assert log["after"]["reason"] == "Wrong site"
    events = db_rows(
        tenant,
        "SELECT kind FROM audits.outbox WHERE kind <> 'activity.recorded' ORDER BY created_at, id",
    )
    assert events[-1]["kind"] == "audit.reopened"
    resubmitted = post(api, tenant, audit, "submit")
    assert resubmitted.status_code == 200
    assert resubmitted.json()["submittedAt"] is not None


def test_archive_restore_and_cancel(api, tenant, in_tenant, db_rows):
    cl = checklist(in_tenant, tenant)
    audit = started(api, tenant, cl)
    auditor = api.as_user(tenant, [VIEW, CREATE, EDIT])
    assert post(api, tenant, audit, "archive", headers=auditor).status_code == 403
    r = post(api, tenant, audit, "archive", {"reason": "Duplicate"})
    assert r.status_code == 200, r.text
    assert (r.json()["archived"], r.json()["archiveReason"]) == (True, "Duplicate")
    assert post(api, tenant, audit, "archive").json()["error"]["code"] == "already_archived"
    assert save(api, tenant, audit, [{"questionId": cl["q"]["q3"], "value": 1}]).status_code == 409
    r = post(api, tenant, audit, "restore")
    assert (r.status_code, r.json()["archived"], r.json()["archiveReason"]) == (200, False, None)
    assert post(api, tenant, audit, "restore").json()["error"]["code"] == "not_archived"
    # The auditor cancels their own audit in progress; it is archived as cancelled.
    r = post(api, tenant, audit, "cancel", headers=auditor)
    assert r.status_code == 200, r.text
    assert (r.json()["archived"], r.json()["archiveReason"]) == (True, "cancelled")
    actions = db_rows(
        tenant,
        "SELECT action FROM audits.activity_log WHERE entity_id = %s ORDER BY at, id",
        (audit["id"],),
    )
    assert [a["action"] for a in actions] == ["start", "archive", "restore", "cancel"]


def test_cancel_is_for_the_auditor_or_archive_access_and_in_progress_only(api, tenant, in_tenant):
    cl = checklist(in_tenant, tenant)
    theirs = started(api, tenant, cl, auditorId=OTHER, auditorName="Grace")
    lead = api.as_user(tenant, [VIEW, EDIT, "audit:portal:others"])
    r = post(api, tenant, theirs, "cancel", headers=lead)
    assert r.status_code == 403
    archiver = api.as_user(tenant, [VIEW, ARCHIVE, "audit:portal:others"])
    assert post(api, tenant, theirs, "cancel", headers=archiver).status_code == 200
    done = answer_all(api, tenant, started(api, tenant, cl), cl)
    assert post(api, tenant, done, "submit").status_code == 200
    r = post(api, tenant, done, "cancel")
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "not_in_progress"


def test_activity_is_paged_newest_first(api, tenant, in_tenant):
    cl = checklist(in_tenant, tenant)
    audit = answer_all(api, tenant, started(api, tenant, cl), cl)
    post(api, tenant, audit, "submit")
    post(api, tenant, audit, "reopen", {"reason": "Recheck exits"})
    r = api.client.get(
        f"{URL}/audits/{audit['id']}/activity", params={"size": 2}, headers=api.as_user(tenant)
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["total"] == 4
    assert [i["action"] for i in body["items"]] == ["reopen", "submit"]
    assert body["items"][0]["userName"] == "Ada Lovelace"
    outsider = api.as_user(tenant, [VIEW, CREATE, EDIT], user_id=OTHER, name="Grace")
    r = api.client.get(f"{URL}/audits/{audit['id']}/activity", headers=outsider)
    assert r.status_code == 404


def test_reopen_and_archive_of_unknown_audits_are_404(api, tenant):
    for action in ("submit", "reopen", "archive", "restore", "cancel"):
        r = post(api, tenant, {"id": new_id()}, action, {"reason": "Some reason"})
        assert r.status_code == 404, action


def test_submitted_audit_needs_a_new_answer_window_after_reopen(api, tenant, in_tenant):
    cl = checklist(in_tenant, tenant)
    audit = answer_all(api, tenant, started(api, tenant, cl), cl)
    submitted = post(api, tenant, audit, "submit").json()
    reopened = post(api, tenant, audit, "reopen", {"reason": "Recheck exits"}).json()
    r = save(
        api,
        tenant,
        audit | {"revision": reopened["revision"]},
        [{"questionId": cl["q"]["q3"], "value": 5}],
    )
    assert r.status_code == 200, r.text
    assert reopened["revision"] > submitted["revision"]
