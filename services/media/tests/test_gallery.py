"""The media gallery: index from events, list, filters, search, detail and link (009 T8;
FR-009-09 to 11, 13; AC-009-04, 10; BR-009-03)."""

from datetime import datetime, timedelta

import pytest
from getaudits_shared.events import Event
from getaudits_shared.ids import new_id

from .conftest import NOW

COMPANY, OTHER_COMPANY = "c" * 32, "d" * 32
LOCATION, OTHER_LOCATION = "e" * 32, "f" * 32
CHECKLIST = "a" * 31 + "1"
DEPARTMENT = "a" * 31 + "2"
TAG = "a" * 31 + "3"
AUDITOR = "a" * 31 + "4"
QUESTION = "a" * 31 + "5"


def audit_file(record: str | None = None, **over) -> dict:
    record = record or new_id()
    return {
        "source": "audit",
        "owner": "audits",
        "record_id": record,
        "file_id": new_id(),
        "blob_key": f"t/audits/{record}/x",
        "kind": "photo",
        "content_type": "image/png",
        "file_name": "door.png",
        "size": 1200,
        "captured_by": AUDITOR,
        "captured_at": "2027-01-05T23:30:00+00:00",
        "question_id": QUESTION,
        "question_text": "Is the fire door closed?",
        "answer": "No",
        "comment": "Propped open with a chair",
        "failed": True,
        "has_comment": True,
        "record_title": "Fire safety",
        "report_no": "AUD-000042",
        "percentage": 62.5,
        "action_status": None,
        "company_id": COMPANY,
        "company_name": "North Foods",
        "location_id": LOCATION,
        "location_name": "Leeds kitchen",
        "time_zone": "Asia/Kolkata",
        "checklist_id": CHECKLIST,
        "checklist_name": "Fire safety",
        "department_ids": [DEPARTMENT],
        "tag_ids": [TAG],
        "audit_date": "2027-01-06",
        "auditor_id": AUDITOR,
        "auditor_name": "Grace Hopper",
        "submitted_at": "2027-01-06T08:00:00+00:00",
        **over,
    }


def action_file(**over) -> dict:
    return {
        **audit_file(),
        "source": "action",
        "owner": "actions",
        "kind": "document",
        "content_type": "application/pdf",
        "file_name": "invoice.pdf",
        "captured_by": "b" * 32,
        "captured_by_name": "Alan Turing",
        "question_text": "Is the fire door closed?",
        "answer": None,
        "comment": None,
        "failed": True,
        "has_comment": False,
        "record_title": "ACT-7 Fix the door",
        "percentage": None,
        "action_status": "open",
        "auditor_id": None,
        "auditor_name": None,
        "audit_id": new_id(),
        **over,
    }


def send(stack, tenant: str, kind: str, data: dict, at: datetime = NOW) -> None:
    event = Event(id=new_id(), kind=kind, tenant_id=tenant, at=at, producer="audits", data=data)
    res = stack["consumer"].post(
        "/events", json={"Records": [{"messageId": "m1", "body": event.model_dump_json()}]}
    )
    assert res.status_code == 200
    assert res.json() == {"batchItemFailures": []}


def removed(data: dict) -> dict:
    keys = ("source", "owner", "record_id", "file_id")
    return {k: data[k] for k in keys}


def items(stack, tenant: str, headers: dict | None = None, **params) -> dict:
    res = stack["api"].client.get(
        "/api/media/items",
        params=params,
        headers=headers or stack["api"].as_user(tenant),
    )
    assert res.status_code == 200, res.text
    return res.json()


def ids(page: dict) -> set[str]:
    return {i["id"] for i in page["items"]}


@pytest.fixture
def tenant():
    return new_id()


