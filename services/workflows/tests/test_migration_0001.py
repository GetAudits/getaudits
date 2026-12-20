"""Workflows schema (009 T2; AC-009-10; constitution 2, 4)."""

from datetime import UTC, datetime, timedelta

import psycopg
import pytest
from alembic import command
from getaudits_shared.ids import new_id
from psycopg import sql
from psycopg.types.json import Jsonb

TABLES = ["workflows", "approvals", "approval_steps", "activity_log", "outbox", "inbox"]
# Business tables: nothing in them is ever deleted (constitution Article 4).
KEPT = TABLES[:4]
AT = datetime(2027, 1, 6, 12, 0, tzinfo=UTC)
LEVEL = {
    "approver_user_ids": ["1" * 32],
    "approver_role_ids": [],
    "submitter_manager": False,
    "mode": "one",
    "due_hours": 24,
    "require_signature": False,
}


def as_tenant(conn: psycopg.Connection, tenant_id: str) -> None:
    conn.execute(sql.SQL("SET LOCAL app.tenant_id = {}").format(sql.Literal(tenant_id)))


def add_workflow(conn, tenant_id: str, name: str = "Low scores", **over) -> str:
    row = {
        "kind": "audit",
        "score_below": 80,
        "priorities": [],
        "levels": [LEVEL],
        "company_ids": [],
        **over,
    }
    workflow = new_id()
    conn.execute(
        "INSERT INTO workflows.workflows (tenant_id, id, kind, name, score_below, priorities,"
        " levels, company_ids, created_at, updated_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s,"
        " %s, %s)",
        (
            tenant_id,
            workflow,
            row["kind"],
            name,
            row["score_below"],
            row["priorities"],
            Jsonb(row["levels"]),
            row["company_ids"],
            AT,
            AT,
        ),
    )
    return workflow


def add_approval(conn, tenant_id: str, workflow: str, record: str | None = None) -> str:
    approval = new_id()
    conn.execute(
        "INSERT INTO workflows.approvals (tenant_id, id, workflow_id, workflow_name, kind,"
        " record_id, reference, chain, level_started_at, level_due_at, started_at, updated_at)"
        " VALUES (%s, %s, %s, 'Low scores', 'audit', %s, 'AUD-000001', %s, %s, %s, %s, %s)",
        (
            tenant_id,
            approval,
            workflow,
            record or new_id(),
            Jsonb([LEVEL]),
            AT,
            AT + timedelta(hours=24),
            AT,
            AT,
        ),
    )
    return approval


def fill_tenant(conn, tenant_id: str) -> None:
    workflow = add_workflow(conn, tenant_id)
    approval = add_approval(conn, tenant_id, workflow)
    conn.execute(
        "INSERT INTO workflows.approval_steps (tenant_id, id, approval_id, level, approver_id,"
        " decision, decided_at) VALUES (%s, %s, %s, 1, %s, 'approved', %s)",
        (tenant_id, new_id(), approval, "1" * 32, AT),
    )
    conn.execute(
        "INSERT INTO workflows.activity_log (id, tenant_id, action, entity_type, entity_id)"
        " VALUES (%s, %s, 'create', 'workflow', %s)",
        (new_id(), tenant_id, workflow),
    )
    conn.execute(
        "INSERT INTO workflows.outbox (id, tenant_id, kind, data, created_at)"
        " VALUES (%s, %s, 'x', '{}', now())",
        (new_id(), tenant_id),
    )
    conn.execute(
        "INSERT INTO workflows.inbox (tenant_id, event_id, kind, received_at)"
        " VALUES (%s, %s, 'x', now())",
        (tenant_id, new_id()),
    )


def test_up_and_down(empty_db, make_alembic_config):
    cfg = make_alembic_config(empty_db.admin_url)
    command.upgrade(cfg, "head")
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")


def test_app_role_cannot_bypass_row_security(migrated_db):
    with migrated_db.admin() as conn:
        rows = conn.execute(
            "SELECT rolname, rolbypassrls, rolsuper, rolcanlogin FROM pg_roles"
            " WHERE rolname IN ('workflows_app', 'workflows_relay') ORDER BY rolname"
        ).fetchall()
    assert rows == [
        ("workflows_app", False, False, True),
        ("workflows_relay", False, False, False),
    ]


@pytest.mark.parametrize("table", TABLES)
def test_every_table_forces_row_security(migrated_db, table):
    with migrated_db.admin() as conn:
        row = conn.execute(
            "SELECT relrowsecurity, relforcerowsecurity FROM pg_class c"
            " JOIN pg_namespace n ON n.oid = c.relnamespace"
            " WHERE n.nspname = 'workflows' AND c.relname = %s",
            (table,),
        ).fetchone()
    assert row == (True, True)


def test_cross_tenant_rows_are_invisible_and_unwritable(migrated_db):
    """AC-009-10: one tenant never sees or writes another tenant's rows, in every table."""
    a, b = new_id(), new_id()
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, a)
        fill_tenant(conn, a)
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, b)
        for table in TABLES:
            count = conn.execute(
                sql.SQL("SELECT count(*) FROM workflows.{}").format(sql.Identifier(table))
            ).fetchone()
            assert count == (0,), table
    with (
        migrated_db.app() as conn,
        pytest.raises(psycopg.errors.InsufficientPrivilege),
        conn.transaction(),
    ):
        as_tenant(conn, b)
        add_workflow(conn, a)


@pytest.mark.parametrize("table", KEPT)
def test_nothing_is_deleted(migrated_db, table):
    with (
        migrated_db.app() as conn,
        pytest.raises(psycopg.errors.InsufficientPrivilege),
        conn.transaction(),
    ):
        as_tenant(conn, new_id())
        conn.execute(sql.SQL("DELETE FROM workflows.{}").format(sql.Identifier(table)))


def test_activity_log_is_append_only(migrated_db):
    with (
        migrated_db.app() as conn,
        pytest.raises(psycopg.errors.InsufficientPrivilege),
        conn.transaction(),
    ):
        as_tenant(conn, new_id())
        conn.execute("UPDATE workflows.activity_log SET action = 'x'")


def test_constraints_hold(migrated_db):
    tenant = new_id()

    def refused(fn) -> None:
        with (
            migrated_db.app() as conn,
            pytest.raises(psycopg.errors.IntegrityError),
            conn.transaction(),
        ):
            as_tenant(conn, tenant)
            fn(conn)

    # Action conditions on an audit workflow; no levels; six levels; a bad id in a scope.
    refused(lambda c: add_workflow(c, tenant, "a", priorities=["High"]))
    refused(lambda c: add_workflow(c, tenant, "b", levels=[]))
    refused(lambda c: add_workflow(c, tenant, "c", levels=[LEVEL] * 6))
    refused(lambda c: add_workflow(c, tenant, "d", company_ids=["not-an-id"]))
    # Two active workflows of one kind with the same name, whatever the case and spaces.
    refused(lambda c: (add_workflow(c, tenant, "Same"), add_workflow(c, tenant, " same ")))

    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, tenant)
        workflow = add_workflow(conn, tenant, "Kept")
        record = new_id()
        approval = add_approval(conn, tenant, workflow, record)
    # One pending approval per record; a rejection needs a comment.
    refused(lambda c: add_approval(c, tenant, workflow, record))
    refused(
        lambda c: c.execute(
            "INSERT INTO workflows.approval_steps (tenant_id, id, approval_id, level, decision,"
            " decided_at) VALUES (%s, %s, %s, 1, 'rejected', %s)",
            (tenant, new_id(), approval, AT),
        )
    )
