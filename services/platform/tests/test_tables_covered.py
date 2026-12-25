"""Coverage guard for AC-001-07: every table in the platform schema has forced row-level
security, a tenant policy, and an entry in `test_rls_isolation.TABLE_CASES`."""

import importlib.util
from pathlib import Path

# Migration bookkeeping, and failed sign-ins by address, which happen before any tenant is known
# (its own tests are in test_sign_in_limits_026.py).
# Announcements are the same for every tenant (027).
NOT_TENANT_TABLES = {"alembic_version", "sign_in_failures", "announcements"}


def _table_cases() -> dict:
    path = Path(__file__).with_name("test_rls_isolation.py")
    spec = importlib.util.spec_from_file_location("rls_isolation_cases", path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.TABLE_CASES


def _platform_tables(db) -> dict[str, tuple[bool, bool, int]]:
    with db.admin() as conn:
        rows = conn.execute(
            "SELECT c.relname, c.relrowsecurity, c.relforcerowsecurity,"
            " (SELECT count(*) FROM pg_policy p WHERE p.polrelid = c.oid)"
            " FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace"
            " WHERE n.nspname = 'platform' AND c.relkind IN ('r', 'p')"
        ).fetchall()
    return {name: (rls, forced, policies) for name, rls, forced, policies in rows}


def test_every_platform_table_has_an_isolation_test(migrated_db):
    tables = set(_platform_tables(migrated_db)) - NOT_TENANT_TABLES
    covered = set(_table_cases())
    assert tables - covered == set(), "add these tables to TABLE_CASES in test_rls_isolation.py"
    assert covered - tables == set(), "TABLE_CASES names tables that do not exist"


def test_every_platform_table_has_forced_rls_and_a_policy(migrated_db):
    tables = _platform_tables(migrated_db)
    lacking = {
        name: (rls, forced, policies)
        for name, (rls, forced, policies) in tables.items()
        if name not in NOT_TENANT_TABLES and not (rls and forced and policies >= 1)
    }
    assert lacking == {}


def test_guard_notices_a_new_table_without_an_entry(migrated_db):
    """A table added by a migration and not listed in TABLE_CASES is reported."""
    with migrated_db.admin() as conn, conn.transaction():
        conn.execute("CREATE TABLE platform.unlisted_probe (id int)")
        names = {
            r[0]
            for r in conn.execute(
                "SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace"
                " WHERE n.nspname = 'platform' AND c.relkind = 'r'"
            ).fetchall()
        }
        conn.execute("DROP TABLE platform.unlisted_probe")
    missing = names - NOT_TENANT_TABLES - set(_table_cases())
    assert missing == {"unlisted_probe"}


def _tenant_fks() -> list[tuple[str, str, str]]:
    path = Path(__file__).with_name("test_tenant_foreign_keys.py")
    spec = importlib.util.spec_from_file_location("tenant_fk_cases", path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.TENANT_FKS


FK_SQL = (
    "SELECT c.conname, child.relname, parent.relname,"
    " ARRAY(SELECT a.attname::text FROM unnest(c.conkey) WITH ORDINALITY k(n, i)"
    "       JOIN pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = k.n ORDER BY k.i)"
    " FROM pg_constraint c"
    " JOIN pg_class child ON child.oid = c.conrelid"
    " JOIN pg_class parent ON parent.oid = c.confrelid"
    " JOIN pg_namespace n ON n.oid = child.relnamespace"
    " WHERE c.contype = 'f' AND n.nspname = 'platform'"
)


def _foreign_keys(conn) -> list[tuple[str, str, str, list[str]]]:
    return conn.execute(FK_SQL).fetchall()


def single_column_tenant_fks(fks) -> list[str]:
    """Foreign keys between tenant tables that do not carry tenant_id (tenants is the root)."""
    return [
        name
        for name, _child, parent, cols in fks
        if parent != "tenants" and (len(cols) < 2 or cols[0] != "tenant_id")
    ]


def test_foreign_keys_between_tenant_tables_carry_the_tenant(migrated_db):
    with migrated_db.admin() as conn:
        fks = _foreign_keys(conn)
    assert single_column_tenant_fks(fks) == []
    listed = {(child, cols[1], parent) for _n, child, parent, cols in fks if parent != "tenants"}
    assert listed == set(_tenant_fks()), "update TENANT_FKS in test_tenant_foreign_keys.py"


def test_guard_notices_a_single_column_tenant_fk(migrated_db):
    with migrated_db.admin() as conn, conn.transaction():
        conn.execute(
            "CREATE TABLE platform.fk_probe (tenant_id char(32),"
            " company_id char(32) REFERENCES platform.companies (id))"
        )
        found = single_column_tenant_fks(_foreign_keys(conn))
        conn.execute("DROP TABLE platform.fk_probe")
    assert found == ["fk_probe_company_id_fkey"]