def test_failed_only_at_one_location_and_a_removed_photo_is_gone(stack, tenant):
    """AC-009-04."""
    failed_here = audit_file()
    passed_here = audit_file(failed=False, file_name="ok.png")
    failed_elsewhere = audit_file(location_id=OTHER_LOCATION, location_name="York")
    evidence = action_file()
    gone = audit_file(file_name="gone.png")
    for data in (failed_here, passed_here, failed_elsewhere, evidence, gone):
        send(stack, tenant, "media.added", data)
    send(stack, tenant, "media.removed", removed(gone), NOW + timedelta(minutes=1))

    page = items(stack, tenant, failedOnly="true", locationId=LOCATION)
    assert ids(page) == {failed_here["file_id"], evidence["file_id"]}
    assert page["counts"] == {"all": 2, "photo": 1, "video": 0, "document": 1}
    every = items(stack, tenant)
    assert gone["file_id"] not in ids(every)
    assert every["total"] == 4


def test_tabs_sort_and_paging(stack, tenant):
    first = audit_file(captured_at="2027-01-01T10:00:00+00:00")
    second = audit_file(
        captured_at="2027-01-02T10:00:00+00:00", kind="video", content_type="video/mp4"
    )
    third = action_file(captured_at="2027-01-03T10:00:00+00:00")
    for data in (first, second, third):
        send(stack, tenant, "media.added", data)
    newest = items(stack, tenant, pageSize=2)
    assert [i["id"] for i in newest["items"]] == [third["file_id"], second["file_id"]]
    assert newest["total"] == 3 and newest["pageSize"] == 2
    oldest = items(stack, tenant, sort="oldest", page=2, pageSize=2)
    assert [i["id"] for i in oldest["items"]] == [third["file_id"]]
    videos = items(stack, tenant, tab="video")
    assert ids(videos) == {second["file_id"]}
    assert videos["total"] == 1 and videos["counts"]["all"] == 3


def test_search_and_every_filter(stack, tenant):
    target = audit_file(
        file_name="Freezer_Seal.jpg",
        question_text="Freezer door seal intact?",
        report_no="AUD-000777",
        percentage=40,
        answer="Torn",
    )
    action = action_file(action_status="closed", company_id=OTHER_COMPANY, has_comment=True)
    plain = audit_file(
        failed=False,
        has_comment=False,
        comment=None,
        percentage=95,
        department_ids=[],
        tag_ids=[],
        checklist_id=None,
        question_id=None,
        auditor_id="9" * 32,
        captured_by="9" * 32,
        captured_at="2027-02-10T10:00:00+00:00",
    )
    for data in (target, action, plain):
        send(stack, tenant, "media.added", data)

    def only(**params) -> set[str]:
        return ids(items(stack, tenant, **params))

    t, a, p = target["file_id"], action["file_id"], plain["file_id"]
    assert only(q="freezer") == {t}
    assert only(q="seal intact") == {t}
    assert only(q="100%") == set()  # wildcards are plain text
    assert only(q="ACT-7") == {a}
    assert only(q="propped open") == {t}  # the comment, as the search box says
    assert only(source="action") == {a}
    assert only(reportNo="000777") == {t}
    assert only(companyId=OTHER_COMPANY) == {a}
    assert only(checklistId=CHECKLIST) == {t, a}
    assert only(departmentId=DEPARTMENT) == {t, a}
    assert only(tagId=TAG) == {t, a}
    assert only(questionId=QUESTION) == {t, a}
    assert only(capturedBy=AUDITOR) == {t}
    assert only(auditorId=AUDITOR) == {t}
    assert only(actionStatus=["closed", "open"]) == {a}
    assert only(hasComment="true") == {t, a}
    assert only(scoreMin=30, scoreMax=50) == {t}
    assert only(scoreMin=90) == {p}
    assert only(answer="torn") == {t}
    # 23:30 UTC on 5 January is 6 January in Kolkata, the location's day.
    assert only(dateFrom="2027-01-06", dateTo="2027-01-06") == {t, a}
    assert only(dateTo="2027-01-05") == set()
    assert only(dateFrom="2027-02-01") == {p}


