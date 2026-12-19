"""Audits schema (005 T5; plan data model, A2, A11, A13; AC-005-13; constitution 2, 4)."""

from datetime import UTC, date, datetime

import psycopg
import pytest
from alembic import command
from getaudits_shared.ids import new_id
from psycopg import sql
from psycopg.types.json import Jsonb

TABLES = [
    "checklists",
    "checklist_versions",
    "audits",
    "attachments",
    "report_counters",
    "activity_log",
    "outbox",
    "inbox",
    "saved_views",  # 006 T4, migration 0002
]
USER = "1" * 32
AT = datetime(2027, 1, 6, 12, 0, tzinfo=UTC)


def as_tenant(conn: psycopg.Connection, tenant_id: str) -> None:
    conn.execute(sql.SQL("SET LOCAL app.tenant_id = {}").format(sql.Literal(tenant_id)))


def add_version(conn, tenant_id: str) -> tuple[str, str]:
    checklist, version = new_id(), new_id()
    conn.execute(
        "INSERT INTO audits.checklists (tenant_id, id, name, status, version_id, event_at)"
        " VALUES (%s, %s, 'Safety', 'active', %s, %s)",
        (tenant_id, checklist, version, AT),
    )
    conn.execute(
        "INSERT INTO audits.checklist_versions (tenant_id, version_id, checklist_id,"
        " checklist_name, number, content, published_at) VALUES (%s, %s, %s, 'Safety', 1, %s, %s)",
        (tenant_id, version, checklist, Jsonb({"sections": []}), AT),
    )
    return checklist, version


def add_audit(conn, tenant_id: str, checklist: str, version: str, report_no: str = "") -> str:
    audit = new_id()
    conn.execute(
        "INSERT INTO audits.audits (id, tenant_id, report_no, company_id, company_name,"
        " location_id, location_name, time_zone, checklist_id, checklist_name, version_id,"
        " version_number, auditor_id, auditor_name, audit_date, started_at, started_by)"
        " VALUES (%s, %s, %s, %s, 'Company One', %s, 'Site One', 'UTC', %s, 'Safety', %s, 1,"
        " %s, 'Ada', %s, %s, %s)",
        (
            audit,
            tenant_id,
            report_no or f"AUD-{audit[:6].translate(str.maketrans('abcdef', '123456'))}",
            "c" * 32,
            "3" * 32,
            checklist,
            version,
            USER,
            date(2027, 1, 6),
            AT,
            USER,
        ),
    )
    return audit


def add_attachment(conn, tenant_id: str, audit: str) -> str:
    attachment = new_id()
    conn.execute(
        "INSERT INTO audits.attachments (id, tenant_id, audit_id, question_id, kind,"
        " content_type, size, file_name, storage_key, added_by)"
        " VALUES (%s, %s, %s, 'q1', 'photo', 'image/jpeg', 100, 'a.jpg', 'k', %s)",
        (attachment, tenant_id, audit, USER),
    )
    return attachment


def test_up_and_down(empty_db, make_alembic_config):
    cfg = make_alembic_config(empty_db.admin_url)
    command.upgrade(cfg, "head")
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")


def test_app_role_cannot_bypass_row_security(migrated_db):
    with migrated_db.admin() as conn:
        rows = conn.execute(
            "SELECT rolname, rolbypassrls, rolsuper, rolcanlogin FROM pg_roles"
            " WHERE rolname IN ('audits_app', 'audits_relay') ORDER BY rolname"
        ).fetchall()
    assert rows == [("audits_app", False, False, True), ("audits_relay", False, False, False)]


@pytest.mark.parametrize("table", TABLES)
def test_every_table_forces_row_security(migrated_db, table):
    with migrated_db.admin() as conn:
        row = conn.execute(
            "SELECT relrowsecurity, relforcerowsecurity FROM pg_class c"
            " JOIN pg_namespace n ON n.oid = c.relnamespace"
            " WHERE n.nspname = 'audits' AND c.relname = %s",
            (table,),
        ).fetchone()
    assert row == (True, True)


