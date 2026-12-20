"""Audit files for the media gallery (009 T7; plan A2, A7; FR-009-13).

A submitted audit sends `media.added` for each stored file, with what the gallery filters on;
removing a file or archiving the audit sends `media.removed`; restoring a submitted audit adds
them again. The internal function gives the media service short links (`media_link`) and
replays existing files (`media_snapshot`, the backfill).
"""

import asyncio

import pytest
from fastapi.testclient import TestClient
from getaudits_audits.internal_app import create_audits_internal_app
from getaudits_shared.blobs import LocalBlobStore

from .test_attachments import PNG, stored_photo
from .test_audits_api import URL, save, started
from .test_events_006 import events
from .test_lifecycle import post, three_question_checklist


@pytest.fixture(scope="module")
def internal(migrated_db, tmp_path_factory):
    store = LocalBlobStore(tmp_path_factory.mktemp("media"), b"media-secret", prefix="/api/audits")
    app = create_audits_internal_app(
        database_url=migrated_db.app_url, blob_store=store, open_timeout=5
    )
    loop = {"loop_factory": asyncio.SelectorEventLoop}
    with TestClient(app, backend_options=loop, raise_server_exceptions=False) as client:
        yield client


def invoke(internal, tenant, op, args):
    return internal.post("/invoke", json={"op": op, "tenant_id": tenant, "args": args}).json()


def media(db_rows, tenant, kind):
    return [e["data"] for e in events(db_rows, tenant, kind)]


def answered(api, tenant, audit, cl, *, note=None):
    """a Yes, b Yes, c No (failed); a note on c when given."""
    (a, a_yes, _), (b, b_yes, _), (c, _, c_no) = cl["three"]
    failed = {"questionId": c, "value": [c_no]}
    if note:
        failed["note"] = note
    changes = [{"questionId": a, "value": [a_yes]}, {"questionId": b, "value": [b_yes]}, failed]
    r = save(api, tenant, audit, changes)
    assert r.status_code == 200, r.text


def test_submit_sends_one_added_event_per_stored_file_with_its_facets(
    api, tenant, in_tenant, db_rows
):
    cl = three_question_checklist(in_tenant, tenant)
    audit = started(api, tenant, cl)
    (a, _, _), _, (c, _, _) = cl["three"]
    on_a = stored_photo(api, tenant, audit, a)
    on_c = stored_photo(api, tenant, audit, c)
    answered(api, tenant, audit, cl, note="Door blocked")
    # Nothing goes to the gallery while the audit is in progress.
    assert media(db_rows, tenant, "media.added") == []
    r = post(api, tenant, audit, "submit")
    assert r.status_code == 200, r.text
    body = r.json()

    sent = {e["file_id"]: e for e in media(db_rows, tenant, "media.added")}
    assert set(sent) == {on_a["id"], on_c["id"]}
    c_item = sent[on_c["id"]]
    assert c_item["source"] == "audit"
    assert c_item["record_id"] == audit["id"]
    assert c_item["owner"] == "audits"
    assert c_item["kind"] == "photo"
    assert c_item["content_type"] == "image/png"
    assert c_item["file_name"] == "exit.png"
    assert c_item["size"] == len(PNG)
    assert c_item["question_id"] == c
    assert c_item["question_text"]
    assert c_item["answer"] == "No"
    assert c_item["comment"] == "Door blocked"
    assert (c_item["failed"], c_item["has_comment"]) == (True, True)
    assert sent[on_a["id"]]["failed"] is False
    assert sent[on_a["id"]]["has_comment"] is False
    assert c_item["report_no"] == body["reportNo"]
    assert c_item["percentage"] == body["percentage"]
    assert c_item["company_id"] == body["companyId"]
    assert c_item["location_id"] == body["location"]["id"]
    assert c_item["time_zone"] == body["location"]["timeZone"]
    assert c_item["checklist_id"] == body["checklistId"]
    assert c_item["department_ids"] == body["departmentIds"]
    assert c_item["auditor_name"] == body["auditorName"]
    assert c_item["captured_by"] == body["auditorId"]
    assert c_item["captured_at"]
    assert c_item["action_status"] is None


