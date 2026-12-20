"""Actions schema (006 T5; plan A5, A7; AC-006-12; constitution 2, 4)."""

from datetime import UTC, datetime, timedelta

import psycopg
import pytest
from alembic import command
from getaudits_shared.ids import new_id
from psycopg import sql
from psycopg.types.json import Jsonb

TABLES = [
    "configurations",
    "configuration_versions",
    "assignee_rules",
    "counters",
    "actions",
    "action_assignees",
    "evidence",
    "extensions",
    "activity_log",
    "third_party_codes",
    "third_party_sessions",
    "audit_results",
    "outbox",
    "inbox",
    "saved_views",
    "idempotency_records",
]
# Business tables: nothing in them is ever deleted (constitution Article 4).
KEPT = TABLES[:12]
USER = "1" * 32
AT = datetime(2027, 1, 6, 12, 0, tzinfo=UTC)


def as_tenant(conn: psycopg.Connection, tenant_id: str) -> None:
    conn.execute(sql.SQL("SET LOCAL app.tenant_id = {}").format(sql.Literal(tenant_id)))


def add_configuration(conn, tenant_id: str, *, default: bool = False) -> str:
    configuration = new_id()
    conn.execute(
        "INSERT INTO actions.configurations (tenant_id, id, name, action_type, apply_mode,"
        " is_default, version, payload) VALUES (%s, %s, 'Corrective', 'Corrective',"
        " 'manual', %s, 1, %s)",
        (tenant_id, configuration, default, Jsonb({"priorities": []})),
    )
    conn.execute(
        "INSERT INTO actions.configuration_versions (tenant_id, configuration_id, version, name,"
        " payload) VALUES (%s, %s, 1, 'Corrective', %s)",
        (tenant_id, configuration, Jsonb({"priorities": []})),
    )
    return configuration


def add_action(conn, tenant_id: str, configuration: str, number: str = "") -> str:
    action = new_id()
    conn.execute(
        "INSERT INTO actions.actions (id, tenant_id, number, configuration_id,"
        " configuration_version, action_type, title, source, due_at, time_zone, company_id,"
        " company_name, location_id, location_name, raised_by, raised_by_name, raised_at)"
        " VALUES (%s, %s, %s, %s, 1, 'Corrective', 'Fix the door', 'ad_hoc', %s, 'UTC', %s,"
        " 'Company One', %s, 'Site One', %s, 'Ada', %s)",
        (
            action,
            tenant_id,
            number or f"ACT-{int(action[:6], 16) % 1_000_000:06d}",
            configuration,
            AT + timedelta(days=7),
            "c" * 32,
            "3" * 32,
            USER,
            AT,
        ),
    )
    return action


def add_children(conn, tenant_id: str, action: str) -> None:
    conn.execute(
        "INSERT INTO actions.action_assignees (id, tenant_id, action_id, user_id, name)"
        " VALUES (%s, %s, %s, %s, 'Ada')",
        (new_id(), tenant_id, action, USER),
    )
    conn.execute(
        "INSERT INTO actions.evidence (id, tenant_id, action_id, kind, note, added_by_name)"
        " VALUES (%s, %s, %s, 'note', 'Done', 'Ada')",
        (new_id(), tenant_id, action),
    )
    conn.execute(
        "INSERT INTO actions.extensions (id, tenant_id, action_id, requested_by_name,"
        " requested_due_at, reason) VALUES (%s, %s, %s, 'Ada', %s, 'Parts late')",
        (new_id(), tenant_id, action, AT + timedelta(days=14)),
    )


