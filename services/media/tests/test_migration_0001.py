"""Media schema (009 T8, T9; AC-009-10; constitution 2, 4)."""

from datetime import UTC, datetime

import psycopg
import pytest
from alembic import command
from getaudits_shared.ids import new_id
from psycopg import sql

TABLES = ["items", "reports", "activity_log", "outbox", "inbox"]
AT = datetime(2027, 1, 6, 12, 0, tzinfo=UTC)


def as_tenant(conn: psycopg.Connection, tenant_id: str) -> None:
    conn.execute(sql.SQL("SET LOCAL app.tenant_id = {}").format(sql.Literal(tenant_id)))


def add_item(conn, tenant_id: str, **over) -> str:
    row = {
        "id": new_id(),
        "source": "audit",
        "record_id": new_id(),
        "kind": "photo",
        "content_type": "image/png",
        "file_name": "a.png",
        "captured_at": AT,
        "removed_at": None,
        "department_ids": [],
        **over,
    }
    conn.execute(
        "INSERT INTO media.items (tenant_id, id, source, record_id, kind, content_type,"
        " file_name, captured_at, department_ids, event_at, removed_at)"
        " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
        (
            tenant_id,
            row["id"],
            row["source"],
            row["record_id"],
            row["kind"],
            row["content_type"],
            row["file_name"],
            row["captured_at"],
            row["department_ids"],
            AT,
            row["removed_at"],
        ),
    )
    return row["id"]


def test_up_and_down(empty_db, make_alembic_config):
    cfg = make_alembic_config(empty_db.admin_url)
    command.upgrade(cfg, "head")
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")


def test_app_role_cannot_bypass_row_security(migrated_db):
    with migrated_db.admin() as conn:
        rows = conn.execute(
            "SELECT rolname, rolbypassrls, rolsuper, rolcanlogin FROM pg_roles"
            " WHERE rolname IN ('media_app', 'media_owner') ORDER BY rolname"
        ).fetchall()
    assert rows == [("media_app", False, False, True), ("media_owner", False, False, True)]


@pytest.mark.parametrize("table", TABLES)
def test_every_table_forces_row_security(migrated_db, table):
    with migrated_db.admin() as conn:
        row = conn.execute(
            "SELECT relrowsecurity, relforcerowsecurity FROM pg_class c"
            " JOIN pg_namespace n ON n.oid = c.relnamespace"
            " WHERE n.nspname = 'media' AND c.relname = %s",
            (table,),
        ).fetchone()
    assert row == (True, True)


def test_cross_tenant_rows_are_invisible_and_unwritable(migrated_db):
    """AC-009-10: one tenant never sees or writes another tenant's rows, in every table."""
    a, b = new_id(), new_id()
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, a)
        add_item(conn, a)
        conn.execute(
            "INSERT INTO media.inbox (tenant_id, event_id, kind, received_at)"
            " VALUES (%s, %s, 'media.added', now())",
            (a, new_id()),
        )
        conn.execute(
            "INSERT INTO media.reports (tenant_id, id, title, item_ids, created_at, expires_at)"
            " VALUES (%s, %s, 'Doors', %s, %s, %s)",
            (a, new_id(), [new_id()], AT, AT),
        )
        conn.execute(
            "INSERT INTO media.activity_log (id, tenant_id, action, entity_type, entity_id)"
            " VALUES (%s, %s, 'create', 'media_report', %s)",
            (new_id(), a, new_id()),
        )
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, b)
        for table in ("items", "reports", "activity_log", "inbox"):
            count = conn.execute(
                sql.SQL("SELECT count(*) FROM media.{}").format(sql.Identifier(table))
            ).fetchone()
            assert count == (0,), table
    with (
        migrated_db.app() as conn,
        pytest.raises(psycopg.errors.InsufficientPrivilege),
        conn.transaction(),
    ):
        as_tenant(conn, b)
        add_item(conn, a)


@pytest.mark.parametrize("table", ["items", "reports", "activity_log"])
def test_nothing_is_deleted(migrated_db, table):
    with (
        migrated_db.app() as conn,
        pytest.raises(psycopg.errors.InsufficientPrivilege),
        conn.transaction(),
    ):
        as_tenant(conn, new_id())
        conn.execute(sql.SQL("DELETE FROM media.{}").format(sql.Identifier(table)))


def test_activity_log_is_append_only(migrated_db):
    with (
        migrated_db.app() as conn,
        pytest.raises(psycopg.errors.InsufficientPrivilege),
        conn.transaction(),
    ):
        as_tenant(conn, new_id())
        conn.execute("UPDATE media.activity_log SET action = 'x'")


def test_constraints_hold(migrated_db):
    tenant = new_id()

    def refused(**over) -> None:
        with (
            migrated_db.app() as conn,
            pytest.raises(psycopg.errors.IntegrityError),
            conn.transaction(),
        ):
            as_tenant(conn, tenant)
            add_item(conn, tenant, **over)

    refused(kind="audio")
    refused(source="report")
    refused(department_ids=["not-an-id"])
    refused(department_ids=["e" * 32, None])
    refused(department_ids=[None])
    # A file in the gallery needs its name; a removed one may have only its keys.
    refused(file_name=None)
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, tenant)
        add_item(
            conn,
            tenant,
            kind=None,
            content_type=None,
            file_name=None,
            captured_at=None,
            removed_at=AT,
        )
