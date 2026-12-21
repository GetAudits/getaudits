"""Copilot schema (010 T1, T6, T7, T8, T12; AC-010-08; constitution 2, 4)."""

from datetime import UTC, date, datetime

import psycopg
import pytest
from alembic import command
from getaudits_shared.ids import new_id
from psycopg import sql

TABLES = [
    "ai_settings",
    "ai_usage",
    "ai_usage_minute",
    "activity_log",
    "conversions",
    "conversations",
    "messages",
    "outbox",
    "inbox",
    "insights",
    "insight_refreshes",
]
AT = datetime(2027, 1, 6, 12, 0, tzinfo=UTC)
MINUTE = datetime(2027, 1, 6, 12, 1, tzinfo=UTC)


def as_tenant(conn: psycopg.Connection, tenant_id: str) -> None:
    conn.execute(sql.SQL("SET LOCAL app.tenant_id = {}").format(sql.Literal(tenant_id)))


def add_rows(conn: psycopg.Connection, tenant_id: str) -> None:
    conn.execute(
        "INSERT INTO copilot.ai_settings (tenant_id, enabled, notice_version, accepted_by,"
        " accepted_at, updated_by, updated_at) VALUES (%s, true, '1', %s, %s, %s, %s)",
        (tenant_id, "1" * 32, AT, "1" * 32, AT),
    )
    conn.execute(
        "INSERT INTO copilot.ai_usage (tenant_id, month, input_tokens, output_tokens, requests)"
        " VALUES (%s, %s, 10, 5, 1)",
        (tenant_id, date(2027, 1, 1)),
    )
    conn.execute(
        "INSERT INTO copilot.ai_usage_minute (tenant_id, user_id, minute, count)"
        " VALUES (%s, %s, %s, 1)",
        (tenant_id, "1" * 32, MINUTE),
    )
    conn.execute(
        "INSERT INTO copilot.activity_log (id, tenant_id, action, entity_type, entity_id)"
        " VALUES (%s, %s, 'update', 'ai_setting', %s)",
        (new_id(), tenant_id, tenant_id),
    )
    conn.execute(
        "INSERT INTO copilot.conversions (id, tenant_id, user_id, files, created_at, expires_at)"
        " VALUES (%s, %s, %s, '[]', %s, %s + interval '24 hours')",
        (new_id(), tenant_id, "1" * 32, AT, AT),
    )
    conversation = new_id()
    conn.execute(
        "INSERT INTO copilot.conversations (id, tenant_id, user_id, title, created_at,"
        " updated_at) VALUES (%s, %s, %s, 'Lowest scores?', %s, %s)",
        (conversation, tenant_id, "1" * 32, AT, AT),
    )
    conn.execute(
        "INSERT INTO copilot.messages (id, tenant_id, conversation_id, role, text, created_at)"
        " VALUES (%s, %s, %s, 'user', 'Lowest scores?', %s)",
        (new_id(), tenant_id, conversation, AT),
    )
    conn.execute(
        "INSERT INTO copilot.inbox (tenant_id, event_id, kind, received_at)"
        " VALUES (%s, %s, 'x.y', now())",
        (tenant_id, new_id()),
    )
    conn.execute(
        "INSERT INTO copilot.insights (id, tenant_id, user_id, day, filter_hash, filters,"
        " observations, created_at) VALUES (%s, %s, %s, %s, %s, '{}', '[]', %s)",
        (new_id(), tenant_id, "1" * 32, AT.date(), "a" * 64, AT),
    )
    conn.execute(
        "INSERT INTO copilot.insight_refreshes (tenant_id, day, count) VALUES (%s, %s, 1)",
        (tenant_id, AT.date()),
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
            " WHERE rolname IN ('copilot_app', 'copilot_owner') ORDER BY rolname"
        ).fetchall()
    assert rows == [("copilot_app", False, False, True), ("copilot_owner", False, False, True)]


@pytest.mark.parametrize("table", TABLES)
def test_every_table_forces_row_security(migrated_db, table):
    with migrated_db.admin() as conn:
        row = conn.execute(
            "SELECT relrowsecurity, relforcerowsecurity FROM pg_class c"
            " JOIN pg_namespace n ON n.oid = c.relnamespace"
            " WHERE n.nspname = 'copilot' AND c.relname = %s",
            (table,),
        ).fetchone()
    assert row == (True, True)


def test_cross_tenant_rows_are_invisible_and_unwritable(migrated_db):
    """AC-010-08: one tenant never sees or writes another tenant's rows, in every table."""
    a, b = new_id(), new_id()
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, a)
        add_rows(conn, a)
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, b)
        for table in (
            "ai_settings",
            "ai_usage",
            "ai_usage_minute",
            "activity_log",
            "conversions",
            "conversations",
            "messages",
            "inbox",
            "insights",
            "insight_refreshes",
        ):
            count = conn.execute(
                sql.SQL("SELECT count(*) FROM copilot.{}").format(sql.Identifier(table))
            ).fetchone()
            assert count == (0,), table
        # The activity log row also fed the outbox (audit trail), visible only to tenant a.
        assert conn.execute("SELECT count(*) FROM copilot.outbox").fetchone() == (0,)
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, a)
        assert conn.execute(
            "SELECT count(*) FROM copilot.outbox WHERE kind = 'activity.recorded'"
        ).fetchone() == (1,)
    with (
        migrated_db.app() as conn,
        pytest.raises(psycopg.errors.InsufficientPrivilege),
        conn.transaction(),
    ):
        as_tenant(conn, b)
        add_rows(conn, a)