def fill_tenant(conn, tenant_id: str) -> str:
    configuration = add_configuration(conn, tenant_id)
    action = add_action(conn, tenant_id, configuration)
    add_children(conn, tenant_id, action)
    conn.execute(
        "INSERT INTO actions.assignee_rules (tenant_id, id, name, rule_type, assignees)"
        " VALUES (%s, %s, 'Site leads', 'location', %s)",
        (tenant_id, new_id(), Jsonb([{"userId": USER}])),
    )
    conn.execute("INSERT INTO actions.counters (tenant_id) VALUES (%s)", (tenant_id,))
    conn.execute(
        "INSERT INTO actions.activity_log (id, tenant_id, user_id, action, entity_type,"
        " entity_id) VALUES (%s, %s, %s, 'create', 'action', %s)",
        (new_id(), tenant_id, USER, action),
    )
    conn.execute(
        "INSERT INTO actions.third_party_codes (id, tenant_id, email, code_hash, expires_at)"
        " VALUES (%s, %s, 'sam@example.com', 'h', %s)",
        (new_id(), tenant_id, AT),
    )
    conn.execute(
        "INSERT INTO actions.third_party_sessions (id, tenant_id, email, token_hash, expires_at)"
        " VALUES (%s, %s, 'sam@example.com', %s, %s)",
        (new_id(), tenant_id, new_id(), AT),
    )
    conn.execute(
        "INSERT INTO actions.audit_results (tenant_id, audit_id, checklist_id, location_id,"
        " report_no, submitted_at, data) VALUES (%s, %s, %s, %s, 'AUD-000001', %s, '{}')",
        (tenant_id, new_id(), new_id(), "3" * 32, AT),
    )
    conn.execute(
        "INSERT INTO actions.outbox (id, tenant_id, kind, data, created_at)"
        " VALUES (%s, %s, 'x', '{}', now())",
        (new_id(), tenant_id),
    )
    conn.execute(
        "INSERT INTO actions.inbox (tenant_id, event_id, kind, received_at)"
        " VALUES (%s, %s, 'x', now())",
        (tenant_id, new_id()),
    )
    conn.execute(
        "INSERT INTO actions.saved_views (id, tenant_id, owner_id, list, name, query, shared)"
        " VALUES (%s, %s, %s, 'actions', 'Shared', '{}', true)",
        (new_id(), tenant_id, USER),
    )
    return action


def test_up_and_down(empty_db, make_alembic_config):
    cfg = make_alembic_config(empty_db.admin_url)
    command.upgrade(cfg, "head")
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")


def test_app_role_cannot_bypass_row_security(migrated_db):
    with migrated_db.admin() as conn:
        rows = conn.execute(
            "SELECT rolname, rolbypassrls, rolsuper, rolcanlogin FROM pg_roles"
            " WHERE rolname IN ('actions_app', 'actions_relay') ORDER BY rolname"
        ).fetchall()
    assert rows == [("actions_app", False, False, True), ("actions_relay", False, False, False)]


@pytest.mark.parametrize("table", TABLES)
def test_every_table_forces_row_security(migrated_db, table):
    with migrated_db.admin() as conn:
        row = conn.execute(
            "SELECT relrowsecurity, relforcerowsecurity FROM pg_class c"
            " JOIN pg_namespace n ON n.oid = c.relnamespace"
            " WHERE n.nspname = 'actions' AND c.relname = %s",
            (table,),
        ).fetchone()
    assert row == (True, True)


def test_cross_tenant_rows_are_invisible_and_unwritable(migrated_db):
    """AC-006-12: one tenant never sees or writes another tenant's rows, in every table."""
    a, b = new_id(), new_id()
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, a)
        action = fill_tenant(conn, a)
        configuration = conn.execute("SELECT id FROM actions.configurations").fetchone()[0]
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, b)
        for table in TABLES:
            count = conn.execute(
                sql.SQL("SELECT count(*) FROM actions.{}").format(sql.Identifier(table))
            ).fetchone()
            assert count == (0,), table
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            add_configuration(conn, a)
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, b)
        with pytest.raises(psycopg.errors.ForeignKeyViolation):
            # Another tenant's configuration cannot be used: the key includes the tenant.
            add_action(conn, b, configuration)
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, b)
        with pytest.raises(psycopg.errors.ForeignKeyViolation):
            add_children(conn, b, action)
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, a)
        assert conn.execute("SELECT count(*) FROM actions.actions").fetchone() == (1,)


