import psycopg
import pytest
from alembic import command

TABLES = {
    "tenants",
    "hierarchy_types",
    "hierarchy_nodes",
    "companies",
    "locations",
    "users",
    "roles",
    "policies",
    "user_roles",
    "role_policies",
    "code_counters",
    "activity_log",
    "licence_seats",
    "tag_categories",
    "tags",
    "departments",
    "custom_fields",
    "associations",
    "api_keys",
    "governance_settings",
    "idempotency_records",
    "audit_trail",
    "inbox",
    "tenant_plans",
    "subscriptions",
    "payment_events",
    "billing_profiles",
    "mobile_codes",
    "ai_switch",
    "sign_up_attempts",
    "trial_reminders",
    "help_requests",
    "help_messages",
    "staff_notes",
    "user_sessions",
    "password_resets",
    "bulk_changes",
    "bulk_change_items",
    "staff_log",
    "staff_members",
}
# Belong to no tenant. Only a function reaches the first (0022, test_sign_in_limits_026.py);
# everyone reads the second, and only the tenant with staff writes it (0023, test_help_027.py).
NOT_TENANT = {"sign_in_failures", "announcements"}


def tables(conn) -> set[str]:
    rows = conn.execute("SELECT tablename FROM pg_tables WHERE schemaname = 'platform'").fetchall()
    return {r[0] for r in rows}


def test_upgrade_creates_every_table_and_downgrade_removes_them(empty_db, make_alembic_config):
    cfg = make_alembic_config(empty_db.admin_url)
    command.upgrade(cfg, "head")
    with empty_db.admin() as conn:
        assert tables(conn) == TABLES | NOT_TENANT | {"alembic_version"}
        owners = {
            r[0]
            for r in conn.execute(
                "SELECT tableowner FROM pg_tables WHERE schemaname='platform'"
                " AND tablename <> 'alembic_version'"
            )
        }
        assert owners == {"platform_owner"}
    command.downgrade(cfg, "base")
    with empty_db.admin() as conn:
        assert tables(conn) == {"alembic_version"}
        funcs = conn.execute(
            "SELECT count(*) FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace"
            " WHERE n.nspname='platform'"
        ).fetchone()[0]
        assert funcs == 0
    command.upgrade(cfg, "head")  # and it applies again
    with empty_db.admin() as conn:
        assert tables(conn) == TABLES | NOT_TENANT | {"alembic_version"}


def test_every_table_has_forced_rls_and_the_isolation_policy(migrated_db):
    with migrated_db.admin() as conn:
        rows = conn.execute(
            "SELECT c.relname, c.relrowsecurity, c.relforcerowsecurity,"
            " (SELECT count(*) FROM pg_policies p WHERE p.schemaname='platform'"
            "   AND p.tablename=c.relname AND p.policyname='tenant_isolation')"
            " FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace"
            " WHERE n.nspname='platform' AND c.relkind='r' AND c.relname <> 'alembic_version'"
        ).fetchall()
    assert {r[0] for r in rows} == TABLES | NOT_TENANT
    assert all(r[1] and r[2] for r in rows), rows
    assert {r[0] for r in rows if r[3] != 1} == NOT_TENANT


def test_no_tenant_setting_means_no_rows(migrated_db, tenants):
    with migrated_db.app() as conn:
        assert conn.execute("SELECT count(*) FROM platform.companies").fetchone()[0] == 0
        assert conn.execute("SELECT count(*) FROM platform.roles").fetchone()[0] == 0
        assert conn.execute("SELECT count(*) FROM platform.tenants").fetchone()[0] == 0


def test_activity_log_is_append_only_for_the_app_role(migrated_db, tenants):
    tenant = tenants[0]
    with migrated_db.app() as conn:
        conn.execute(f"SET LOCAL app.tenant_id = '{tenant}'")
        conn.execute(
            "INSERT INTO platform.activity_log (id, tenant_id, action, entity_type, entity_id)"
            " VALUES (%s, %s, 'create', 'company', %s)",
            ("a" * 32, tenant, "b" * 32),
        )
        conn.commit()
    for statement in (
        "UPDATE platform.activity_log SET action='x'",
        "DELETE FROM platform.activity_log",
    ):
        with migrated_db.app() as conn:
            conn.execute(f"SET LOCAL app.tenant_id = '{tenant}'")
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                conn.execute(statement)


def test_activity_log_trigger_blocks_even_the_owner(migrated_db, tenants):
    tenant = tenants[0]
    with migrated_db.admin() as conn:
        conn.execute(f"SET app.tenant_id = '{tenant}'")
        with pytest.raises(psycopg.errors.IntegrityConstraintViolation, match="append-only"):
            conn.execute("UPDATE platform.activity_log SET action='x'")
        with pytest.raises(psycopg.errors.IntegrityConstraintViolation, match="append-only"):
            conn.execute("DELETE FROM platform.activity_log")
        with pytest.raises(psycopg.errors.IntegrityConstraintViolation, match="append-only"):
            conn.execute("TRUNCATE platform.activity_log")


def test_second_upgrade_is_a_no_op(migrated_db, pg_url, make_alembic_config, reset_app_password):
    command.upgrade(make_alembic_config(migrated_db.admin_url), "head")
    reset_app_password(pg_url)
