"""Governance settings (009 T14; FR-009-18, 20; plan A10).

Full users with the Governance row read and change them; every signed-in person gets what
audits and dates need through `/me`, and audits read the same through the internal
`governance` operation. Saving and Reset to defaults write the activity log.
"""

import asyncio

import pytest
from fastapi.testclient import TestClient
from getaudits_platform.internal_app import create_platform_internal_app

URL = "/api/platform/governance"
DEFAULTS = {
    "captureAtStart": "off",
    "captureAtCompletion": "off",
    "stampPhotos": False,
    "galleryPhotoDetails": False,
    "accuracy": "standard",
    "dateFormat": "D MMM YYYY",
}
STRICT = {
    "captureAtStart": "required",
    "captureAtCompletion": "optional",
    "stampPhotos": True,
    "galleryPhotoDetails": True,
    "accuracy": "strict",
    "dateFormat": "DD/MM/YYYY",
}


@pytest.fixture
def tenants(seed_factory):
    return seed_factory()


@pytest.fixture(scope="module")
def internal(migrated_db):
    app = create_platform_internal_app(database_url=migrated_db.app_url, open_timeout=5)
    loop = {"loop_factory": asyncio.SelectorEventLoop}
    with TestClient(app, backend_options=loop, raise_server_exceptions=False) as c:
        yield c


def fields(body):
    return {k: body[k] for k in DEFAULTS}


def me(api, tenant, kind):
    r = api.client.get("/api/platform/me", headers=api.as_user(tenant, kind))
    assert r.status_code == 200, r.text
    return r.json()["governance"]


def log(migrated_db, tenant_id):
    with migrated_db.admin() as conn:
        return conn.execute(
            "SELECT action, before, after FROM platform.activity_log"
            " WHERE tenant_id = %s AND entity_type = 'governance' ORDER BY at",
            (tenant_id,),
        ).fetchall()


def test_defaults_until_saved(api, tenants):
    a = tenants["a"]
    body = api.client.get(URL, headers=api.as_user(a, "admin")).json()
    assert fields(body) == DEFAULTS
    assert body["accuracyMeters"] == 100
    assert body["updatedAt"] is None
    assert me(api, a, "auditor") == {
        "captureAtStart": "off",
        "captureAtCompletion": "off",
        "stampPhotos": False,
        "galleryPhotoDetails": False,
        "accuracyMeters": 100,
        "dateFormat": "D MMM YYYY",
        "passwordSignIn": True,
        "mobileSignIn": False,
        "minPasswordLength": 10,
        "sessionIdleMinutes": 15,
    }


def test_saving_applies_to_me_and_audits_and_writes_the_log(api, tenants, internal, migrated_db):
    a = tenants["a"]
    r = api.client.put(URL, json=STRICT, headers=api.as_user(a, "admin"))
    assert r.status_code == 200, r.text
    body = r.json()
    assert fields(body) == STRICT
    assert body["accuracyMeters"] == 25
    assert body["updatedBy"] == a["users"]["admin"]["id"]
    assert me(api, a, "auditor")["captureAtStart"] == "required"
    assert me(api, a, "auditor")["dateFormat"] == "DD/MM/YYYY"

    answer = internal.post(
        "/invoke", json={"op": "governance", "tenant_id": a["tenant_id"], "args": {}}
    ).json()
    assert answer["ok"] is True
    assert answer["result"] == {
        "captureAtStart": "required",
        "captureAtCompletion": "optional",
        "stampPhotos": True,
        "galleryPhotoDetails": True,
        "accuracyMeters": 25,
        "dateFormat": "DD/MM/YYYY",
    }
    # The other tenant keeps the defaults.
    assert me(api, tenants["b"], "admin")["captureAtStart"] == "off"

    [(action, before, after)] = log(migrated_db, a["tenant_id"])
    assert action == "update"
    assert before["capture_at_start"] == "off"
    assert after["capture_at_start"] == "required"


def test_reset_to_defaults_restores_them_and_writes_the_log(api, tenants, migrated_db):
    b = tenants["b"]
    api.client.put(URL, json=STRICT, headers=api.as_user(b, "admin"))
    r = api.client.post(f"{URL}/reset", headers=api.as_user(b, "admin"))
    assert r.status_code == 200, r.text
    assert fields(r.json()) == DEFAULTS
    assert r.json()["updatedAt"] is not None
    assert me(api, b, "admin")["accuracyMeters"] == 100
    actions = [row[0] for row in log(migrated_db, b["tenant_id"])]
    assert actions == ["update", "reset"]


def test_only_full_users_with_the_governance_row_read_or_change_it(api, tenants):
    a = tenants["a"]
    auditor = api.as_user(a, "auditor")
    assert api.client.get(URL, headers=auditor).status_code == 403
    assert api.client.put(URL, json=STRICT, headers=auditor).status_code == 403
    assert api.client.post(f"{URL}/reset", headers=auditor).status_code == 403


def test_values_outside_the_choices_are_refused(api, tenants):
    a = tenants["a"]
    admin = api.as_user(a, "admin")
    for wrong in (
        {**STRICT, "captureAtStart": "always"},
        {**STRICT, "accuracy": "exact"},
        {**STRICT, "dateFormat": "YY/MM/DD"},
        {k: v for k, v in STRICT.items() if k != "stampPhotos"},
    ):
        assert api.client.put(URL, json=wrong, headers=admin).status_code == 422