def test_removal_archive_and_restore_keep_the_gallery_in_step(api, tenant, in_tenant, db_rows):
    """FR-009-13: a removed file leaves the gallery; an archived audit leaves while archived."""
    cl = three_question_checklist(in_tenant, tenant)
    audit = started(api, tenant, cl)
    (a, _, _), (b, _, _), _ = cl["three"]
    keep = stored_photo(api, tenant, audit, a)
    drop = stored_photo(api, tenant, audit, b)
    answered(api, tenant, audit, cl)
    assert post(api, tenant, audit, "submit").status_code == 200

    assert post(api, tenant, audit, "archive", {"reason": "Wrong site"}).status_code == 200
    removed = media(db_rows, tenant, "media.removed")
    assert {e["file_id"] for e in removed} == {keep["id"], drop["id"]}
    assert all(e["source"] == "audit" and e["record_id"] == audit["id"] for e in removed)
    assert post(api, tenant, audit, "restore").status_code == 200
    added = [e["file_id"] for e in media(db_rows, tenant, "media.added")]
    assert sorted(added) == sorted([keep["id"], drop["id"]] * 2)

    # Reopened, the files stay in the gallery; one removed leaves it at once.
    assert post(api, tenant, audit, "reopen", {"reason": "Fix"}).status_code == 200
    r = api.client.post(
        f"{URL}/attachments/{drop['id']}/remove", json={}, headers=api.as_user(tenant)
    )
    assert r.status_code == 200, r.text
    assert media(db_rows, tenant, "media.removed")[-1]["file_id"] == drop["id"]
    assert post(api, tenant, audit, "submit").status_code == 200
    assert media(db_rows, tenant, "media.added")[-1]["file_id"] == keep["id"]
    assert len(media(db_rows, tenant, "media.added")) == 5


def test_restoring_an_audit_in_progress_adds_nothing(api, tenant, in_tenant, db_rows):
    cl = three_question_checklist(in_tenant, tenant)
    audit = started(api, tenant, cl)
    stored_photo(api, tenant, audit, cl["three"][0][0])
    assert post(api, tenant, audit, "archive", {"reason": "Duplicate"}).status_code == 200
    assert post(api, tenant, audit, "restore").status_code == 200
    assert media(db_rows, tenant, "media.added") == []


def test_media_link_gives_a_short_link_to_a_file_in_the_gallery(api, tenant, in_tenant, internal):
    cl = three_question_checklist(in_tenant, tenant)
    audit = started(api, tenant, cl)
    photo = stored_photo(api, tenant, audit, cl["three"][0][0])
    answered(api, tenant, audit, cl)
    assert post(api, tenant, audit, "submit").status_code == 200

    answer = invoke(internal, tenant, "media_link", {"file_id": photo["id"]})
    assert answer["ok"] is True, answer
    assert answer["result"]["url"].startswith("/api/audits/local-files/")
    assert invoke(internal, "f" * 32, "media_link", {"file_id": photo["id"]})["error"]["code"] == (
        "not_found"
    )
    assert invoke(internal, tenant, "media_link", {"file_id": "x"})["error"]["code"] == (
        "invalid_request"
    )
    assert post(api, tenant, audit, "archive", {"reason": "Wrong site"}).status_code == 200
    assert invoke(internal, tenant, "media_link", {"file_id": photo["id"]})["error"]["code"] == (
        "not_found"
    )


def test_media_snapshot_replays_files_of_submitted_audits_page_by_page(
    api, tenant, in_tenant, internal, db_rows
):
    """The backfill: existing files reach the gallery once the media service exists."""
    cl = three_question_checklist(in_tenant, tenant)
    files = []
    for _ in range(3):
        audit = started(api, tenant, cl)
        files.append(stored_photo(api, tenant, audit, cl["three"][0][0])["id"])
        answered(api, tenant, audit, cl)
        assert post(api, tenant, audit, "submit").status_code == 200
    draft = started(api, tenant, cl)
    stored_photo(api, tenant, draft, cl["three"][0][0])
    before = len(media(db_rows, tenant, "media.added"))

    first = invoke(internal, tenant, "media_snapshot", {"after": None, "limit": 2})
    assert first["ok"] is True, first
    assert first["result"]["count"] == 2
    assert first["result"]["next"] is not None
    second = invoke(internal, tenant, "media_snapshot", {"after": first["result"]["next"]})
    assert (second["result"]["count"], second["result"]["next"]) == (1, None)
    replayed = [e["file_id"] for e in media(db_rows, tenant, "media.added")[before:]]
    assert sorted(replayed) == sorted(files)
    bad = invoke(internal, tenant, "media_snapshot", {"limit": 0})
    assert bad["error"]["code"] == "invalid_request"
