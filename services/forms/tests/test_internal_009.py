"""Forms internal `published_checklists` for configuration health (009 T12; FR-009-17; A9)."""

import asyncio

import pytest
from fastapi.testclient import TestClient
from getaudits_forms.internal_app import create_forms_internal_app

from .test_drafts_api import (
    create,
    draft,
    hexid,
    publish,
    ready,
    save,
    with_questions,
    yes_no,
)


@pytest.fixture(scope="module")
def internal(migrated_db):
    app = create_forms_internal_app(database_url=migrated_db.app_url, open_timeout=5)
    loop = {"loop_factory": asyncio.SelectorEventLoop}
    with TestClient(app, backend_options=loop, raise_server_exceptions=False) as client:
        yield client


def invoke(internal, tenant, op, **args):
    return internal.post("/invoke", json={"op": op, "tenant_id": tenant, "args": args}).json()


def passing_only(api, tenant, name) -> str:
    cid = create(api, tenant, name)["id"]
    d = draft(api, tenant, cid)
    question = yes_no(text="Temperature noted?")
    for option in question["options"]:
        option.pop("failed", None)
    res = save(api, tenant, cid, d["revision"], with_questions(d["content"], question))
    assert res.status_code == 200, res.text
    return cid


def test_published_checklists_say_whether_a_choice_fails(api, tenant, internal):
    failing, _ = ready(api, tenant, "Bakery check")
    assert publish(api, tenant, failing).status_code == 200
    plain = passing_only(api, tenant, "Cold room log")
    assert publish(api, tenant, plain).status_code == 200
    ready(api, tenant, "Draft only")  # never published: not listed
    out = invoke(internal, tenant, "published_checklists")
    assert out["ok"], out
    expected = [
        {"id": failing, "name": "Bakery check", "departmentIds": [], "failingChoices": True},
        {"id": plain, "name": "Cold room log", "departmentIds": [], "failingChoices": False},
    ]
    # In id order, a page at a time; one page here (CodeAnt on #412: no silent cap).
    assert out["result"]["checklists"] == sorted(expected, key=lambda c: c["id"])
    assert out["result"]["next"] is None
    first = min(failing, plain)
    after = invoke(internal, tenant, "published_checklists", after=first)
    assert [c["id"] for c in after["result"]["checklists"]] == [max(failing, plain)]
    bad = invoke(internal, tenant, "published_checklists", after="nope")
    assert bad["ok"] is False
    other = invoke(internal, hexid(), "published_checklists")
    assert other["result"]["checklists"] == []
