"""Overdue sweeper tenant list (009 T3; plan A6): tenant ids only, through a narrow role."""

from datetime import timedelta

from getaudits_shared.ids import new_id
from psycopg.types.json import Jsonb

from .conftest import NOW

LEVELS = [
    {
        "approver_user_ids": ["e1" * 16],
        "approver_role_ids": [],
        "submitter_manager": False,
        "mode": "one",
        "due_hours": 2,
        "require_signature": False,
    }
]


def _approval(conn, tenant: str, due, notified=None, status="pending") -> None:
    workflow = new_id()
    conn.execute(
        "INSERT INTO workflows.workflows (tenant_id, id, name, kind, levels, created_by,"
        " created_by_name, created_at, updated_by, updated_by_name, updated_at)"
        " VALUES (%s, %s, 'W', 'audit', %s, %s, 'A', %s, %s, 'A', %s)",
        (tenant, workflow, Jsonb(LEVELS), "1" * 32, NOW, "1" * 32, NOW),
    )
    conn.execute(
        "INSERT INTO workflows.approvals (tenant_id, id, workflow_id, workflow_name, kind,"
        " record_id, reference, chain, status, level_started_at, level_due_at,"
        " notified_overdue_at, started_at, decided_at, updated_at)"
        " VALUES (%s, %s, %s, 'W', 'audit', %s, 'R-1', %s, %s, %s, %s, %s, %s, %s, %s)",
        (
            tenant,
            new_id(),
            workflow,
            new_id(),
            Jsonb(LEVELS),
            status,
            NOW,
            due,
            notified,
            NOW,
            None if status == "pending" else NOW,
            NOW,
        ),
    )


def test_only_tenants_with_an_unnoticed_overdue_level_are_listed(migrated_db):
    overdue, early, noticed, done = (new_id() for _ in range(4))
    past, future = NOW - timedelta(hours=1), NOW + timedelta(hours=1)
    with migrated_db.admin() as admin:
        _approval(admin, overdue, past)
        _approval(admin, early, future)
        _approval(admin, noticed, past, notified=past)
        _approval(admin, done, past, status="approved")
    with migrated_db.app() as conn:
        rows = conn.execute("SELECT workflows.tenants_with_overdue(%s)", (NOW,)).fetchall()
        listed = {r[0] for r in rows}
    assert overdue in listed
    assert not listed & {early, noticed, done}


def test_the_job_role_cannot_log_in_or_read_beyond_its_columns(migrated_db):
    with migrated_db.admin() as admin:
        role = admin.execute(
            "SELECT rolcanlogin, rolbypassrls FROM pg_roles WHERE rolname = 'workflows_job'"
        ).fetchone()
        assert role == (False, False)
        readable = admin.execute(
            "SELECT column_name FROM information_schema.column_privileges"
            " WHERE grantee = 'workflows_job' AND table_name = 'approvals'"
            " AND privilege_type = 'SELECT' ORDER BY column_name"
        ).fetchall()
    assert [r[0] for r in readable] == [
        "level_due_at",
        "notified_overdue_at",
        "status",
        "tenant_id",
    ]