@pytest.mark.parametrize("table", ["ai_settings", "ai_usage", "activity_log", "conversions"])
def test_records_are_never_deleted(migrated_db, table):
    with (
        migrated_db.app() as conn,
        pytest.raises(psycopg.errors.InsufficientPrivilege),
        conn.transaction(),
    ):
        as_tenant(conn, new_id())
        conn.execute(sql.SQL("DELETE FROM copilot.{}").format(sql.Identifier(table)))


def test_activity_log_is_append_only(migrated_db):
    with (
        migrated_db.app() as conn,
        pytest.raises(psycopg.errors.InsufficientPrivilege),
        conn.transaction(),
    ):
        as_tenant(conn, new_id())
        conn.execute("UPDATE copilot.activity_log SET action = 'x'")


@pytest.mark.parametrize(
    ("query", "params"),
    [
        # AI cannot be on without an accepted notice (FR-010-01).
        (
            "INSERT INTO copilot.ai_settings (tenant_id, enabled, updated_at)"
            " VALUES (%(t)s, true, now())",
            {},
        ),
        # A usage month is the first of a month.
        (
            "INSERT INTO copilot.ai_usage (tenant_id, month) VALUES (%(t)s, '2027-01-02')",
            {},
        ),
        # Token counts never go negative.
        (
            "INSERT INTO copilot.ai_usage (tenant_id, month, input_tokens)"
            " VALUES (%(t)s, '2027-01-01', -1)",
            {},
        ),
        # A minute row is a whole minute.
        (
            "INSERT INTO copilot.ai_usage_minute (tenant_id, user_id, minute, count)"
            " VALUES (%(t)s, %(t)s, '2027-01-06 12:01:30+00', 1)",
            {},
        ),
        # A finished conversion has a finish time; a waiting one does not.
        (
            "INSERT INTO copilot.conversions (id, tenant_id, user_id, files, status, created_at,"
            " expires_at) VALUES (%(t)s, %(t)s, %(t)s, '[]', 'converted', now(),"
            " now() + interval '1 day')",
            {},
        ),
        # Files expire after the request.
        (
            "INSERT INTO copilot.conversions (id, tenant_id, user_id, files, created_at,"
            " expires_at) VALUES (%(t)s, %(t)s, %(t)s, '[]', now(), now())",
            {},
        ),
        # An answer's draft cards are a list (T8).
        (
            "WITH c AS (INSERT INTO copilot.conversations (id, tenant_id, user_id, title,"
            " created_at, updated_at) VALUES (%(t)s, %(t)s, %(t)s, 'q', now(), now()))"
            " INSERT INTO copilot.messages (id, tenant_id, conversation_id, role, text, drafts,"
            " created_at) VALUES (%(t)s, %(t)s, %(t)s, 'assistant', 'a', '{}', now())",
            {},
        ),
    ],
)
def test_constraints_hold(migrated_db, query, params):
    tenant = new_id()
    with (
        migrated_db.app() as conn,
        pytest.raises(psycopg.errors.CheckViolation),
        conn.transaction(),
    ):
        as_tenant(conn, tenant)
        conn.execute(query, {"t": tenant, **params})


def test_deleting_a_conversation_removes_its_messages(migrated_db):
    """FR-010-12: a person's delete removes the conversation at once (not a business record)."""
    tenant = new_id()
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, tenant)
        add_rows(conn, tenant)
        conn.execute("DELETE FROM copilot.conversations")
        assert conn.execute("SELECT count(*) FROM copilot.messages").fetchone() == (0,)


def test_t8_the_sweep_list_is_the_only_cross_tenant_read(migrated_db):
    """The sweeper's tenant list sees every tenant; the app role still sees only its own."""
    tenant = new_id()
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, tenant)
        conn.execute(
            "INSERT INTO copilot.conversations (id, tenant_id, user_id, title, created_at,"
            " updated_at) VALUES (%s, %s, %s, 'q', %s, %s)",
            (new_id(), tenant, "1" * 32, datetime(2020, 1, 1, tzinfo=UTC), AT),
        )
        conn.execute(
            "UPDATE copilot.conversations SET updated_at = %s WHERE tenant_id = %s",
            (datetime(2020, 1, 1, tzinfo=UTC), tenant),
        )
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, new_id())
        assert conn.execute("SELECT count(*) FROM copilot.conversations").fetchone()[0] == 0
        tenants = [r[0] for r in conn.execute("SELECT copilot.tenants_with_sweep_work(%s)", (AT,))]
        assert tenant in tenants


def test_t12_old_insights_put_a_tenant_on_the_sweep_list(migrated_db):
    tenant = new_id()
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, tenant)
        conn.execute(
            "INSERT INTO copilot.insights (id, tenant_id, user_id, day, filter_hash, filters,"
            " observations, created_at) VALUES (%s, %s, %s, %s, %s, '{}', '[]', %s)",
            (new_id(), tenant, "1" * 32, date(2027, 1, 5), "b" * 64, AT),
        )
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, new_id())
        tenants = [r[0] for r in conn.execute("SELECT copilot.tenants_with_sweep_work(%s)", (AT,))]
        assert tenant in tenants
        # Today's insights alone are not work.
        same_day = datetime(2027, 1, 5, 23, 0, tzinfo=UTC)
        tenants = [
            r[0] for r in conn.execute("SELECT copilot.tenants_with_sweep_work(%s)", (same_day,))
        ]
        assert tenant not in tenants