def test_without_a_tenant_nothing_is_visible(migrated_db):
    with migrated_db.app() as conn, conn.transaction():
        assert conn.execute("SELECT count(*) FROM actions.actions").fetchone() == (0,)


@pytest.mark.parametrize("table", KEPT)
def test_app_role_never_deletes(migrated_db, table):
    """Constitution Article 4: actions are archived, never deleted."""
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, new_id())
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute(sql.SQL("DELETE FROM actions.{}").format(sql.Identifier(table)))


def test_action_numbers_are_unique_per_tenant(migrated_db):
    tenant = new_id()
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, tenant)
        configuration = add_configuration(conn, tenant)
        add_action(conn, tenant, configuration, "ACT-000001")
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, tenant)
        with pytest.raises(psycopg.errors.UniqueViolation):
            add_action(conn, tenant, configuration, "ACT-000001")


def test_one_active_default_configuration_per_tenant(migrated_db):
    """Plan A6: the default is created idempotently; the database refuses a second one."""
    tenant = new_id()
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, tenant)
        add_configuration(conn, tenant, default=True)
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, tenant)
        with pytest.raises(psycopg.errors.UniqueViolation):
            add_configuration(conn, tenant, default=True)


def test_one_pending_extension_per_action(migrated_db):
    tenant = new_id()
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, tenant)
        action = add_action(conn, tenant, add_configuration(conn, tenant))
        add_children(conn, tenant, action)
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, tenant)
        with pytest.raises(psycopg.errors.UniqueViolation):
            conn.execute(
                "INSERT INTO actions.extensions (id, tenant_id, action_id, requested_by_name,"
                " requested_due_at, reason) VALUES (%s, %s, %s, 'Ada', %s, 'Again')",
                (new_id(), tenant, action, AT),
            )


@pytest.mark.parametrize(
    ("column", "value"),
    [
        ("status", 6),
        ("number", "ACT-12"),
        ("source", "email"),
        ("title", " "),
        ("revision", -1),
        ("resolution", Jsonb([])),
        ("archive_reason", "x" * 501),
        ("closed_at", None),
    ],
)
def test_action_checks(migrated_db, column, value):
    tenant = new_id()
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, tenant)
        action = add_action(conn, tenant, add_configuration(conn, tenant))
        if column == "closed_at":
            # Plan A7: a closed action (status 5) must record when it closed.
            column, value = "status", 5
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, tenant)
        with pytest.raises(psycopg.errors.CheckViolation):
            conn.execute(
                sql.SQL("UPDATE actions.actions SET {} = %s WHERE id = %s").format(
                    sql.Identifier(column)
                ),
                (value, action),
            )


def test_an_assignee_is_a_person_or_an_email_not_both(migrated_db):
    tenant = new_id()
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, tenant)
        action = add_action(conn, tenant, add_configuration(conn, tenant))
    for user_id, email in ((None, None), (USER, "sam@example.com")):
        with migrated_db.app() as conn, conn.transaction():
            as_tenant(conn, tenant)
            with pytest.raises(psycopg.errors.CheckViolation):
                conn.execute(
                    "INSERT INTO actions.action_assignees (id, tenant_id, action_id, user_id,"
                    " email, name) VALUES (%s, %s, %s, %s, %s, 'Sam')",
                    (new_id(), tenant, action, user_id, email),
                )


@pytest.mark.parametrize(
    ("kind", "note", "storage_key"),
    [("note", None, None), ("photo", None, None), ("video", "x", "k")],
)
def test_evidence_checks(migrated_db, kind, note, storage_key):
    tenant = new_id()
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, tenant)
        action = add_action(conn, tenant, add_configuration(conn, tenant))
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, tenant)
        with pytest.raises(psycopg.errors.CheckViolation):
            conn.execute(
                "INSERT INTO actions.evidence (id, tenant_id, action_id, kind, note, storage_key,"
                " content_type, size, file_name, added_by_name)"
                " VALUES (%s, %s, %s, %s, %s, %s, 'image/jpeg', 10, 'a.jpg', 'Ada')",
                (new_id(), tenant, action, kind, note, storage_key),
            )