def test_cross_tenant_rows_are_invisible_and_unwritable(migrated_db):
    """AC-005-13: one tenant never sees or writes another tenant's rows, in every table."""
    a, b = new_id(), new_id()
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, a)
        checklist, version = add_version(conn, a)
        audit = add_audit(conn, a, checklist, version)
        add_attachment(conn, a, audit)
        conn.execute("INSERT INTO audits.report_counters (tenant_id) VALUES (%s)", (a,))
        conn.execute(
            "INSERT INTO audits.activity_log (id, tenant_id, user_id, action, entity_type,"
            " entity_id) VALUES (%s, %s, %s, 'start', 'audit', %s)",
            (new_id(), a, USER, audit),
        )
        conn.execute(
            "INSERT INTO audits.outbox (id, tenant_id, kind, data, created_at)"
            " VALUES (%s, %s, 'x', '{}', now())",
            (new_id(), a),
        )
        conn.execute(
            "INSERT INTO audits.inbox (tenant_id, event_id, kind, received_at)"
            " VALUES (%s, %s, 'x', now())",
            (a, new_id()),
        )
        conn.execute(
            "INSERT INTO audits.saved_views (id, tenant_id, owner_id, list, name, query, shared)"
            " VALUES (%s, %s, %s, 'audits', 'Shared', '{}', true)",
            (new_id(), a, USER),
        )
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, b)
        for table in TABLES:
            count = conn.execute(
                sql.SQL("SELECT count(*) FROM audits.{}").format(sql.Identifier(table))
            ).fetchone()
            assert count == (0,), table
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            add_version(conn, a)
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, b)
        with pytest.raises(psycopg.errors.ForeignKeyViolation):
            # Another tenant's checklist version cannot be used: the key includes the tenant.
            add_audit(conn, b, checklist, version)
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, b)
        with pytest.raises(psycopg.errors.ForeignKeyViolation):
            add_attachment(conn, b, audit)
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, a)
        assert conn.execute("SELECT count(*) FROM audits.audits").fetchone() == (1,)


def test_without_a_tenant_nothing_is_visible(migrated_db):
    with migrated_db.app() as conn, conn.transaction():
        assert conn.execute("SELECT count(*) FROM audits.audits").fetchone() == (0,)


@pytest.mark.parametrize("table", TABLES[:6])
def test_app_role_never_deletes(migrated_db, table):
    """Constitution Article 4: audits are archived, never deleted."""
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, new_id())
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute(sql.SQL("DELETE FROM audits.{}").format(sql.Identifier(table)))


def test_report_numbers_are_unique_per_tenant(migrated_db):
    tenant = new_id()
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, tenant)
        checklist, version = add_version(conn, tenant)
        add_audit(conn, tenant, checklist, version, "AUD-000001")
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, tenant)
        with pytest.raises(psycopg.errors.UniqueViolation):
            add_audit(conn, tenant, checklist, version, "AUD-000001")


@pytest.mark.parametrize(
    ("column", "value"),
    [
        ("status", 3),
        ("report_no", "AUD-12"),
        ("percentage", 101),
        ("revision", -1),
        ("answers", Jsonb([])),
        ("archive_reason", "x" * 501),
    ],
)
def test_audit_checks(migrated_db, column, value):
    tenant = new_id()
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, tenant)
        checklist, version = add_version(conn, tenant)
        audit = add_audit(conn, tenant, checklist, version)
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, tenant)
        with pytest.raises(psycopg.errors.CheckViolation):
            conn.execute(
                sql.SQL("UPDATE audits.audits SET {} = %s WHERE id = %s").format(
                    sql.Identifier(column)
                ),
                (value, audit),
            )


def test_submitted_needs_a_submission_time(migrated_db):
    tenant = new_id()
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, tenant)
        checklist, version = add_version(conn, tenant)
        audit = add_audit(conn, tenant, checklist, version)
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, tenant)
        with pytest.raises(psycopg.errors.CheckViolation):
            conn.execute("UPDATE audits.audits SET status = 2 WHERE id = %s", (audit,))


@pytest.mark.parametrize(
    ("column", "value"),
    [("state", "lost"), ("kind", "video"), ("size", 0), ("size", 10485761), ("file_name", " ")],
)
def test_attachment_checks(migrated_db, column, value):
    tenant = new_id()
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, tenant)
        checklist, version = add_version(conn, tenant)
        attachment = add_attachment(conn, tenant, add_audit(conn, tenant, checklist, version))
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, tenant)
        with pytest.raises(psycopg.errors.CheckViolation):
            conn.execute(
                sql.SQL("UPDATE audits.attachments SET {} = %s WHERE id = %s").format(
                    sql.Identifier(column)
                ),
                (value, attachment),
            )
