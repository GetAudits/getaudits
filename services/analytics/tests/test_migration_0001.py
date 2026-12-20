"""Analytics schema (007 T7; plan A8, A9, A12, A19; AC-007-09; constitution 2, 4)."""

from datetime import UTC, datetime

import psycopg
import pytest
from alembic import command
from getaudits_shared.ids import new_id
from psycopg import sql

TABLES = [
    "audit_facts",
    "answer_facts",
    "action_facts",
    "dashboard_layouts",
    "settings",
    "approval_states",
    "outbox",
    "inbox",
]
# Only fact copies of audits may be removed (plan A8); everything else is updated, never deleted.
KEPT = ["action_facts", "dashboard_layouts", "settings", "approval_states"]
AT = datetime(2027, 1, 6, 12, 0, tzinfo=UTC)


def as_tenant(conn: psycopg.Connection, tenant_id: str) -> None:
    conn.execute(sql.SQL("SET LOCAL app.tenant_id = {}").format(sql.Literal(tenant_id)))


def add_audit(conn, tenant_id: str, status: str = "submitted") -> str:
    audit = new_id()
    conn.execute(
        "INSERT INTO analytics.audit_facts (tenant_id, audit_id, status, report_no, company_id,"
        " location_id, checklist_id, audit_date, time_zone, submitted_at, percentage,"
        " changed_at) VALUES (%s, %s, %s, 'AUD-000001', %s, %s, %s, '2027-01-06',"
        " 'Europe/London', %s, 87.5, %s)",
        (tenant_id, audit, status, new_id(), new_id(), new_id(), AT, AT),
    )
    return audit


def add_answer(conn, tenant_id: str, audit: str, question: str = "q1") -> None:
    conn.execute(
        "INSERT INTO analytics.answer_facts (tenant_id, audit_id, question_id, checklist_id,"
        " question_type) VALUES (%s, %s, %s, %s, 'yes_no')",
        (tenant_id, audit, question, new_id()),
    )


def fill_tenant(conn, tenant_id: str) -> str:
    audit = add_audit(conn, tenant_id)
    add_answer(conn, tenant_id, audit)
    conn.execute(
        "INSERT INTO analytics.action_facts (tenant_id, action_id, number, status, raised_at,"
        " changed_at) VALUES (%s, %s, 'ACT-000001', 'open', %s, %s)",
        (tenant_id, new_id(), AT, AT),
    )
    conn.execute(
        "INSERT INTO analytics.dashboard_layouts (tenant_id, user_id, visible)"
        " VALUES (%s, %s, ARRAY['start'])",
        (tenant_id, new_id()),
    )
    conn.execute("INSERT INTO analytics.settings (tenant_id) VALUES (%s)", (tenant_id,))
    conn.execute(
        "INSERT INTO analytics.outbox (id, tenant_id, kind, data, created_at)"
        " VALUES (%s, %s, 'x', '{}', now())",
        (new_id(), tenant_id),
    )
    conn.execute(
        "INSERT INTO analytics.inbox (tenant_id, event_id, kind, received_at)"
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
            " WHERE rolname IN ('analytics_app', 'analytics_relay') ORDER BY rolname"
        ).fetchall()
    assert rows == [
        ("analytics_app", False, False, True),
        ("analytics_relay", False, False, False),
    ]


@pytest.mark.parametrize("table", TABLES)
def test_every_table_forces_row_security(migrated_db, table):
    with migrated_db.admin() as conn:
        row = conn.execute(
            "SELECT relrowsecurity, relforcerowsecurity FROM pg_class c"
            " JOIN pg_namespace n ON n.oid = c.relnamespace"
            " WHERE n.nspname = 'analytics' AND c.relname = %s",
            (table,),
        ).fetchone()
    assert row == (True, True)


def test_ac_007_09_cross_tenant_rows_are_invisible_and_unwritable(migrated_db):
    """AC-007-09: one tenant never sees or writes another tenant's rows, in every table."""
    a, b = new_id(), new_id()
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, a)
        audit = fill_tenant(conn, a)
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, b)
        for table in TABLES:
            count = conn.execute(
                sql.SQL("SELECT count(*) FROM analytics.{}").format(sql.Identifier(table))
            ).fetchone()
            assert count == (0,), table
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            add_audit(conn, a)
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, b)
        with pytest.raises(psycopg.errors.ForeignKeyViolation):
            # Another tenant's audit cannot carry answers: the key includes the tenant.
            add_answer(conn, b, audit)
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, b)
        conn.execute("DELETE FROM analytics.audit_facts")
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, a)
        assert conn.execute("SELECT count(*) FROM analytics.audit_facts").fetchone() == (1,)


def test_without_a_tenant_nothing_is_visible(migrated_db):
    with migrated_db.app() as conn, conn.transaction():
        assert conn.execute("SELECT count(*) FROM analytics.audit_facts").fetchone() == (0,)


def test_removing_an_audit_removes_its_answers(migrated_db):
    """Plan A8: reopen and archive remove the audit's rows; answers go with it."""
    tenant = new_id()
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, tenant)
        audit = add_audit(conn, tenant)
        add_answer(conn, tenant, audit, "q1")
        add_answer(conn, tenant, audit, "q2")
        conn.execute("DELETE FROM analytics.audit_facts WHERE audit_id = %s", (audit,))
        assert conn.execute("SELECT count(*) FROM analytics.answer_facts").fetchone() == (0,)


@pytest.mark.parametrize("table", KEPT)
def test_app_role_never_deletes_kept_rows(migrated_db, table):
    """Constitution Article 4: action copies, layouts and settings are updated, never deleted."""
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, new_id())
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute(sql.SQL("DELETE FROM analytics.{}").format(sql.Identifier(table)))


@pytest.mark.parametrize(
    ("column", "value"),
    [
        ("percentage", 101),
        ("percentage", -1),
        ("failed_count", -1),
        ("status", "draft"),
        ("checklist_kind", "survey"),
    ],
)
def test_audit_fact_values_are_checked(migrated_db, column, value):
    tenant = new_id()
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, tenant)
        audit = add_audit(conn, tenant)
        with pytest.raises(psycopg.errors.CheckViolation):
            conn.execute(
                sql.SQL("UPDATE analytics.audit_facts SET {} = %s WHERE audit_id = %s").format(
                    sql.Identifier(column)
                ),
                (value, audit),
            )


def test_a_submitted_fact_needs_its_submitted_time(migrated_db):
    tenant = new_id()
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, tenant)
        audit = add_audit(conn, tenant, status="in_progress")
        conn.execute(
            "UPDATE analytics.audit_facts SET submitted_at = NULL WHERE audit_id = %s", (audit,)
        )
        with pytest.raises(psycopg.errors.CheckViolation):
            conn.execute(
                "UPDATE analytics.audit_facts SET status = 'submitted' WHERE audit_id = %s",
                (audit,),
            )