def test_bad_filters_are_refused(stack, tenant):
    headers = stack["api"].as_user(tenant)
    for params in (
        {"companyId": "nope"},
        {"dateFrom": "2027-02-01", "dateTo": "2027-01-01"},
        {"scoreMin": 80, "scoreMax": 20},
        {"pageSize": 101},
        {"actionStatus": "lost"},
    ):
        res = stack["api"].client.get("/api/media/items", params=params, headers=headers)
        assert res.status_code == 422, params


def test_scope_limits_what_is_listed(stack, tenant):
    """BR-009-03: capsules limit by company, location and checklist (by tag here)."""
    mine = audit_file()
    theirs = audit_file(company_id=OTHER_COMPANY, location_id=OTHER_LOCATION, tag_ids=[])
    for data in (mine, theirs):
        send(stack, tenant, "media.added", data)
    api = stack["api"]
    by_company = api.as_user(tenant, entity_ids=[COMPANY])
    assert ids(items(stack, tenant, by_company)) == {mine["file_id"]}
    by_tag = api.as_user(tenant, checklist_tag_ids=[TAG])
    assert ids(items(stack, tenant, by_tag)) == {mine["file_id"]}
    # CodeAnt on #409: an ad-hoc action has no checklist, so checklist limits
    # leave it in view (as in the actions service).
    ad_hoc = action_file(checklist_id=None, checklist_name=None, tag_ids=[], department_ids=[])
    send(stack, tenant, "media.added", ad_hoc)
    assert ids(items(stack, tenant, by_tag)) == {mine["file_id"], ad_hoc["file_id"]}
    nowhere = api.as_user(tenant, location_ids=["7" * 32])
    assert items(stack, tenant, nowhere)["total"] == 0
    # Out of scope is not found, not forbidden.
    res = api.client.get(f"/api/media/items/{theirs['file_id']}", headers=by_company)
    assert res.status_code == 404


def test_view_is_required(stack, tenant):
    headers = stack["api"].as_user(tenant, media=())
    for path in ("/api/media/items", "/api/media/facets", f"/api/media/items/{new_id()}"):
        assert stack["api"].client.get(path, headers=headers).status_code == 403


def test_cross_tenant_items_are_invisible(stack, tenant):
    """AC-009-10."""
    other = new_id()
    data = audit_file()
    send(stack, other, "media.added", data)
    assert items(stack, tenant)["total"] == 0
    headers = stack["api"].as_user(tenant)
    client = stack["api"].client
    assert client.get(f"/api/media/items/{data['file_id']}", headers=headers).status_code == 404
    link = client.get(f"/api/media/items/{data['file_id']}/link", headers=headers)
    assert link.status_code == 404
    facets = client.get("/api/media/facets", headers=headers).json()
    assert facets["companies"] == [] and facets["people"] == []


def test_detail_shows_the_question_answer_and_comment(stack, tenant):
    """FR-009-11."""
    data = audit_file()
    send(stack, tenant, "media.added", data)
    res = stack["api"].client.get(
        f"/api/media/items/{data['file_id']}", headers=stack["api"].as_user(tenant)
    )
    assert res.status_code == 200
    body = res.json()
    assert body["questionText"] == "Is the fire door closed?"
    assert body["answer"] == "No"
    assert body["comment"] == "Propped open with a chair"
    assert body["capturedByName"] == "Grace Hopper"  # the auditor captured it
    assert body["timeZone"] == "Asia/Kolkata"
    assert body["percentage"] == 62.5
    assert body["auditId"] == data["record_id"]
    assert "blobKey" not in body
    assert (
        stack["api"]
        .client.get("/api/media/items/not-an-id", headers=stack["api"].as_user(tenant))
        .status_code
        == 404
    )


