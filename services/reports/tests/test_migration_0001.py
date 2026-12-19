"""Reports schema (006 T18; plan A14; constitution 2, 4)."""

from datetime import UTC, datetime

import psycopg
import pytest
from alembic import command
from getaudits_shared.ids import new_id
from psycopg import sql
from psycopg.types.json import Jsonb

TABLES = [
    "audit_results",
    "action_facts",
    "reports",
    "settings",
    "logos",
    "outbox",
    "inbox",
]
# Business tables: nothing in them is ever deleted (constitution Article 4).
KEPT = TABLES[:5]
AT = datetime(2027, 1, 6, 12, 0, tzinfo=UTC)


def as_tenant(conn: psycopg.Connection, tenant_id: str) -> None:
    conn.execute(sql.SQL("SET LOCAL app.tenant_id = {}").format(sql.Literal(tenant_id)))


def add_result(conn, tenant_id: str) -> str:
    audit = new_id()
    conn.execute(
        "INSERT INTO reports.audit_results (tenant_id, audit_id, checklist_id, company_id,"
        " location_id, report_no, audit_date, submitted_at, percentage, rating, failed_count,"
        " data, changed_at) VALUES (%s, %s, %s, %s, %s, 'AUD-000001', '2027-01-06', %s, 87.5,"
        " 'good', 1, '{}', %s)",
        (tenant_id, audit, new_id(), new_id(), new_id(), AT, AT),
    )
    return audit


def add_report(conn, tenant_id: str, audit: str, version: int = 1) -> None:
    conn.execute(
        "INSERT INTO reports.reports (tenant_id, id, audit_id, version, settings_version,"
        " storage_key, made_at) VALUES (%s, %s, %s, %s, 1, 'k', %s)",
        (tenant_id, new_id(), audit, version, AT),
    )


def fill_tenant(conn, tenant_id: str) -> str:
    audit = add_result(conn, tenant_id)
    add_report(conn, tenant_id, audit)
    conn.execute(
        "INSERT INTO reports.action_facts (tenant_id, action_id, number, status, location_id,"
        " data, changed_at) VALUES (%s, %s, 'ACT-000001', 'open', %s, '{}', %s)",
        (tenant_id, new_id(), new_id(), AT),
    )
    conn.execute(
        "INSERT INTO reports.settings (tenant_id, id, payload) VALUES (%s, %s, %s)",
        (tenant_id, new_id(), Jsonb({})),
    )
    conn.execute(
        "INSERT INTO reports.logos (tenant_id, id, storage_key, content_type, size_bytes)"
        " VALUES (%s, %s, 'logo', 'image/png', 100)",
        (tenant_id, new_id()),
    )
    conn.execute(
        "INSERT INTO reports.outbox (id, tenant_id, kind, data, created_at)"
        " VALUES (%s, %s, 'x', '{}', now())",
        (new_id(), tenant_id),
    )
    conn.execute(
        "INSERT INTO reports.inbox (tenant_id, event_id, kind, received_at)"
        " VALUES (%s, %s, 'x', now())",
        (tenant_id, new_id()),
    )
    return audit


def test_up_and_down(empty_db, make_alembic_config):
    cfg = make_alembic_config(empty_db.admin_url)
    command.upgrade(cfg, "head")
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")


def test_app_role_cannot_bypass_row_security(migrated_db):
    with migrated_db.admin() as conn:
        rows = conn.execute(
            "SELECT rolname, rolbypassrls, rolsuper, rolcanlogin FROM pg_roles"
            " WHERE rolname IN ('reports_app', 'reports_relay') ORDER BY rolname"
        ).fetchall()
    assert rows == [("reports_app", False, False, True), ("reports_relay", False, False, False)]


