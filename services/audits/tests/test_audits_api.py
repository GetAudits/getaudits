"""Start, read and answer audits (005 T7; FR-005-01 to 05, 08 to 11, 15, 16; BR-005-01 to 06;
AC-005-06, 07, 10, 12; plan A8, A9, A11, A12)."""

from datetime import timedelta

from getaudits_audits.access import CREATE, EDIT, OTHERS, VIEW
from getaudits_shared.ids import new_id

from .conftest import NOW
from .helpers import (
    COMPANY,
    DEPARTMENT,
    LOCATION,
    ME,
    OTHER,
    OTHER_COMPANY,
    TAG,
    checklist,
    content,
    start_body,
)

URL = "/api/audits"


def start(api, tenant, cl, headers=None, **over):
    return api.client.post(
        f"{URL}/audits", json=start_body(cl["id"], **over), headers=headers or api.as_user(tenant)
    )


def started(api, tenant, cl, **over) -> dict:
    r = start(api, tenant, cl, **over)
    assert r.status_code == 201, r.text
    return r.json()


def save(api, tenant, audit, changes, revision=None, headers=None):
    return api.client.put(
        f"{URL}/audits/{audit['id']}/answers",
        json={
            "baseRevision": audit["revision"] if revision is None else revision,
            "changes": changes,
        },
        headers=headers or api.as_user(tenant),
    )


# Startable checklists (FR-005-02)


def test_startable_lists_active_published_checklists_in_reach(api, tenant, in_tenant):
    shown = checklist(in_tenant, tenant, name="Fire safety")
    checklist(in_tenant, tenant, name="Old", status="archived")
    checklist(in_tenant, tenant, name="Withdrawn", in_use=False)
    other_dept = checklist(in_tenant, tenant, name="Kitchen", departments=["9" * 32], tags=[])
    r = api.client.get(f"{URL}/checklists/startable", headers=api.as_user(tenant))
    assert r.status_code == 200, r.text
    rows = {c["id"]: c for c in r.json()}
    assert set(rows) == {shown["id"], other_dept["id"]}
    assert rows[shown["id"]] == {
        "id": shown["id"],
        "name": "Fire safety",
        "departmentIds": [DEPARTMENT],
        "tagIds": [TAG],
        "versionId": shown["version_id"],
        "versionNumber": 1,
        "personSeen": "off",
    }
    limited = api.as_user(tenant, departments=[DEPARTMENT])
    r = api.client.get(f"{URL}/checklists/startable", headers=limited)
    assert [c["id"] for c in r.json()] == [shown["id"]]


def test_startable_needs_create(api, tenant):
    r = api.client.get(f"{URL}/checklists/startable", headers=api.as_user(tenant, [VIEW]))
    assert r.status_code == 403


# Start (FR-005-03 to 05; plan A11, A12)


def test_start_creates_the_audit_from_the_published_version(api, tenant, in_tenant, db_rows):
    cl = checklist(in_tenant, tenant)
    occurrence = new_id()
    audit = started(
        api,
        tenant,
        cl,
        occurrenceId=occurrence,
        setup=[{"fieldId": "f" * 32, "fieldName": "Shift", "fieldType": "text", "value": "Late"}],
    )
    assert audit["reportNo"] == "AUD-000001"
    assert audit["status"] == "in_progress"
    assert audit["archived"] is False
    assert (audit["checklistId"], audit["versionId"], audit["versionNumber"]) == (
        cl["id"],
        cl["version_id"],
        1,
    )
    assert audit["checklistName"] == "Fire safety"
    assert audit["location"] == {
        "id": LOCATION,
        "code": "LOC-1",
        "name": "Main street",
        "timeZone": "Europe/London",
    }
    assert (audit["companyId"], audit["companyName"]) == (COMPANY, "Company One")
    assert (audit["auditorId"], audit["auditorName"]) == (ME, "Ada Lovelace")
    assert audit["auditDate"] == "2027-01-06"
    assert audit["occurrenceId"] == occurrence
    assert audit["revision"] == 0
    assert (audit["score"], audit["maxScore"], audit["percentage"]) == (0, 1, 0)
    assert audit["setup"] == [
        {"fieldId": "f" * 32, "fieldName": "Shift", "fieldType": "text", "value": "Late"}
    ]
    assert audit["content"] == cl["doc"]
    second = started(api, tenant, cl)
    assert second["reportNo"] == "AUD-000002"
    [log] = db_rows(
        tenant,
        "SELECT action, user_id FROM audits.activity_log WHERE entity_id = %s",
        (audit["id"],),
    )
    assert (log["action"], log["user_id"]) == ("start", ME)
    events = db_rows(
        tenant,
        "SELECT kind, data FROM audits.outbox WHERE kind <> 'activity.recorded'"
        " ORDER BY created_at, id",
    )
    assert [e["kind"] for e in events] == ["audit.started", "audit.started"]
    # What schedules reads is unchanged; 007 T3 adds the audit's details (test_events_007).
    data = events[0]["data"]["data"]
    assert {k: data[k] for k in ("audit_id", "occurrence_id", "user_id", "user_name")} == {
        "audit_id": audit["id"],
        "occurrence_id": occurrence,
        "user_id": ME,
        "user_name": "Ada Lovelace",
    }


