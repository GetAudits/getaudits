"""Analytics activity log (007 T13; FR-007-23; constitution 2 and 5)."""

import psycopg
import pytest
from getaudits_shared.ids import new_id
from psycopg import sql


def as_tenant(conn: psycopg.Connection, tenant_id: str) -> None:
    conn.execute(sql.SQL("SET LOCAL app.tenant_id = {}").format(sql.Literal(tenant_id)))


def add_row(conn, tenant_id: str) -> str:
    row_id = new_id()
    conn.execute(
        "INSERT INTO analytics.activity_log (id, tenant_id, user_id, user_name, action,"
        " entity_type, entity_id, after) VALUES (%s, %s, %s, 'Ada', 'export',"
        " 'analytics_export', %s, '{\"type\": \"audits\"}')",
        (row_id, tenant_id, new_id(), new_id()),
    )
    return row_id


def test_activity_log_forces_row_security(migrated_db):
    with migrated_db.admin() as conn:
        row = conn.execute(
            "SELECT relrowsecurity, relforcerowsecurity FROM pg_class c"
            " JOIN pg_namespace n ON n.oid = c.relnamespace"
            " WHERE n.nspname = 'analytics' AND c.relname = 'activity_log'"
        ).fetchone()
    assert row == (True, True)


def test_another_tenants_activity_is_invisible_and_unwritable(migrated_db):
    a, b = new_id(), new_id()
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, a)
        add_row(conn, a)
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, b)
        assert conn.execute("SELECT count(*) FROM analytics.activity_log").fetchone() == (0,)
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            add_row(conn, a)


def test_activity_log_is_append_only_for_the_app(migrated_db):
    tenant = new_id()
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, tenant)
        add_row(conn, tenant)
    for statement in (
        "UPDATE analytics.activity_log SET action = 'changed'",
        "DELETE FROM analytics.activity_log",
    ):
        with (
            migrated_db.app() as conn,
            conn.transaction(),
            pytest.raises(psycopg.errors.InsufficientPrivilege),
        ):
            as_tenant(conn, tenant)
            conn.execute(statement)
