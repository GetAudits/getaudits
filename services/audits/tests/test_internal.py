"""Audits internal read of one submitted audit for reports (006 T4; FR-006-42; plan A4)."""

import asyncio

import pytest
from fastapi.testclient import TestClient
from getaudits_audits.internal_app import create_audits_internal_app
from getaudits_shared.blobs import LocalBlobStore

from .test_attachments import stored_photo
from .test_audits_api import started
from .test_events_006 import submitted_audit
from .test_lifecycle import post, three_question_checklist


@pytest.fixture(scope="module")
def internal(migrated_db, tmp_path_factory):
    store = LocalBlobStore(tmp_path_factory.mktemp("int"), b"internal-secret", prefix="/api/audits")
    app = create_audits_internal_app(
        database_url=migrated_db.app_url, blob_store=store, open_timeout=5
    )
    loop = {"loop_factory": asyncio.SelectorEventLoop}
    with TestClient(app, backend_options=loop, raise_server_exceptions=False) as client:
        yield client


def read(internal, tenant, audit_id):
    return internal.post(
        "/invoke",
        json={"op": "submitted_audit", "tenant_id": tenant, "args": {"audit_id": audit_id}},
    ).json()


def test_returns_the_audit_its_content_answers_and_file_links(api, tenant, in_tenant, internal):
    cl = three_question_checklist(in_tenant, tenant)
    audit = started(api, tenant, cl)
    (a, a_yes, _), (b, b_yes, _), (c, _, c_no) = cl["three"]
    photo = stored_photo(api, tenant, audit, a)
    from .test_audits_api import save

    saved = save(
        api,
        tenant,
        audit,
        [
            {"questionId": a, "value": [a_yes]},
            {"questionId": b, "value": [b_yes]},
            {"questionId": c, "value": [c_no]},
        ],
    )
    assert saved.status_code == 200, saved.text
    assert post(api, tenant, audit, "submit").status_code == 200
    answer = read(internal, tenant, audit["id"])
    assert answer["ok"] is True, answer
    result = answer["result"]
    assert result["audit"]["id"] == audit["id"]
    assert result["audit"]["status"] == "submitted"
    assert result["audit"]["percentage"] == 66.7
    assert result["audit"]["answers"][a]["value"] == [a_yes]
    # 007 T8 (plan A7): the checklist tags the audit was run under, for analytics scope.
    assert isinstance(result["tag_ids"], list)
    assert [q["id"] for q in result["content"]["pages"][0]["sections"][0]["questions"]] == [
        a,
        b,
        c,
    ]
    [file] = result["attachments"]
    assert file["id"] == photo["id"]
    assert file["questionId"] == a
    assert file["url"].startswith("/api/audits/local-files/")


def test_refuses_audits_not_submitted_archived_or_elsewhere(api, tenant, in_tenant, internal):
    cl = three_question_checklist(in_tenant, tenant)
    draft = started(api, tenant, cl)
    assert read(internal, tenant, draft["id"])["error"]["code"] == "not_submitted"
    done, *_ = submitted_audit(api, tenant, in_tenant)
    other_tenant = "f" * 32
    assert read(internal, other_tenant, done["id"])["error"]["code"] == "not_found"
    assert post(api, tenant, done, "archive", {"reason": "Wrong site"}).status_code == 200
    assert read(internal, tenant, done["id"])["error"]["code"] == "archived"
    assert read(internal, tenant, "nope")["error"]["code"] == "invalid_request"


def test_checklists_by_id_for_public_schedules(tenant, in_tenant, internal):
    """011 T9: names, departments, tags and whether audits can start, in the caller's tenant."""
    from getaudits_shared.ids import new_id

    from .helpers import DEPARTMENT, TAG, checklist

    live = checklist(in_tenant, tenant, name="Kitchen")
    old = checklist(in_tenant, tenant, name="Old", status="archived")

    def ask(tenant_id, ids):
        return internal.post(
            "/invoke", json={"op": "checklists", "tenant_id": tenant_id, "args": {"ids": ids}}
        ).json()

    answer = ask(tenant, [live["id"], old["id"], new_id()])
    assert answer["ok"] is True, answer
    found = {c["id"]: c for c in answer["result"]}
    assert set(found) == {live["id"], old["id"]}
    assert found[live["id"]] == {
        "id": live["id"],
        "name": "Kitchen",
        "department_ids": [DEPARTMENT],
        "tag_ids": [TAG],
        "active": True,
    }
    assert found[old["id"]]["active"] is False
    assert ask(new_id(), [live["id"]])["result"] == []
    assert ask(tenant, [])["error"]["code"] == "invalid_request"
    assert ask(tenant, ["nope"])["error"]["code"] == "invalid_request"
