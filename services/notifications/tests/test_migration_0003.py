"""Action copies and the sweeper's tenant list (006 T25; plan A13, A18; AC-006-12)."""

from datetime import UTC, datetime, timedelta

import psycopg
import pytest
from getaudits_shared.ids import new_id
from psycopg import sql

NOW = datetime(2027, 1, 6, 12, 0, tzinfo=UTC)


def as_tenant(conn: psycopg.Connection, tenant_id: str) -> None:
    conn.execute(sql.SQL("SET LOCAL app.tenant_id = {}").format(sql.Literal(tenant_id)))


def add_copy(conn, tenant: str, due_at, status: str = "open", archived: bool = False) -> str:
    action_id = new_id()
    conn.execute(
        "INSERT INTO notifications.action_copies (tenant_id, action_id, status, archived, due_at,"
        " moved_at) VALUES (%s, %s, %s, %s, %s, %s)",
        (tenant, action_id, status, archived, due_at, NOW - timedelta(days=10)),
    )
    return action_id


def add_custom(conn, tenant: str, feature: str = "actions", enabled: bool = True) -> None:
    conn.execute(
        "INSERT INTO notifications.custom_notifications (tenant_id, id, name, feature, enabled)"
        " VALUES (%s, %s, 'N', %s, %s)",
        (tenant, new_id(), feature, enabled),
    )


def add_item(conn, tenant: str, created_at) -> None:
    conn.execute(
        "INSERT INTO notifications.items (tenant_id, id, user_id, key, title, created_at)"
        " VALUES (%s, %s, %s, 'k', 'T', %s)",
        (tenant, new_id(), "1" * 32, created_at),
    )


def tenants(migrated_db, now=NOW) -> set[str]:
    with migrated_db.app() as conn:
        rows = conn.execute("SELECT notifications.tenants_with_sweep_work(%s)", (now,)).fetchall()
    return {r[0] for r in rows}


def fill(migrated_db, tenant: str, fn) -> None:
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, tenant)
        fn(conn)


def test_action_copies_force_row_security_and_keep_tenants_apart(migrated_db):
    with migrated_db.admin() as conn:
        row = conn.execute(
            "SELECT relrowsecurity, relforcerowsecurity FROM pg_class c"
            " JOIN pg_namespace n ON n.oid = c.relnamespace"
            " WHERE n.nspname = 'notifications' AND c.relname = 'action_copies'"
        ).fetchone()
    assert row == (True, True)
    a, b = new_id(), new_id()
    fill(migrated_db, a, lambda conn: add_copy(conn, a, NOW))
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, b)
        assert conn.execute("SELECT count(*) FROM notifications.action_copies").fetchone() == (0,)
        with pytest.raises(psycopg.errors.InsufficientPrivilege), conn.transaction():
            add_copy(conn, a, NOW)
        with pytest.raises(psycopg.errors.InsufficientPrivilege), conn.transaction():
            conn.execute("DELETE FROM notifications.action_copies")


def test_job_role_cannot_sign_in_or_bypass_security(migrated_db):
    with migrated_db.admin() as conn:
        row = conn.execute(
            "SELECT rolbypassrls, rolsuper, rolcanlogin FROM pg_roles"
            " WHERE rolname = 'notifications_job'"
        ).fetchone()
    assert row == (False, False, False)


def test_tenant_list_names_only_tenants_with_work(migrated_db):
    overdue, closed, no_rule, old_items, fresh = (new_id() for _ in range(5))

    def overdue_fn(conn):
        add_copy(conn, overdue, NOW - timedelta(days=2))
        add_custom(conn, overdue)

    def closed_fn(conn):
        add_copy(conn, closed, NOW - timedelta(days=2), status="closed")
        add_copy(conn, closed, NOW - timedelta(days=2), archived=True)
        add_copy(conn, closed, NOW + timedelta(days=2))
        add_custom(conn, closed)

    def no_rule_fn(conn):
        add_copy(conn, no_rule, NOW - timedelta(days=2))
        add_custom(conn, no_rule, feature="audits")
        add_custom(conn, no_rule, enabled=False)

    fill(migrated_db, overdue, overdue_fn)
    fill(migrated_db, closed, closed_fn)
    fill(migrated_db, no_rule, no_rule_fn)
    fill(migrated_db, old_items, lambda conn: add_item(conn, old_items, NOW - timedelta(days=91)))
    fill(migrated_db, fresh, lambda conn: add_item(conn, fresh, NOW - timedelta(days=89)))
    found = tenants(migrated_db)
    assert overdue in found and old_items in found
    assert not {closed, no_rule, fresh} & found


def test_the_tenant_function_returns_ids_only(migrated_db):
    with migrated_db.admin() as conn:
        row = conn.execute(
            "SELECT p.prosecdef, pg_get_userbyid(p.proowner), pg_get_function_result(p.oid)"
            " FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace"
            " WHERE n.nspname = 'notifications' AND p.proname = 'tenants_with_sweep_work'"
        ).fetchone()
    assert row == (True, "notifications_job", "SETOF character")
