"""Public API v1 audits (feature 011 T6; FR-011-12, 13; AC-011-01, 07; plan A11)."""

import asyncio
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from getaudits_audits.public_app import create_audits_public_app
from getaudits_shared.access_grant import (
    HEADER,
    GrantCapsule,
    GrantClaims,
    GrantVerifier,
    issue_grant,
    jwks_of,
)
from getaudits_shared.db import make_pool
from getaudits_shared.ids import new_id

from .conftest import NOW
from .helpers import COMPANY, checklist
from .test_audits_api import save, started
from .test_lifecycle import post

READ = {"feat:audits": ["audit:api:read"]}


@pytest.fixture(scope="module")
def public(migrated_db, api):
    pool = make_pool(conninfo=migrated_db.app_url, min_size=1, max_size=2)
    verifier = GrantVerifier("audits", jwks_fetcher=lambda: jwks_of(api.signer))
    app = create_audits_public_app(pool=pool, grant_verifier=verifier, clock=lambda: NOW)
    loop = {"loop_factory": asyncio.SelectorEventLoop}
    with TestClient(app, backend_options=loop, raise_server_exceptions=False) as client:
        yield client


def key(api, tenant: str, grants=READ, *, companies=(), locations=()) -> dict:
    claims = GrantClaims(
        sub="a" * 32,
        tenant_id=tenant,
        user_id="a" * 32,
        user_name="API key: BI export",
        licence="API",
        service="audits",
        capsules=[
            GrantCapsule(
                policy_id="a" * 32,
                grants=grants,
                entity_ids=list(companies),
                location_ids=list(locations),
            )
        ],
        actor_kind="api_key",
    )
    return {HEADER: issue_grant(api.signer, claims)}


def submitted(api, tenant, cl, **over) -> dict:
    audit = started(api, tenant, cl, **over)
    q = cl["q"]
    changes = [
        {"questionId": q["q1"], "value": [q["yes"]], "note": "Clear and marked"},
        {"questionId": q["q3"], "value": 4},
    ]
    r = save(api, tenant, audit, changes)
    assert r.status_code == 200, r.text
    r = post(api, tenant, audit | {"revision": r.json()["revision"]}, "submit")
    assert r.status_code == 200, r.text
    return r.json()


def test_lists_only_submitted_audits_with_the_key_permission(api, public, tenant, in_tenant):
    """AC-011-01: only this tenant's submitted audits, paged by cursor."""
    cl = checklist(in_tenant, tenant)
    first = submitted(api, tenant, cl)
    second = submitted(api, tenant, cl)
    started(api, tenant, cl)  # in progress: not listed

    assert public.get("/v1/audits", headers=key(api, tenant, {})).status_code == 403
    page = public.get("/v1/audits", headers=key(api, tenant), params={"limit": 1})
    assert page.status_code == 200, page.text
    body = page.json()
    # Both were submitted at the fixed test clock, so the id breaks the tie.
    order = sorted([first["id"], second["id"]], reverse=True)
    assert [a["id"] for a in body["items"]] == order[:1]
    item = body["items"][0]
    assert (item["rating"], item["companyId"]) == ("good", COMPANY)
    rest = public.get(
        "/v1/audits", headers=key(api, tenant), params={"limit": 1, "cursor": body["nextCursor"]}
    ).json()
    assert [a["id"] for a in rest["items"]] == order[1:]
    assert rest["nextCursor"] is None


def test_one_audit_has_its_shown_answers_and_file_names(api, public, tenant, in_tenant, db_rows):
    """FR-011-13: answers with question, section, answer and comment; the hidden question is
    left out; files are named, never served."""
    cl = checklist(in_tenant, tenant)
    audit = submitted(api, tenant, cl)
    q = cl["q"]
    db_rows(
        tenant,
        "INSERT INTO audits.attachments (id, tenant_id, audit_id, question_id, kind,"
        " content_type, size, file_name, storage_key, state, added_by)"
        " VALUES (%s, %s, %s, %s, 'photo', 'image/jpeg', 2048, 'exit.jpg', 'secret/key',"
        " 'stored', %s)",
        (new_id(), tenant, audit["id"], q["q1"], "1" * 32),
    )
    res = public.get(f"/v1/audits/{audit['id']}", headers=key(api, tenant))
    assert res.status_code == 200, res.text
    body = res.json()
    answers = {a["questionId"]: a for a in body["answers"]}
    assert set(answers) == {q["q1"], q["q3"]}  # q2 shows only when q1 is No
    exit_answer = answers[q["q1"]]
    assert exit_answer["question"] == "Is the exit clear?"
    assert exit_answer["section"] == "Exits"
    assert exit_answer["answer"] == ["Yes"]
    assert exit_answer["comment"] == "Clear and marked"
    assert (exit_answer["score"], exit_answer["maxScore"], exit_answer["failed"]) == (1, 1, False)
    assert answers[q["q3"]]["answer"] == 4
    assert body["attachments"] == [
        {
            "questionId": q["q1"],
            "fileName": "exit.jpg",
            "kind": "photo",
            "contentType": "image/jpeg",
            "size": 2048,
        }
    ]
    assert "secret/key" not in res.text


def test_updated_since_returns_only_changed_audits(api, public, tenant, in_tenant, db_rows):
    """AC-011-01: incremental loads."""
    cl = checklist(in_tenant, tenant)
    old, new = submitted(api, tenant, cl), submitted(api, tenant, cl)
    earlier = NOW - timedelta(days=3)
    db_rows(tenant, "UPDATE audits.audits SET updated_at = %s WHERE id = %s", (earlier, old["id"]))
    since = (NOW - timedelta(days=1)).isoformat()
    res = public.get("/v1/audits", headers=key(api, tenant), params={"updatedSince": since})
    assert [a["id"] for a in res.json()["items"]] == [new["id"]]


def test_filters_and_key_limits(api, public, tenant, in_tenant):
    cl, other = checklist(in_tenant, tenant), checklist(in_tenant, tenant, name="Kitchen")
    kept = submitted(api, tenant, cl)
    submitted(api, tenant, other)
    res = public.get("/v1/audits", headers=key(api, tenant), params={"checklistId": cl["id"]})
    assert [a["id"] for a in res.json()["items"]] == [kept["id"]]
    elsewhere = key(api, tenant, companies=["f" * 32])
    assert public.get("/v1/audits", headers=elsewhere).json()["items"] == []
    assert public.get(f"/v1/audits/{kept['id']}", headers=elsewhere).status_code == 404
    bad = public.get("/v1/audits", headers=key(api, tenant), params={"companyId": "x"})
    assert bad.status_code == 422


def test_another_tenant_sees_nothing(api, public, tenant, in_tenant):
    """AC-011-07."""
    cl = checklist(in_tenant, tenant)
    audit = submitted(api, tenant, cl)
    other = new_id()
    assert public.get(f"/v1/audits/{audit['id']}", headers=key(api, other)).status_code == 404
    assert public.get("/v1/audits", headers=key(api, other)).json()["items"] == []


def test_a_person_grant_is_refused(api, public, tenant):
    res = public.get("/v1/audits", headers={HEADER: api.as_user(tenant)["X-Access-Grant"]})
    assert (res.status_code, res.json()["error"]["code"]) == (401, "grant_invalid")
