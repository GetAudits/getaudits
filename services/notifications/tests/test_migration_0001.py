"""Notifications schema (006 T23; plan A18; constitution 2, 4)."""

from datetime import UTC, datetime, timedelta

import psycopg
import pytest
from alembic import command
from getaudits_shared.ids import new_id
from psycopg import sql

TABLES = [
    "templates",
    "distribution_rules",
    "system_settings",
    "custom_notifications",
    "preferences",
    "items",
    "deliveries",
    "broadcasts",
    "broadcast_acks",
    "suppressions",
    "activity_log",
    "outbox",
    "inbox",
]
# Business tables: nothing in them is ever deleted (constitution Article 4); in-app items expire.
KEPT = [t for t in TABLES[:11] if t != "items"]
AT = datetime(2027, 1, 6, 12, 0, tzinfo=UTC)


def as_tenant(conn: psycopg.Connection, tenant_id: str) -> None:
    conn.execute(sql.SQL("SET LOCAL app.tenant_id = {}").format(sql.Literal(tenant_id)))


def add_template(conn, tenant_id: str, name: str = "Notice") -> str:
    template = new_id()
    conn.execute(
        "INSERT INTO notifications.templates (tenant_id, id, name, subject, body)"
        " VALUES (%s, %s, %s, 'S', 'B')",
        (tenant_id, template, name),
    )
    return template


def fill_tenant(conn, tenant_id: str) -> str:
    template = add_template(conn, tenant_id)
    user = new_id()
    conn.execute(
        "INSERT INTO notifications.distribution_rules (tenant_id, id, name, template_id)"
        " VALUES (%s, %s, 'Rule', %s)",
        (tenant_id, new_id(), template),
    )
    conn.execute(
        "INSERT INTO notifications.system_settings (tenant_id, key, channels)"
        " VALUES (%s, 'action_assigned', ARRAY['email'])",
        (tenant_id,),
    )
    conn.execute(
        "INSERT INTO notifications.custom_notifications (tenant_id, id, name, feature)"
        " VALUES (%s, %s, 'Low score', 'audits')",
        (tenant_id, new_id()),
    )
    conn.execute(
        "INSERT INTO notifications.preferences (tenant_id, user_id, key)"
        " VALUES (%s, %s, 'action_assigned')",
        (tenant_id, user),
    )
    conn.execute(
        "INSERT INTO notifications.items (tenant_id, id, user_id, key, title, link)"
        " VALUES (%s, %s, %s, 'action_assigned', 'Assigned', '/actions/x')",
        (tenant_id, new_id(), user),
    )
    conn.execute(
        "INSERT INTO notifications.deliveries (tenant_id, id, key, feature, name, recipient,"
        " channel, status) VALUES (%s, %s, 'rule', 'reports', 'Rule', 'a@example.com',"
        " 'email', 'sent')",
        (tenant_id, new_id()),
    )
    broadcast = new_id()
    conn.execute(
        "INSERT INTO notifications.broadcasts (tenant_id, id, message, starts_at, ends_at,"
        " frequency) VALUES (%s, %s, 'Hello', %s, %s, 'once')",
        (tenant_id, broadcast, AT, AT + timedelta(days=1)),
    )
    conn.execute(
        "INSERT INTO notifications.broadcast_acks (tenant_id, broadcast_id, user_id)"
        " VALUES (%s, %s, %s)",
        (tenant_id, broadcast, user),
    )
    conn.execute(
        "INSERT INTO notifications.suppressions (tenant_id, address, reason, until)"
        " VALUES (%s, 'a@example.com', 'bounce', %s)",
        (tenant_id, AT),
    )
    conn.execute(
        "INSERT INTO notifications.activity_log (id, tenant_id, action, entity_type, entity_id)"
        " VALUES (%s, %s, 'create', 'email_template', %s)",
        (new_id(), tenant_id, template),
    )
    conn.execute(
        "INSERT INTO notifications.outbox (id, tenant_id, kind, data, created_at)"
        " VALUES (%s, %s, 'x', '{}', now())",
        (new_id(), tenant_id),
    )
    conn.execute(
        "INSERT INTO notifications.inbox (tenant_id, event_id, kind, received_at)"
        " VALUES (%s, %s, 'x', now())",
        (tenant_id, new_id()),
    )
    return template


def test_up_and_down(empty_db, make_alembic_config):
    cfg = make_alembic_config(empty_db.admin_url)
    command.upgrade(cfg, "head")
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")


