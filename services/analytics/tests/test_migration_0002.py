"""Custom field answers of submitted audits (007 T9; FR-007-01; AC-007-09; constitution 2)."""

from datetime import UTC, datetime

import psycopg
import pytest
from getaudits_shared.ids import new_id
from psycopg import sql

AT = datetime(2027, 1, 6, 12, 0, tzinfo=UTC)


def as_tenant(conn: psycopg.Connection, tenant_id: str) -> None:
    conn.execute(sql.SQL("SET LOCAL app.tenant_id = {}").format(sql.Literal(tenant_id)))


def add_audit(conn, tenant_id: str) -> str:
    audit = new_id()
    conn.execute(
        "INSERT INTO analytics.audit_facts (tenant_id, audit_id, status, report_no, company_id,"
        " location_id, checklist_id, audit_date, time_zone, submitted_at, changed_at)"
        " VALUES (%s, %s, 'submitted', 'AUD-000001', %s, %s, %s, '2027-01-06',"
        " 'Europe/London', %s, %s)",
        (tenant_id, audit, new_id(), new_id(), new_id(), AT, AT),
    )
    return audit


def add_field(conn, tenant_id: str, audit: str, value: str = "5 stars") -> None:
    conn.execute(
        "INSERT INTO analytics.audit_fields (tenant_id, audit_id, field_id, field_name,"
        " value_text) VALUES (%s, %s, %s, 'Hygiene rating', %s)",
        (tenant_id, audit, "f" * 32, value),
    )


def test_audit_fields_force_row_security(migrated_db):
    with migrated_db.admin() as conn:
        row = conn.execute(
            "SELECT relrowsecurity, relforcerowsecurity FROM pg_class c"
            " JOIN pg_namespace n ON n.oid = c.relnamespace"
            " WHERE n.nspname = 'analytics' AND c.relname = 'audit_fields'"
        ).fetchone()
    assert row == (True, True)


def test_ac_007_09_another_tenants_field_rows_are_invisible(migrated_db):
    a, b = new_id(), new_id()
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, a)
        audit = add_audit(conn, a)
        add_field(conn, a, audit)
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, b)
        assert conn.execute("SELECT count(*) FROM analytics.audit_fields").fetchone() == (0,)
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            add_field(conn, a, audit, "other")


def test_field_rows_go_with_their_audit(migrated_db):
    tenant = new_id()
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, tenant)
        audit = add_audit(conn, tenant)
        add_field(conn, tenant, audit)
        add_field(conn, tenant, audit, "4 stars")
        conn.execute("DELETE FROM analytics.audit_facts WHERE audit_id = %s", (audit,))
        assert conn.execute("SELECT count(*) FROM analytics.audit_fields").fetchone() == (0,)


def test_an_empty_value_is_refused(migrated_db):
    tenant = new_id()
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, tenant)
        audit = add_audit(conn, tenant)
        with pytest.raises(psycopg.errors.CheckViolation):
            add_field(conn, tenant, audit, "  ")
