"""Feature 008 T4 (FR-008-02, 04; AC-008-01; plan A7): a tenant's industry and get started state.

`/me` says whether the get started page is still required: only for someone with full checklist
access, and only until the tenant is done. Done is set by the page (Skip to home, or finishing)
or by forms through the internal `get_started_done` operation when the first checklist is
published or a template is used; setting it again changes nothing.
"""

import asyncio

import pytest
from fastapi.testclient import TestClient
from getaudits_platform.internal_app import create_platform_internal_app

URL = "/api/platform/tenant/get-started"


@pytest.fixture
def tenants(seed_factory):
    # Fresh tenants per test: tests set a tenant done, so sharing them would make order matter.
    return seed_factory()


@pytest.fixture(scope="module")
def internal(migrated_db):
    app = create_platform_internal_app(database_url=migrated_db.app_url, open_timeout=5)
    loop = {"loop_factory": asyncio.SelectorEventLoop}
    with TestClient(app, backend_options=loop, raise_server_exceptions=False) as c:
        yield c


def me(api, tenant, kind):
    r = api.client.get("/api/platform/me", headers=api.as_user(tenant, kind))
    assert r.status_code == 200, r.text
    return r.json()["getStarted"]


def test_get_started_is_required_only_for_full_checklist_access_until_done(api, tenants):
    a = tenants["a"]
    assert me(api, a, "admin") == {"required": True, "industry": None}
    assert me(api, a, "auditor") == {"required": False, "industry": None}
    state = api.client.get(URL, headers=api.as_user(a, "admin")).json()
    assert state == {"industry": None, "done": False, "doneAt": None}

    r = api.client.put(URL, json={"industry": "retail"}, headers=api.as_user(a, "admin"))
    assert r.status_code == 200, r.text
    assert r.json()["industry"] == "retail" and r.json()["done"] is False
    assert me(api, a, "admin") == {"required": True, "industry": "retail"}

    r = api.client.put(URL, json={"done": True}, headers=api.as_user(a, "admin"))
    assert r.json()["done"] is True and r.json()["doneAt"]
    assert me(api, a, "admin") == {"required": False, "industry": "retail"}
    # The other tenant is untouched.
    assert me(api, tenants["b"], "admin") == {"required": True, "industry": None}


def test_only_full_checklist_access_may_change_it_and_industries_are_checked(api, tenants):
    b = tenants["b"]
    r = api.client.put(URL, json={"industry": "retail"}, headers=api.as_user(b, "auditor"))
    assert r.status_code == 403
    r = api.client.put(URL, json={"industry": "spaceships"}, headers=api.as_user(b, "admin"))
    assert r.status_code == 422
    r = api.client.put(URL, json={"done": False}, headers=api.as_user(b, "admin"))
    assert r.status_code == 422
    # Reading is open to every signed-in user of the tenant.
    assert api.client.get(URL, headers=api.as_user(b, "auditor")).status_code == 200


def test_forms_marks_it_done_once_through_the_internal_operation(api, tenants, internal):
    b = tenants["b"]
    admin = b["users"]["admin"]["id"]
    answer = internal.post(
        "/invoke",
        json={"op": "get_started_done", "tenant_id": b["tenant_id"], "args": {"user_id": admin}},
    ).json()
    assert answer == {"ok": True, "result": {"done": True, "changed": True}}
    first = api.client.get(URL, headers=api.as_user(b, "admin")).json()["doneAt"]
    again = internal.post(
        "/invoke",
        json={"op": "get_started_done", "tenant_id": b["tenant_id"], "args": {"user_id": admin}},
    ).json()
    assert again == {"ok": True, "result": {"done": True, "changed": False}}
    assert api.client.get(URL, headers=api.as_user(b, "admin")).json()["doneAt"] == first
    assert me(api, b, "admin")["required"] is False


def test_the_internal_operation_refuses_a_bad_user_id(internal, tenants):
    answer = internal.post(
        "/invoke",
        json={
            "op": "get_started_done",
            "tenant_id": tenants["a"]["tenant_id"],
            "args": {"user_id": "nope"},
        },
    ).json()
    assert answer["ok"] is False