def test_app_role_cannot_bypass_row_security(migrated_db):
    with migrated_db.admin() as conn:
        rows = conn.execute(
            "SELECT rolname, rolbypassrls, rolsuper, rolcanlogin FROM pg_roles"
            " WHERE rolname IN ('notifications_app', 'notifications_relay') ORDER BY rolname"
        ).fetchall()
    assert rows == [
        ("notifications_app", False, False, True),
        ("notifications_relay", False, False, False),
    ]


@pytest.mark.parametrize("table", TABLES)
def test_every_table_forces_row_security(migrated_db, table):
    with migrated_db.admin() as conn:
        row = conn.execute(
            "SELECT relrowsecurity, relforcerowsecurity FROM pg_class c"
            " JOIN pg_namespace n ON n.oid = c.relnamespace"
            " WHERE n.nspname = 'notifications' AND c.relname = %s",
            (table,),
        ).fetchone()
    assert row == (True, True)


def test_cross_tenant_rows_are_invisible_and_unwritable(migrated_db):
    """AC-006-12: one tenant never sees or writes another tenant's rows, in every table."""
    a, b = new_id(), new_id()
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, a)
        template = fill_tenant(conn, a)
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, b)
        for table in TABLES:
            count = conn.execute(
                sql.SQL("SELECT count(*) FROM notifications.{}").format(sql.Identifier(table))
            ).fetchone()
            assert count == (0,), table
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            add_template(conn, a)
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, b)
        with pytest.raises(psycopg.errors.ForeignKeyViolation):
            # Another tenant's template cannot carry a rule: the key includes the tenant.
            conn.execute(
                "INSERT INTO notifications.distribution_rules (tenant_id, id, name, template_id)"
                " VALUES (%s, %s, 'Rule', %s)",
                (b, new_id(), template),
            )


def test_without_a_tenant_nothing_is_visible(migrated_db):
    with migrated_db.app() as conn, conn.transaction():
        assert conn.execute("SELECT count(*) FROM notifications.templates").fetchone() == (0,)


@pytest.mark.parametrize("table", KEPT)
def test_app_role_never_deletes(migrated_db, table):
    """Constitution Article 4: templates, rules, deliveries and broadcasts are never deleted."""
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, new_id())
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute(sql.SQL("DELETE FROM notifications.{}").format(sql.Identifier(table)))


def test_in_app_items_may_expire(migrated_db):
    """FR-006-36: items older than 90 days are removed, so the app role may delete them."""
    tenant = new_id()
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, tenant)
        fill_tenant(conn, tenant)
        conn.execute("DELETE FROM notifications.items")
        assert conn.execute("SELECT count(*) FROM notifications.items").fetchone() == (0,)


def test_active_template_names_are_unique_and_defaults_made_once(migrated_db):
    tenant = new_id()
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, tenant)
        add_template(conn, tenant, "Notice")
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, tenant)
        with pytest.raises(psycopg.errors.UniqueViolation):
            add_template(conn, tenant, "notice")
    insert = (
        "INSERT INTO notifications.templates (tenant_id, id, name, subject, body, default_key)"
        " VALUES (%s, %s, %s, 'S', 'B', 'completion')"
    )
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, tenant)
        conn.execute(insert, (tenant, new_id(), "One"))
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, tenant)
        with pytest.raises(psycopg.errors.UniqueViolation):
            conn.execute(insert, (tenant, new_id(), "Two"))


@pytest.mark.parametrize(
    ("table", "column", "value"),
    [
        ("system_settings", "key", "not_a_key"),
        ("system_settings", "channels", ["sms"]),
        ("items", "link", "https://elsewhere.example"),
        ("suppressions", "address", "Upper@Example.com"),
    ],
)
def test_checks(migrated_db, table, column, value):
    tenant = new_id()
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, tenant)
        fill_tenant(conn, tenant)
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, tenant)
        with pytest.raises(psycopg.errors.CheckViolation):
            conn.execute(
                sql.SQL("UPDATE notifications.{} SET {} = %s").format(
                    sql.Identifier(table), sql.Identifier(column)
                ),
                (value,),
            )


def test_one_delivery_per_address_and_event(migrated_db):
    """BR-006-07: each distinct address once per event, whatever its case."""
    tenant, event = new_id(), new_id()
    insert = (
        "INSERT INTO notifications.deliveries (tenant_id, id, key, feature, name, recipient,"
        " channel, status, event_id) VALUES (%s, %s, 'rule:1', 'reports', 'Rule', %s, 'email',"
        " 'sent', %s)"
    )
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, tenant)
        conn.execute(insert, (tenant, new_id(), "a@example.com", event))
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, tenant)
        with pytest.raises(psycopg.errors.UniqueViolation):
            conn.execute(insert, (tenant, new_id(), "A@Example.com", event))
