"""harden_role works for a migration user that is not a superuser, as on RDS and Aurora."""

import psycopg
import pytest
from psycopg import sql

from getaudits_shared.ids import new_id
from getaudits_shared.roles import harden_role


def test_rejects_a_name_that_is_not_a_role():
    with pytest.raises(ValueError):
        harden_role("x; DROP ROLE y")


def test_login_false_also_removes_login():
    assert "NOLOGIN" in harden_role("a_job", login=False)
    assert "NOLOGIN" not in harden_role("a_app")


@pytest.fixture
def migration_user(pg_url):
    """CREATEROLE and CREATEDB without superuser, like a managed database's master user."""
    name, password = f"mig_{new_id()[:12]}", new_id()
    with psycopg.connect(pg_url, autocommit=True) as admin:
        admin.execute(
            sql.SQL("CREATE ROLE {} LOGIN CREATEROLE CREATEDB PASSWORD {}").format(
                sql.Identifier(name), sql.Literal(password)
            )
        )
    url = psycopg.conninfo.make_conninfo(pg_url, user=name, password=password)
    created: list[str] = []
    yield url, created
    with psycopg.connect(pg_url, autocommit=True) as admin:
        for role in [*created, name]:
            admin.execute(sql.SQL("DROP ROLE IF EXISTS {}").format(sql.Identifier(role)))


def test_a_healthy_role_needs_no_superuser(migration_user):
    url, created = migration_user
    role = f"t_{new_id()[:12]}_app"
    created.append(role)
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute(f"CREATE ROLE {role} LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE")
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute(f"ALTER ROLE {role} NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE")
        conn.execute(harden_role(role))


def test_a_role_with_a_power_loses_it(pg_url, migration_user):
    url, created = migration_user
    role = f"t_{new_id()[:12]}_job"
    created.append(role)
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute(f"CREATE ROLE {role} LOGIN CREATEDB")
        conn.execute(harden_role(role, login=False))
    with psycopg.connect(pg_url, autocommit=True) as admin:
        row = admin.execute(
            "SELECT rolcanlogin, rolcreatedb FROM pg_roles WHERE rolname = %s", (role,)
        ).fetchone()
    assert row == (False, False)
