"""Location capture from governance at start and submit (009 T15; FR-009-19; AC-009-06; A10).

The rules come from the platform's internal `governance` (a fake here): off keeps no position,
optional keeps one when given, required refuses without a position within the accuracy and
says why. A platform that cannot be reached refuses rather than guess.
"""

from .test_attachments import JPEG, PDF, PNG, complete, photo_checklist, stored_photo
from .test_audits_api import URL, start, started
from .test_lifecycle import post, three_question_checklist

HERE = {"latitude": 51.5072, "longitude": -0.1276, "accuracyMeters": 12.0}
VAGUE = {"latitude": 51.5072, "longitude": -0.1276, "accuracyMeters": 60.0}


def required(rules, **over):
    rules.rules.update({"captureAtStart": "required", "captureAtCompletion": "required", **over})


def test_capture_off_keeps_no_position(api, tenant, in_tenant):
    cl = three_question_checklist(in_tenant, tenant)
    audit = started(api, tenant, cl, position=HERE)
    assert audit["startPosition"] is None
    done = post(api, tenant, audit, "submit", {"position": HERE})
    assert done.status_code == 200, done.text
    assert done.json()["submitPosition"] is None


def test_required_at_start_refuses_without_a_position_and_says_why(
    api, tenant, in_tenant, governance_rules, db_rows
):
    """AC-009-06."""
    required(governance_rules)
    cl = three_question_checklist(in_tenant, tenant)
    r = start(api, tenant, cl)
    assert r.status_code == 422
    error = r.json()["error"]
    assert error["code"] == "location_required"
    assert error["message"] == (
        "Your location is needed to start this audit. Allow location access and try again."
    )
    assert error["details"] == {"field": "position", "accuracyMeters": 100}
    assert db_rows(tenant, "SELECT count(*) AS n FROM audits.audits")[0]["n"] == 0


def test_required_at_start_refuses_a_position_outside_the_accuracy(
    api, tenant, in_tenant, governance_rules
):
    required(governance_rules, accuracyMeters=25)
    cl = three_question_checklist(in_tenant, tenant)
    r = start(api, tenant, cl, position=VAGUE)
    assert r.status_code == 422
    error = r.json()["error"]
    assert error["code"] == "location_not_accurate"
    assert error["message"] == (
        "Your location is accurate to 60 m; this audit needs 25 m or better to start."
        " Move to open sky and try again."
    )
    # Just over the limit reads as over it, not as the limit itself (CodeAnt on #415).
    r = start(api, tenant, cl, position={**VAGUE, "accuracyMeters": 25.4})
    assert r.json()["error"]["message"].startswith("Your location is accurate to 26 m;")


def test_required_positions_within_accuracy_are_stored_at_start_and_submit(
    api, tenant, in_tenant, governance_rules, db_rows
):
    """AC-009-06: with a position within accuracy it starts and the position is stored."""
    required(governance_rules, accuracyMeters=25)
    cl = three_question_checklist(in_tenant, tenant)
    audit = started(api, tenant, cl, position={**HERE, "capturedAt": "2027-01-06T10:00:00Z"})
    assert audit["startPosition"] == {**HERE, "capturedAt": "2027-01-06T10:00:00Z"}

    refused = post(api, tenant, audit, "submit")
    assert refused.status_code == 422
    assert refused.json()["error"]["code"] == "location_required"
    assert "to submit this audit" in refused.json()["error"]["message"]

    done = post(api, tenant, audit, "submit", {"position": HERE})
    assert done.status_code == 200, done.text
    assert done.json()["submitPosition"] == {**HERE, "capturedAt": None}
    stored = db_rows(tenant, "SELECT start_position, submit_position FROM audits.audits")[0]
    assert stored["start_position"]["accuracyMeters"] == 12.0
    assert stored["submit_position"]["latitude"] == 51.5072
    log = db_rows(tenant, "SELECT action, after FROM audits.activity_log ORDER BY at, action DESC")
    assert {row["action"]: row["after"]["positionCaptured"] for row in log} == {
        "start": True,
        "submit": True,
    }


def test_optional_keeps_a_position_when_given_and_starts_without_one(
    api, tenant, in_tenant, governance_rules
):
    governance_rules.rules.update(captureAtStart="optional")
    cl = three_question_checklist(in_tenant, tenant)
    without = started(api, tenant, cl)
    assert without["startPosition"] is None
    given = started(api, tenant, cl, position=VAGUE)
    assert given["startPosition"]["accuracyMeters"] == 60.0
    shown = api.client.get(f"{URL}/audits/{given['id']}", headers=api.as_user(tenant)).json()
    assert shown["startPosition"]["latitude"] == 51.5072


def test_an_unreachable_platform_refuses_rather_than_guess(
    api, tenant, in_tenant, governance_rules
):
    cl = three_question_checklist(in_tenant, tenant)
    audit = started(api, tenant, cl)
    governance_rules.down = True
    r = start(api, tenant, cl)
    assert r.status_code == 503
    assert r.json()["error"]["code"] == "governance_unavailable"
    assert post(api, tenant, audit, "submit").status_code == 503


