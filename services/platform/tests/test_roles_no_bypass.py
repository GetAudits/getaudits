import psycopg
import pytest

ROLES = ("platform_app", "platform_owner")


@pytest.mark.parametrize("role", ROLES)
def test_role_cannot_bypass_rls_or_be_superuser(migrated_db, role):
    with migrated_db.admin() as conn:
        row = conn.execute(
            "SELECT rolbypassrls, rolsuper, rolcreaterole, rolcreatedb FROM pg_roles"
            " WHERE rolname = %s",
            (role,),
        ).fetchone()
    assert row == (False, False, False, False)


def test_app_role_owns_nothing_and_cannot_create(migrated_db):
    with migrated_db.admin() as conn:
        owned = conn.execute(
            "SELECT count(*) FROM pg_class c JOIN pg_roles r ON r.oid = c.relowner"
            " WHERE r.rolname = 'platform_app'"
        ).fetchone()[0]
        can_create = conn.execute(
            "SELECT has_schema_privilege('platform_app', 'platform', 'CREATE')"
        ).fetchone()[0]
    assert owned == 0
    assert can_create is False


def test_app_role_cannot_create_or_alter_tables(migrated_db):
    with migrated_db.app() as conn, pytest.raises(psycopg.errors.InsufficientPrivilege):
        conn.execute("CREATE TABLE platform.sneaky (id int)")
    with migrated_db.app() as conn, pytest.raises(psycopg.errors.InsufficientPrivilege):
        conn.execute("ALTER TABLE platform.companies DISABLE ROW LEVEL SECURITY")


def test_app_role_cannot_run_the_seed_function(migrated_db, tenants):
    with migrated_db.app() as conn, pytest.raises(psycopg.errors.InsufficientPrivilege):
        conn.execute("SELECT platform.seed_tenant_defaults(%s)", (tenants[0],))