def test_date_defaults_to_today_in_the_location_time_zone(api, tenant, in_tenant):
    cl = checklist(in_tenant, tenant)
    location = {"id": LOCATION, "code": "", "name": "Atoll", "timeZone": "Pacific/Kiritimati"}
    audit = started(api, tenant, cl, location=location)
    assert audit["auditDate"] == "2027-01-07"  # 12:00 UTC is already the next day there
    chosen = started(api, tenant, cl, auditDate="2027-01-02")
    assert chosen["auditDate"] == "2027-01-02"


def test_start_outside_the_company_scope_is_refused(api, tenant, in_tenant):
    """AC-005-10."""
    cl = checklist(in_tenant, tenant)
    limited = api.as_user(tenant, entity_ids=[OTHER_COMPANY])
    r = start(api, tenant, cl, headers=limited)
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "out_of_scope"
    outside_selection = api.as_user(tenant, checklist_ids=["9" * 32])
    assert start(api, tenant, cl, headers=outside_selection).json()["error"]["code"] == (
        "out_of_scope"
    )


def test_only_startable_checklists_can_be_started(api, tenant, in_tenant):
    archived = checklist(in_tenant, tenant, status="archived")
    withdrawn = checklist(in_tenant, tenant, in_use=False)
    for cl in (archived, withdrawn, {"id": new_id()}):
        r = start(api, tenant, cl)
        assert r.status_code == 422, r.text
        assert r.json()["error"]["code"] == "checklist_not_available"


def test_naming_another_auditor_needs_others(api, tenant, in_tenant):
    cl = checklist(in_tenant, tenant)
    alone = api.as_user(tenant, [VIEW, CREATE, EDIT])
    r = start(api, tenant, cl, headers=alone, auditorId=OTHER, auditorName="Grace")
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "others_not_allowed"
    audit = started(api, tenant, cl, auditorId=OTHER, auditorName="Grace Hopper")
    assert (audit["auditorId"], audit["auditorName"]) == (OTHER, "Grace Hopper")


def test_start_checks_its_input(api, tenant, in_tenant):
    cl = checklist(in_tenant, tenant)
    bad_zone = start_body(cl["id"])["location"] | {"timeZone": "Mars/Base"}
    r = start(api, tenant, cl, location=bad_zone)
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "invalid_time_zone"
    r = start(api, tenant, cl, companyId="nope")
    assert r.status_code == 422
    r = api.client.post(
        f"{URL}/audits", json=start_body(cl["id"]), headers=api.as_user(tenant, [VIEW])
    )
    assert r.status_code == 403


# Read (FR-005-08; AC-005-12)


