"""Joining schema (033 T2; AC-033-09, 12; constitution 2, 4)."""

import psycopg
import pytest
from alembic import command
from getaudits_shared.ids import new_id
from psycopg import sql

KEPT = ["invitations", "settings", "activity_log"]
TABLES = [*KEPT, "public_tries", "outbox"]


def as_tenant(conn, tenant_id):
    conn.execute(sql.SQL("SET LOCAL app.tenant_id = {}").format(sql.Literal(tenant_id)))


def add(conn, tenant_id):
    conn.execute(
        "INSERT INTO joining.invitations (tenant_id, id, kind, email, details, company_name,"
        " invited_by, invited_by_name, state, secret_hash, created_at, updated_at, ends_at)"
        " VALUES (%s, %s, 'person', 'a@example.com', '{}', 'A', %s, 'B', 'waiting', %s, now(),"
        " now(), now())",
        (tenant_id, new_id(), new_id(), new_id() * 2),
    )


@pytest.mark.parametrize("table", TABLES)
def test_row_security_is_forced(migrated_db, table):
    with migrated_db.admin() as conn:
        row = conn.execute(
            "SELECT relrowsecurity, relforcerowsecurity FROM pg_class WHERE oid = %s::regclass",
            (f"joining.{table}",),
        ).fetchone()
    assert row == (True, True)


def test_a_tenant_sees_and_writes_only_its_own(migrated_db):
    a, b = new_id(), new_id()
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, a)
        add(conn, a)
        with pytest.raises(psycopg.errors.InsufficientPrivilege), conn.transaction():
            add(conn, b)
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, b)
        assert conn.execute("SELECT count(*) FROM joining.invitations").fetchone() == (0,)
    with migrated_db.app() as conn, conn.transaction():
        assert conn.execute("SELECT count(*) FROM joining.invitations").fetchone() == (0,)


@pytest.mark.parametrize("table", KEPT)
def test_nothing_can_be_deleted(migrated_db, table):
    with migrated_db.app() as conn, pytest.raises(psycopg.errors.InsufficientPrivilege):
        conn.execute(sql.SQL("DELETE FROM joining.{}").format(sql.Identifier(table)))


def test_the_service_cannot_read_the_tries(migrated_db):
    with migrated_db.app() as conn, pytest.raises(psycopg.errors.InsufficientPrivilege):
        conn.execute("SELECT * FROM joining.public_tries")


def test_down_and_up_again(empty_db, make_alembic_config):
    config = make_alembic_config(empty_db.admin_url)
    command.upgrade(config, "head")
    command.downgrade(config, "base")
    with empty_db.admin() as conn:
        assert conn.execute("SELECT to_regclass('joining.invitations')").fetchone() == (None,)
    command.upgrade(config, "head")
