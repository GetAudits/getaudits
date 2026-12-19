"""Task T24: the local stack prepares a migrated, seeded database and the files the stack reads."""

from __future__ import annotations

import importlib.util
import json
import os
import uuid
from pathlib import Path

import psycopg
import pytest

STACK = Path(__file__).resolve().parents[1] / "local-stack.py"
_spec = importlib.util.spec_from_file_location("local_stack", STACK)
assert _spec is not None and _spec.loader is not None
stack = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(stack)

ADMIN_URL = os.environ.get(
    "GETAUDITS_TEST_DATABASE_URL", "postgresql://postgres:postgres@localhost:5433/getaudits"
)


def _postgres_up() -> bool:
    try:
        psycopg.connect(ADMIN_URL, connect_timeout=3).close()
    except psycopg.OperationalError:
        return False
    return True


pytestmark = pytest.mark.skipif(not _postgres_up(), reason="local Postgres is not running")


def test_prepare_builds_a_fresh_seeded_database(tmp_path: Path) -> None:
    name = f"ga_e2e_test_{uuid.uuid4().hex[:8]}"
    try:
        seed = stack.prepare(ADMIN_URL, name, tmp_path)
        users = json.loads((tmp_path / "users.json").read_text(encoding="utf-8"))
        assert users["e2e-a-admin"] == seed["a"]["tenant_id"]
        assert users["e2e-b-auditor"] == seed["b"]["tenant_id"]
        assert json.loads((tmp_path / "seed.json").read_text(encoding="utf-8")) == seed
        # Invitations from the fake identity start empty on every prepare (T17).
        assert (tmp_path / "invites.jsonl").read_text(encoding="utf-8") == ""

        # 003 T17: the forms schema is migrated in the same database, and an ES256 key file
        # exists for the platform's local grant signer.
        with psycopg.connect(stack.forms_url(ADMIN_URL, name)) as conn:
            assert conn.execute("SELECT current_user").fetchone() == ("forms_app",)
            assert conn.execute("SELECT count(*) FROM forms.checklists").fetchone() == (0,)
        # 004 T15: and the schedules schema, with the daily job's tenant list.
        with psycopg.connect(stack.schedules_url(ADMIN_URL, name)) as conn:
            assert conn.execute("SELECT current_user").fetchone() == ("schedules_app",)
            assert conn.execute("SELECT count(*) FROM schedules.schedules").fetchone() == (0,)
            assert conn.execute(
                "SELECT count(*) FROM schedules.tenants_to_extend('2100-01-01')"
            ).fetchone() == (0,)
        from getaudits_shared.access_grant import LocalSigner

        assert LocalSigner.from_pem_file(tmp_path / stack.ACCESS_KEY).public_key() is not None

        # The platform role can sign in with the stack's url and sees rows only with a tenant set.
        app_url = stack.app_url(ADMIN_URL, name)
        with psycopg.connect(app_url) as conn:
            assert conn.execute("SELECT count(*) FROM platform.companies").fetchone() == (0,)

        # Running it again starts from scratch rather than adding a second seed.
        stack.prepare(ADMIN_URL, name, tmp_path)
        with psycopg.connect(stack.with_database(ADMIN_URL, name)) as conn:
            assert conn.execute("SELECT count(*) FROM platform.tenants").fetchone() == (2,)
    finally:
        stack.drop_database(ADMIN_URL, name)


def test_refuses_database_names_outside_the_stack_pattern(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="not a stack database name"):
        stack.prepare(ADMIN_URL, "getaudits", tmp_path)


def test_platform_environment_points_at_the_issuer_and_database() -> None:
    env = stack.platform_env(ADMIN_URL, "getaudits_e2e")
    assert env["GETAUDITS_COGNITO_ISSUER"] == f"http://127.0.0.1:{stack.ISSUER_PORT}"
    assert (
        env["GETAUDITS_JWKS_URL"] == f"http://127.0.0.1:{stack.ISSUER_PORT}/.well-known/jwks.json"
    )
    assert env["GETAUDITS_COGNITO_CLIENT_ID"] == stack.CLIENT_ID
    assert "platform_app" in env["GETAUDITS_DATABASE_URL"]
    assert env["GETAUDITS_DATABASE_URL"].endswith("/getaudits_e2e")
    # Invitations go to the fake identity, whose log the issuer reads (002 T17).
    assert env["GETAUDITS_IDENTITY"] == "fake"
    assert env["GETAUDITS_FAKE_IDENTITY_LOG"].endswith("invites.jsonl")

    # 003 T17: the platform signs access grants with the stack's local key.
    assert env["GETAUDITS_ACCESS_SIGNER"] == "local"
    assert env["GETAUDITS_ACCESS_KEY_FILE"].endswith(stack.ACCESS_KEY)


def test_forms_environment_verifies_grants_from_the_platform() -> None:
    env = stack.forms_env(ADMIN_URL, "getaudits_e2e")
    assert "forms_app" in env["GETAUDITS_DATABASE_URL"]
    assert env["GETAUDITS_DATABASE_URL"].endswith("/getaudits_e2e")
    assert env["GETAUDITS_COGNITO_ISSUER"] == f"http://127.0.0.1:{stack.ISSUER_PORT}"
    assert env["GETAUDITS_ACCESS_JWKS_URL"] == (
        f"http://127.0.0.1:{stack.PLATFORM_PORT}/api/platform/access-keys.json"
    )
    assert stack.FORMS_PORT == 8703


def test_schedules_environment_verifies_grants_from_the_platform() -> None:
    env = stack.schedules_env(ADMIN_URL, "getaudits_e2e")
    assert "schedules_app" in env["GETAUDITS_DATABASE_URL"]
    assert env["GETAUDITS_DATABASE_URL"].endswith("/getaudits_e2e")
    assert env["GETAUDITS_COGNITO_ISSUER"] == f"http://127.0.0.1:{stack.ISSUER_PORT}"
    assert env["GETAUDITS_ACCESS_JWKS_URL"] == (
        f"http://127.0.0.1:{stack.PLATFORM_PORT}/api/platform/access-keys.json"
    )
    assert stack.SCHEDULES_PORT == 8704