def test_positions_outside_the_globe_are_refused(api, tenant, in_tenant):
    cl = three_question_checklist(in_tenant, tenant)
    for wrong in (
        {**HERE, "latitude": 91},
        {**HERE, "longitude": -181},
        {**HERE, "accuracyMeters": 0},
        {"latitude": 1, "longitude": 2},
    ):
        assert start(api, tenant, cl, position=wrong).status_code == 422


# A stamped photo keeps its original as a second file on the same attachment (FR-009-19; A10).


def _stamped(api, tenant, audit, question_id, *, original_type="image/png", original_size=None):
    return api.client.post(
        f"{URL}/audits/{audit['id']}/attachments",
        json={
            "questionId": question_id,
            "kind": "photo",
            "fileName": "exit.jpg",
            "contentType": "image/jpeg",
            "size": len(JPEG),
            "original": {"contentType": original_type, "size": original_size or len(PNG)},
        },
        headers=api.as_user(tenant),
    )


def _post_form(api, form, data, content_type):
    return api.client.post(
        form["url"], data=form["fields"], files={"file": ("f", data, content_type)}
    )


def test_a_stamped_photo_keeps_its_original_once(api, tenant, in_tenant, db_rows):
    cl = photo_checklist(in_tenant, tenant)
    audit = started(api, tenant, cl)
    r = _stamped(api, tenant, audit, cl["q"]["q1"])
    assert r.status_code == 201, r.text
    created = r.json()
    attachment = created["attachment"]
    assert attachment["hasOriginal"] is True
    assert created["originalUpload"]["fields"]["key"].endswith(f"{attachment['id']}-original")
    assert _post_form(api, created["upload"], JPEG, "image/jpeg").status_code == 204
    # Completing waits for both files.
    assert complete(api, tenant, attachment["id"]).json()["error"]["code"] == "upload_missing"
    assert _post_form(api, created["originalUpload"], PNG, "image/png").status_code == 204
    done = complete(api, tenant, attachment["id"])
    assert done.status_code == 200, done.text
    assert done.json()["state"] == "stored"

    user = api.as_user(tenant)
    stamped = api.client.get(f"{URL}/attachments/{attachment['id']}/link", headers=user)
    assert api.client.get(stamped.json()["url"]).content == JPEG
    original = api.client.get(
        f"{URL}/attachments/{attachment['id']}/link", params={"original": "true"}, headers=user
    )
    assert original.status_code == 200, original.text
    got = api.client.get(original.json()["url"])
    assert (got.content, got.headers["content-type"]) == (PNG, "image/png")
    # The audit lists the photo once.
    body = api.client.get(f"{URL}/audits/{audit['id']}", headers=user).json()
    assert [(a["id"], a["hasOriginal"]) for a in body["attachments"]] == [(attachment["id"], True)]


def test_a_photo_without_an_original_has_no_original_link(api, tenant, in_tenant):
    cl = photo_checklist(in_tenant, tenant)
    audit = started(api, tenant, cl)
    stored = stored_photo(api, tenant, audit, cl["q"]["q1"], data=PNG)
    assert stored["hasOriginal"] is False
    r = api.client.get(
        f"{URL}/attachments/{stored['id']}/link",
        params={"original": "true"},
        headers=api.as_user(tenant),
    )
    assert (r.status_code, r.json()["error"]["code"]) == (404, "no_original")


def test_an_original_that_is_not_what_it_claims_removes_both(api, tenant, in_tenant):
    cl = photo_checklist(in_tenant, tenant)
    audit = started(api, tenant, cl)
    created = _stamped(api, tenant, audit, cl["q"]["q1"]).json()
    assert _post_form(api, created["upload"], JPEG, "image/jpeg").status_code == 204
    assert _post_form(api, created["originalUpload"], PDF, "image/png").status_code == 204
    r = complete(api, tenant, created["attachment"]["id"])
    assert (r.status_code, r.json()["error"]["code"]) == (422, "unsupported_file")
    # The detail names the file that failed: here the original, not the stamped photo.
    assert r.json()["error"]["details"]["contentType"] == "image/png"
    body = api.client.get(f"{URL}/audits/{audit['id']}", headers=api.as_user(tenant)).json()
    assert body["attachments"] == []


def test_only_photos_keep_an_original_of_an_allowed_type(api, tenant, in_tenant):
    cl = photo_checklist(in_tenant, tenant)
    audit = started(api, tenant, cl)
    bad_type = _stamped(api, tenant, audit, cl["q"]["q1"], original_type="application/pdf")
    assert (bad_type.status_code, bad_type.json()["error"]["code"]) == (422, "unsupported_file")
    r = api.client.post(
        f"{URL}/audits/{audit['id']}/attachments",
        json={
            "questionId": cl["q"]["q1"],
            "kind": "file",
            "fileName": "plan.pdf",
            "contentType": "application/pdf",
            "size": 40,
            "original": {"contentType": "application/pdf", "size": 40},
        },
        headers=api.as_user(tenant),
    )
    assert (r.status_code, r.json()["error"]["code"]) == (422, "original_not_photo")
