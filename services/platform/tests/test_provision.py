"""Feature 013: an operator provisions a tenant and its first Owner through the migration app."""

import uuid
from pathlib import Path

from fastapi.testclient import TestClient
from getaudits_platform.identity import FakeIdentity, IdentityError
from getaudits_platform.migrate_app import create_migrate_app

PLATFORM_DIR = Path(__file__).resolve().parents[1]
APP_PASSWORD = "platform-app-local-test"


def app(url: str, identity) -> TestClient:
    return TestClient(
        create_migrate_app(
            database_url=url,
            app_password=APP_PASSWORD,
            migrations_dir=PLATFORM_DIR / "migrations",
            identity=identity,
        )
    )


def event(code: str, email: str = "owner@example.test") -> dict:
    return {
        "action": "provision-tenant",
        "name": "Example Foods",
        "code": code,
        "owner": {"email": email, "first_name": "Asha", "last_name": "Rao"},
    }


def new_code() -> str:
    return f"P{uuid.uuid4().hex[:10].upper()}"


class FailingIdentity(FakeIdentity):
    def invite(self, **kwargs) -> str:
        raise IdentityError("identity_unavailable", "down")


def test_creates_the_tenant_and_an_owner_who_can_sign_in(migrated_db):
    identity = FakeIdentity()
    code = new_code()
    r = app(migrated_db.admin_url, identity).post("/events", json=event(code.lower()))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "ok"
    sub = identity.users["owner@example.test"]["sub"]
    assert identity.users["owner@example.test"]["tenant_id"] == body["tenant_id"]
    with migrated_db.admin() as conn:
        tenant = conn.execute(
            "SELECT name, code FROM platform.tenants WHERE id = %s", (body["tenant_id"],)
        ).fetchone()
        user = conn.execute(
            "SELECT auth_subject, is_owner, licence_type, email FROM platform.users WHERE id = %s",
            (body["owner_user_id"],),
        ).fetchone()
        roles = conn.execute(
            "SELECT r.name FROM platform.user_roles ur JOIN platform.roles r ON r.id = ur.role_id"
            " WHERE ur.user_id = %s",
            (body["owner_user_id"],),
        ).fetchall()
    with migrated_db.admin() as conn:
        company = conn.execute(
            "SELECT name, code FROM platform.companies WHERE id = %s", (body["company_id"],)
        ).fetchone()
        logged = conn.execute(
            "SELECT user_id, action FROM platform.activity_log"
            " WHERE entity_type = 'company' AND entity_id = %s",
            (body["company_id"],),
        ).fetchall()
    # The host lets nobody in without a company in scope, so the Owner gets one.
    assert company == ("Example Foods", f"{code}-CO-00001")
    assert logged == [(body["owner_user_id"], "create")]
    assert tenant == ("Example Foods", code)
    assert user == (sub, True, "FULL", "owner@example.test")
    assert roles == [("Owner",)]


def test_a_taken_code_is_refused_and_nobody_is_invited(migrated_db):
    code = new_code()
    first = FakeIdentity()
    assert app(migrated_db.admin_url, first).post("/events", json=event(code)).status_code == 200
    second = FakeIdentity()
    r = app(migrated_db.admin_url, second).post(
        "/events", json=event(code, email="other@example.test")
    )
    assert r.status_code == 400
    assert r.json()["error"] == "tenant_exists"
    assert second.users == {}


def test_a_failed_invite_keeps_nothing_so_the_request_can_be_repeated(migrated_db):
    code = new_code()
    r = app(migrated_db.admin_url, FailingIdentity()).post("/events", json=event(code))
    assert r.status_code == 502
    with migrated_db.admin() as conn:
        assert (
            conn.execute("SELECT 1 FROM platform.tenants WHERE code = %s", (code,)).fetchone()
            is None
        )
    assert (
        app(migrated_db.admin_url, FakeIdentity()).post("/events", json=event(code)).status_code
        == 200
    )


def test_invalid_requests_and_unknown_actions_are_refused(migrated_db):
    c = app(migrated_db.admin_url, FakeIdentity())
    bad = event("no spaces!")
    assert c.post("/events", json=bad).json()["error"] == "invalid"
    missing_owner = {**event(new_code()), "owner": None}
    assert c.post("/events", json=missing_owner).status_code == 400
    bad_email = event(new_code(), email="not-an-email")
    assert c.post("/events", json=bad_email).json()["error"] == "invalid"
    assert c.post("/events", json={"action": "drop-everything"}).status_code == 400
