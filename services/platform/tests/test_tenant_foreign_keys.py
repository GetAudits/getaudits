"""Composite tenant foreign keys (T11b, plan A22): the database itself rejects a row of tenant A
that points at a row of tenant B. Runs as the superuser, so row-level security plays no part.

`TENANT_FKS` is also read by `test_tables_covered.py`: a new foreign key needs an entry here.
"""

import importlib.util
from pathlib import Path

import psycopg
import pytest
from psycopg import sql

# (child table, column, parent table)
TENANT_FKS: list[tuple[str, str, str]] = [
    ("hierarchy_nodes", "hierarchy_type_id", "hierarchy_types"),
    ("hierarchy_nodes", "parent_id", "hierarchy_nodes"),
    ("locations", "company_id", "companies"),
    ("locations", "hierarchy_node_id", "hierarchy_nodes"),
    ("users", "hierarchy_node_id", "hierarchy_nodes"),
    ("users", "reports_to_user_id", "users"),
    ("roles", "hierarchy_node_id", "hierarchy_nodes"),
    ("user_roles", "user_id", "users"),
    ("user_roles", "role_id", "roles"),
    ("role_policies", "role_id", "roles"),
    ("role_policies", "policy_id", "policies"),
    ("tags", "category_id", "tag_categories"),
    ("associations", "company_id", "companies"),
    ("api_keys", "created_by", "users"),
    ("governance_settings", "updated_by", "users"),
    ("subscriptions", "requested_by", "users"),
    ("tenant_plans", "subscription_id", "subscriptions"),
    ("tenant_plans", "updated_by", "users"),
    ("billing_profiles", "updated_by", "users"),
    ("mobile_codes", "user_id", "users"),
    ("help_requests", "user_id", "users"),
    ("help_messages", "request_id", "help_requests"),
    ("help_messages", "user_id", "users"),
    ("staff_members", "user_id", "users"),
    ("staff_log", "user_id", "users"),
    ("staff_notes", "user_id", "users"),
    ("bulk_changes", "created_by", "users"),
    ("bulk_changes", "undone_by", "users"),
    ("bulk_change_items", "change_id", "bulk_changes"),
    ("password_resets", "user_id", "users"),
    ("user_sessions", "user_id", "users"),
    ("user_sessions", "ended_by", "users"),
]


def _rls_module():
    path = Path(__file__).with_name("test_rls_isolation.py")
    spec = importlib.util.spec_from_file_location("rls_isolation_rows", path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def rows(migrated_db):
    make = _rls_module()._make_fixture_rows
    a, b = migrated_db.make_tenant(), migrated_db.make_tenant()
    return {"a": make(migrated_db, a), "b": make(migrated_db, b)}


def _parent_id(rows: dict, tenant: str, parent: str) -> str:
    return rows[tenant][parent]["id"]


def _update(conn, child: str, column: str, value: str, key: dict) -> None:
    where = sql.SQL(" AND ").join(
        sql.SQL("{} = {}").format(sql.Identifier(k), sql.Placeholder()) for k in key
    )
    conn.execute(
        sql.SQL("UPDATE platform.{} SET {} = %s WHERE {}").format(
            sql.Identifier(child), sql.Identifier(column), where
        ),
        (value, *key.values()),
    )


@pytest.mark.parametrize(("child", "column", "parent"), TENANT_FKS)
def test_cross_tenant_link_is_rejected(migrated_db, rows, child, column, parent):
    key = rows["a"][child]
    other = _parent_id(rows, "b", parent)
    with migrated_db.admin() as conn:
        with pytest.raises(psycopg.errors.ForeignKeyViolation), conn.transaction():
            _update(conn, child, column, other, key)
        # Same tenant is accepted; psycopg.Rollback undoes it so other tests keep their rows.
        with conn.transaction():
            _update(conn, child, column, _parent_id(rows, "a", parent), key)
            raise psycopg.Rollback