def test_link_comes_from_the_owner(stack, tenant, owners):
    """FR-009-11: a 5 minute link asked from the service that keeps the file."""
    audit = audit_file()
    evidence = action_file()
    stale = audit_file()
    for data in (audit, evidence, stale):
        send(stack, tenant, "media.added", data)
    owners.files[("audits", audit["file_id"])] = "https://files.example/a"
    owners.files[("actions", evidence["file_id"])] = "https://files.example/b"
    headers = stack["api"].as_user(tenant)
    client = stack["api"].client
    res = client.get(f"/api/media/items/{audit['file_id']}/link", headers=headers)
    assert res.json() == {"url": "https://files.example/a", "expiresIn": 300}
    res = client.get(f"/api/media/items/{evidence['file_id']}/link", headers=headers)
    assert res.json()["url"] == "https://files.example/b"
    assert ("actions", tenant, evidence["file_id"]) in owners.calls
    # The owner no longer shows it: not found, and no link.
    res = client.get(f"/api/media/items/{stale['file_id']}/link", headers=headers)
    assert res.status_code == 404


def test_facets_name_what_is_in_scope(stack, tenant):
    send(stack, tenant, "media.added", audit_file())
    send(stack, tenant, "media.added", action_file(company_id=OTHER_COMPANY, company_name="Zed"))
    body = (
        stack["api"]
        .client.get("/api/media/facets", headers=stack["api"].as_user(tenant, entity_ids=[COMPANY]))
        .json()
    )
    assert body["companies"] == [{"id": COMPANY, "name": "North Foods"}]
    assert body["locations"] == [{"id": LOCATION, "name": "Leeds kitchen"}]
    assert body["people"] == [{"id": AUDITOR, "name": "Grace Hopper"}]
    assert body["questions"] == [{"id": QUESTION, "name": "Is the fire door closed?"}]
    assert body["departmentIds"] == [DEPARTMENT]
    assert body["tagIds"] == [TAG]


def test_events_out_of_order_and_restore(stack, tenant, db_rows):
    """FR-009-13: a late addition never brings back a removed file; a newer one restores it."""
    data = audit_file()
    send(stack, tenant, "media.removed", removed(data), NOW)
    send(stack, tenant, "media.added", data, NOW - timedelta(minutes=5))
    assert items(stack, tenant)["total"] == 0
    send(stack, tenant, "media.added", {**data, "file_name": "back.png"}, NOW + timedelta(hours=1))
    page = items(stack, tenant)
    assert [i["fileName"] for i in page["items"]] == ["back.png"]
    # An older update does not roll the facets back; the row is kept, never deleted.
    send(stack, tenant, "media.added", {**data, "file_name": "old.png"}, NOW)
    assert items(stack, tenant)["items"][0]["fileName"] == "back.png"
    send(stack, tenant, "media.removed", removed(data), NOW + timedelta(hours=2))
    assert items(stack, tenant)["total"] == 0
    rows = db_rows(tenant, "SELECT removed_at FROM media.items WHERE id = %s", (data["file_id"],))
    assert rows[0]["removed_at"] == NOW + timedelta(hours=2)


def test_odd_values_do_not_block_the_queue(stack, tenant):
    data = audit_file(time_zone="Mars/Olympus", file_name="x" * 400, question_text=" ")
    send(stack, tenant, "media.added", data)
    item = items(stack, tenant)["items"][0]
    assert item["timeZone"] is None
    assert len(item["fileName"]) == 300
    assert item["questionText"] is None


def test_a_payload_that_breaks_the_contract_is_retried(stack, tenant):
    bad = {**audit_file(), "owner": "actions"}  # an audit file owned by actions
    event = Event(
        id=new_id(), kind="media.added", tenant_id=tenant, at=NOW, producer="audits", data=bad
    )
    res = stack["consumer"].post(
        "/events", json={"Records": [{"messageId": "m9", "body": event.model_dump_json()}]}
    )
    assert res.json() == {"batchItemFailures": [{"itemIdentifier": "m9"}]}