@pytest.mark.parametrize("table", TABLES)
def test_every_table_forces_row_security(migrated_db, table):
    with migrated_db.admin() as conn:
        row = conn.execute(
            "SELECT relrowsecurity, relforcerowsecurity FROM pg_class c"
            " JOIN pg_namespace n ON n.oid = c.relnamespace"
            " WHERE n.nspname = 'reports' AND c.relname = %s",
            (table,),
        ).fetchone()
    assert row == (True, True)


def test_cross_tenant_rows_are_invisible_and_unwritable(migrated_db):
    """AC-006-12: one tenant never sees or writes another tenant's rows, in every table."""
    a, b = new_id(), new_id()
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, a)
        audit = fill_tenant(conn, a)
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, b)
        for table in TABLES:
            count = conn.execute(
                sql.SQL("SELECT count(*) FROM reports.{}").format(sql.Identifier(table))
            ).fetchone()
            assert count == (0,), table
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            add_result(conn, a)
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, b)
        with pytest.raises(psycopg.errors.ForeignKeyViolation):
            # Another tenant's audit cannot carry a report: the key includes the tenant.
            add_report(conn, b, audit)
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, a)
        assert conn.execute("SELECT count(*) FROM reports.reports").fetchone() == (1,)


def test_without_a_tenant_nothing_is_visible(migrated_db):
    with migrated_db.app() as conn, conn.transaction():
        assert conn.execute("SELECT count(*) FROM reports.audit_results").fetchone() == (0,)


@pytest.mark.parametrize("table", KEPT)
def test_app_role_never_deletes(migrated_db, table):
    """Constitution Article 4: copies and reports are withdrawn, never deleted."""
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, new_id())
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute(sql.SQL("DELETE FROM reports.{}").format(sql.Identifier(table)))


def test_one_report_per_audit_version(migrated_db):
    tenant = new_id()
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, tenant)
        audit = add_result(conn, tenant)
        add_report(conn, tenant, audit)
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, tenant)
        with pytest.raises(psycopg.errors.UniqueViolation):
            add_report(conn, tenant, audit)


def test_one_settings_row_per_tenant_and_per_checklist(migrated_db):
    tenant, checklist = new_id(), new_id()
    insert = (
        "INSERT INTO reports.settings (tenant_id, id, checklist_id, payload)"
        " VALUES (%s, %s, %s, '{}')"
    )
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, tenant)
        conn.execute(insert, (tenant, new_id(), None))
        conn.execute(insert, (tenant, new_id(), checklist))
    for target in (None, checklist):
        with migrated_db.app() as conn, conn.transaction():
            as_tenant(conn, tenant)
            with pytest.raises(psycopg.errors.UniqueViolation):
                conn.execute(insert, (tenant, new_id(), target))


def test_withdrawn_follows_reopened_and_archived(migrated_db):
    tenant = new_id()
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, tenant)
        audit = add_result(conn, tenant)
    states = [(False, False, False), (True, False, True), (False, True, True), (True, True, True)]
    for reopened, archived, withdrawn in states:
        with migrated_db.app() as conn, conn.transaction():
            as_tenant(conn, tenant)
            conn.execute(
                "UPDATE reports.audit_results SET reopened = %s, archived = %s WHERE audit_id = %s",
                (reopened, archived, audit),
            )
            row = conn.execute(
                "SELECT withdrawn FROM reports.audit_results WHERE audit_id = %s", (audit,)
            ).fetchone()
        assert row == (withdrawn,)


@pytest.mark.parametrize(
    ("column", "value"),
    [
        ("percentage", 101),
        ("percentage", -1),
        ("failed_count", -1),
        ("report_no", " "),
        ("data", Jsonb([])),
    ],
)
def test_audit_result_checks(migrated_db, column, value):
    tenant = new_id()
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, tenant)
        audit = add_result(conn, tenant)
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, tenant)
        with pytest.raises(psycopg.errors.CheckViolation):
            conn.execute(
                sql.SQL("UPDATE reports.audit_results SET {} = %s WHERE audit_id = %s").format(
                    sql.Identifier(column)
                ),
                (value, audit),
            )