def test_audit_keeps_its_version_when_a_newer_one_is_published(api, tenant, in_tenant):
    """AC-005-12 (start side): the audit reads the version it started on."""
    cl = checklist(in_tenant, tenant)
    audit = started(api, tenant, cl)
    newer, _ = content()
    checklist(
        in_tenant,
        tenant,
        checklist_id=cl["id"],
        number=2,
        doc=newer,
        at=NOW,
    )
    r = api.client.get(f"{URL}/audits/{audit['id']}", headers=api.as_user(tenant))
    assert r.status_code == 200, r.text
    body = r.json()
    assert (body["versionNumber"], body["content"]) == (1, cl["doc"])
    assert started(api, tenant, cl)["versionNumber"] == 2


def test_without_others_only_own_audits_are_visible(api, tenant, in_tenant):
    cl = checklist(in_tenant, tenant)
    audit = started(api, tenant, cl, auditorId=OTHER, auditorName="Grace")
    own_only = api.as_user(tenant, [VIEW, CREATE, EDIT])
    r = api.client.get(f"{URL}/audits/{audit['id']}", headers=own_only)
    assert r.status_code == 404
    as_grace = api.as_user(tenant, [VIEW, EDIT], user_id=OTHER, name="Grace")
    assert api.client.get(f"{URL}/audits/{audit['id']}", headers=as_grace).status_code == 200
    other_tenant = api.as_user(new_id())
    assert api.client.get(f"{URL}/audits/{audit['id']}", headers=other_tenant).status_code == 404
    assert api.client.get(f"{URL}/audits/nope", headers=api.as_user(tenant)).status_code == 404


# Answers (FR-005-09 to 11, 15, 16; BR-005-03 to 06)


def test_answers_save_and_return_the_running_score(api, tenant, in_tenant, db_rows):
    cl = checklist(in_tenant, tenant)
    q = cl["q"]
    audit = started(api, tenant, cl)
    r = save(
        api,
        tenant,
        audit,
        [
            {"questionId": q["q1"], "value": [q["yes"]], "note": "Checked at noon"},
            {"questionId": q["q3"], "value": 4},
        ],
    )
    assert r.status_code == 200, r.text
    assert r.json() == {
        "revision": 1,
        "score": 1,
        "maxScore": 1,
        "percentage": 100,
        "failedCount": 0,
    }
    body = api.client.get(f"{URL}/audits/{audit['id']}", headers=api.as_user(tenant)).json()
    answer = body["answers"][q["q1"]]
    assert (answer["value"], answer["note"], answer["answeredBy"]) == (
        [q["yes"]],
        "Checked at noon",
        ME,
    )
    assert body["answers"][q["q3"]]["value"] == 4
    assert body["revision"] == 1
    logs = db_rows(
        tenant,
        "SELECT action, after FROM audits.activity_log WHERE entity_id = %s ORDER BY at, id",
        (audit["id"],),
    )
    assert [entry["action"] for entry in logs] == ["start", "answer"]
    assert logs[1]["after"] == {"questionIds": [q["q1"], q["q3"]], "revision": 1}


def test_a_stale_revision_is_refused(api, tenant, in_tenant):
    """AC-005-06."""
    cl = checklist(in_tenant, tenant)
    q = cl["q"]
    audit = started(api, tenant, cl)
    assert save(api, tenant, audit, [{"questionId": q["q3"], "value": 1}]).status_code == 200
    r = save(api, tenant, audit, [{"questionId": q["q3"], "value": 2}], revision=0)
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "stale_revision"
    assert r.json()["error"]["details"] == {"revision": 1}


def test_hidden_answers_are_kept_but_neither_scored_nor_failed(api, tenant, in_tenant):
    """AC-005-07."""
    cl = checklist(in_tenant, tenant)
    q = cl["q"]
    audit = started(api, tenant, cl)
    r = save(
        api,
        tenant,
        audit,
        [
            {"questionId": q["q1"], "value": [q["no"]]},
            {"questionId": q["q2"], "value": "A pallet"},
        ],
    )
    assert r.json()["failedCount"] == 1
    assert (r.json()["score"], r.json()["percentage"]) == (0, 0)
    r = save(api, tenant, audit | {"revision": 1}, [{"questionId": q["q1"], "value": [q["yes"]]}])
    assert r.json() == {
        "revision": 2,
        "score": 1,
        "maxScore": 1,
        "percentage": 100,
        "failedCount": 0,
    }
    body = api.client.get(f"{URL}/audits/{audit['id']}", headers=api.as_user(tenant)).json()
    assert body["answers"][q["q2"]]["value"] == "A pallet"  # kept, just hidden


def test_na_takes_the_question_out_of_the_score(api, tenant, in_tenant):
    cl = checklist(in_tenant, tenant)
    q = cl["q"]
    audit = started(api, tenant, cl)
    r = save(api, tenant, audit, [{"questionId": q["q1"], "value": [q["na"]]}])
    assert (r.json()["score"], r.json()["maxScore"], r.json()["percentage"]) == (0, 0, None)


def test_invalid_answers_are_refused_with_the_question_named(api, tenant, in_tenant):
    cl = checklist(in_tenant, tenant)
    q = cl["q"]
    audit = started(api, tenant, cl)
    cases = [
        ({"questionId": q["q1"], "value": ["9" * 32]}, "invalid_answer", "unknown_option"),
        ({"questionId": q["q1"], "value": [q["yes"], q["no"]]}, "invalid_answer", "too_many"),
        ({"questionId": q["q3"], "value": 11}, "invalid_answer", "out_of_range"),
        ({"questionId": q["q3"], "value": "four"}, "invalid_answer", "wrong_type"),
        ({"questionId": new_id(), "value": 1}, "unknown_question", None),
    ]
    for change, code, reason in cases:
        r = save(api, tenant, audit, [change])
        assert r.status_code == 422, r.text
        error = r.json()["error"]
        assert error["code"] == code
        assert error["details"]["questionId"] == change["questionId"]
        if reason:
            assert error["details"]["reason"] == reason
    r = save(api, tenant, audit, [{"questionId": q["q3"], "note": "x" * 2001}])
    assert r.status_code == 422
    body = api.client.get(f"{URL}/audits/{audit['id']}", headers=api.as_user(tenant)).json()
    assert (body["revision"], body["answers"]) == (0, {})


def test_clear_removes_the_value_and_keeps_the_note(api, tenant, in_tenant):
    cl = checklist(in_tenant, tenant)
    q = cl["q"]
    audit = started(api, tenant, cl)
    save(api, tenant, audit, [{"questionId": q["q3"], "value": 3, "note": "Two blocked"}])
    r = save(api, tenant, audit | {"revision": 1}, [{"questionId": q["q3"], "clear": True}])
    assert r.status_code == 200, r.text
    body = api.client.get(f"{URL}/audits/{audit['id']}", headers=api.as_user(tenant)).json()
    assert body["answers"][q["q3"]]["value"] is None
    assert body["answers"][q["q3"]]["note"] == "Two blocked"


def test_only_the_auditor_or_others_with_edit_answers(api, tenant, in_tenant):
    """BR-005-03."""
    cl = checklist(in_tenant, tenant)
    q = cl["q"]
    audit = started(api, tenant, cl, auditorId=OTHER, auditorName="Grace")
    own_only = api.as_user(tenant, [VIEW, CREATE, EDIT])
    assert (
        save(
            api, tenant, audit, [{"questionId": q["q3"], "value": 1}], headers=own_only
        ).status_code
        == 404
    )
    reader = api.as_user(tenant, [VIEW, OTHERS])
    r = save(api, tenant, audit, [{"questionId": q["q3"], "value": 1}], headers=reader)
    assert r.status_code == 403
    grace = api.as_user(tenant, [VIEW, EDIT], user_id=OTHER, name="Grace")
    assert (
        save(api, tenant, audit, [{"questionId": q["q3"], "value": 1}], headers=grace).status_code
        == 200
    )


def test_answers_need_an_in_progress_audit(api, tenant, in_tenant, db_rows):
    cl = checklist(in_tenant, tenant)
    q = cl["q"]
    audit = started(api, tenant, cl)
    db_rows(
        tenant,
        "UPDATE audits.audits SET status = 2, submitted_at = %s WHERE id = %s",
        (NOW + timedelta(minutes=1), audit["id"]),
    )
    r = save(api, tenant, audit, [{"questionId": q["q3"], "value": 1}])
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "not_in_progress"
