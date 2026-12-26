"""Cross-tenant isolation through the runtime role, one case per tenant table (AC-001-07).

Each table holds one row for tenant A and one for tenant B. With the tenant set to A, the
runtime role `platform_app` must not see, insert, change, move or delete B's row. A refusal is
either "no row matched" or a privilege error (row-level security or a missing grant). A positive
control proves A's own row is visible, so the checks are not empty.

`TABLE_CASES` is also read by `test_tables_covered.py`: a new table needs an entry here.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import psycopg
import pytest
from getaudits_shared.ids import new_id
from psycopg import sql
from psycopg.types.json import Jsonb


@dataclass(frozen=True)
class Case:
    key: tuple[str, ...]  # columns that identify the tenant's fixture row
    tenant_column: str = "tenant_id"


TABLE_CASES: dict[str, Case] = {
    "tenants": Case(key=("id",), tenant_column="id"),
    "hierarchy_types": Case(key=("id",)),
    "hierarchy_nodes": Case(key=("id",)),
    "companies": Case(key=("id",)),
    "locations": Case(key=("id",)),
    "users": Case(key=("id",)),
    "roles": Case(key=("id",)),
    "policies": Case(key=("id",)),
    "user_roles": Case(key=("user_id", "role_id")),
    "role_policies": Case(key=("role_id", "policy_id")),
    "code_counters": Case(key=("tenant_id", "kind")),
    "activity_log": Case(key=("id",)),
    "licence_seats": Case(key=("tenant_id", "licence_type")),
    "tag_categories": Case(key=("id",)),
    "tags": Case(key=("id",)),
    "departments": Case(key=("id",)),
    "custom_fields": Case(key=("id",)),
    "associations": Case(key=("id",)),
    "api_keys": Case(key=("id",)),
    "governance_settings": Case(key=("tenant_id",)),
    "idempotency_records": Case(key=("key_id", "idempotency_key")),
    "audit_trail": Case(key=("module", "id")),
    "inbox": Case(key=("event_id",)),
    "subscriptions": Case(key=("id",)),
    "tenant_plans": Case(key=("tenant_id",)),
    "payment_events": Case(key=("event_id",)),
    "billing_profiles": Case(key=("tenant_id",)),
    "mobile_codes": Case(key=("id",)),
    "ai_switch": Case(key=("tenant_id",)),  # 010 T9
    "sign_up_attempts": Case(key=("tenant_id",)),  # 021 T1
    "trial_reminders": Case(key=("tenant_id", "kind")),  # 022 T5
    # 027 T1
    "help_requests": Case(key=("id",)),
    "help_messages": Case(key=("id",)),
    "staff_members": Case(key=("user_id",)),
    "staff_log": Case(key=("id",)),
    "staff_notes": Case(key=("id",)),
    "user_sessions": Case(key=("id",)),  # 031 T1
    "bulk_changes": Case(key=("id",)),  # 032 T1
    "password_resets": Case(key=("id",)),  # 034 T1
    "bulk_change_items": Case(key=("change_id", "entity_id")),  # 032 T1
}


def _set_tenant(conn: psycopg.Connection, tenant_id: str) -> None:
    conn.execute(sql.SQL("SET LOCAL app.tenant_id = {}").format(sql.Literal(tenant_id)))


def _insert(conn: psycopg.Connection, table: str, row: dict[str, Any]) -> None:
    query = sql.SQL("INSERT INTO platform.{} ({}) VALUES ({})").format(
        sql.Identifier(table),
        sql.SQL(", ").join(map(sql.Identifier, row)),
        sql.SQL(", ").join(sql.Placeholder() * len(row)),
    )
    conn.execute(query, tuple(row.values()))


def _rows_for(tenant_id: str, refs: dict[str, str]) -> dict[str, dict[str, Any]]:
    """One new row per table for a tenant, using that tenant's existing ids in `refs`."""
    return {
        "tenants": {"id": tenant_id, "name": "x", "code": f"X{tenant_id[:8]}"},
        "hierarchy_types": {"id": new_id(), "tenant_id": tenant_id, "type": "T", "name": "T"},
        "hierarchy_nodes": {
            "id": new_id(),
            "tenant_id": tenant_id,
            "hierarchy_type_id": refs.get("hierarchy_type", ""),
            "name": "N",
            "code": f"N{new_id()[:8]}",
            "path": "/n",
        },
        "companies": {
            "id": new_id(),
            "tenant_id": tenant_id,
            "name": "Company",
            "code": f"C{new_id()[:8]}",
        },
        "locations": {
            "id": new_id(),
            "tenant_id": tenant_id,
            "company_id": refs.get("company", ""),
            "name": "Location",
            "code": f"L{new_id()[:8]}",
            "time_zone": "UTC",
        },
        "users": {
            "id": new_id(),
            "tenant_id": tenant_id,
            "auth_subject": f"sub-{new_id()}",
            "name": "User",
            "licence_type": "FULL",
        },
        "roles": {
            "id": new_id(),
            "tenant_id": tenant_id,
            "name": f"Role {new_id()[:8]}",
            "licence_type": "LITE",
        },
        "policies": {
            "id": new_id(),
            "tenant_id": tenant_id,
            "name": f"Policy {new_id()[:8]}",
            "licence_type": "LITE",
        },
        "user_roles": {
            "tenant_id": tenant_id,
            "user_id": refs.get("user", ""),
            "role_id": refs.get("role", ""),
        },
        "role_policies": {
            "tenant_id": tenant_id,
            "role_id": refs.get("role", ""),
            "policy_id": refs.get("policy", ""),
        },
        "code_counters": {"tenant_id": tenant_id, "kind": f"k{new_id()[:8]}"},
        "licence_seats": {"tenant_id": tenant_id, "licence_type": "GUEST", "seats": 1},
        "tag_categories": {"id": new_id(), "tenant_id": tenant_id, "name": f"Cat {new_id()[:8]}"},
        "tags": {
            "id": new_id(),
            "tenant_id": tenant_id,
            "category_id": refs.get("tag_category", ""),
            "name": "Tag",
        },
        "departments": {"id": new_id(), "tenant_id": tenant_id, "name": f"Dept {new_id()[:8]}"},
        "custom_fields": {
            "id": new_id(),
            "tenant_id": tenant_id,
            "field_name": f"f{new_id()[:8]}",
            "field_type": "text",
        },
        "associations": {
            "id": new_id(),
            "tenant_id": tenant_id,
            "name": f"Assoc {new_id()[:8]}",
            "company_id": refs.get("company"),
            "checklist_ids": [new_id()],
        },
        "api_keys": {
            "id": new_id(),
            "tenant_id": tenant_id,
            "name": "Key",
            "prefix": new_id()[:8],
            "secret_hash": new_id() * 2,
            "permissions": ["reporting:read"],
            "created_by": refs.get("user", ""),
        },
        "governance_settings": {"tenant_id": tenant_id, "date_format": "YYYY-MM-DD"},
        "ai_switch": {
            "tenant_id": tenant_id,
            "enabled": False,
            "changed_at": datetime(2027, 1, 1, tzinfo=UTC),
        },
        "trial_reminders": {"tenant_id": tenant_id, "kind": "four_days"},
        "help_requests": {
            "id": new_id(),
            "tenant_id": tenant_id,
            "user_id": refs.get("user", ""),
            "kind": "how_to",
            "title": "Question",
        },
        "help_messages": {
            "id": new_id(),
            "tenant_id": tenant_id,
            "request_id": refs.get("help_request", ""),
            "user_id": refs.get("user", ""),
            "body": "Text",
        },
        "staff_members": {
            "tenant_id": tenant_id,
            "user_id": refs.get("user", ""),
            "role": "support",
        },
        "staff_log": {
            "id": new_id(),
            "tenant_id": tenant_id,
            "user_id": refs.get("user", ""),
            "action": "note",
        },
        "staff_notes": {
            "id": new_id(),
            "tenant_id": tenant_id,
            "user_id": refs.get("user", ""),
            "customer_id": tenant_id,
            "body": "Text",
        },
        "user_sessions": {
            "id": new_id(),
            "tenant_id": tenant_id,
            "user_id": refs.get("user", ""),
            "origin_jti": new_id(),
            "device": "Chrome on Windows",
        },
        "password_resets": {
            "id": new_id(),
            "tenant_id": tenant_id,
            "user_id": refs.get("user", ""),
            "secret_hash": new_id() * 2,
            "ends_at": "2030-01-01T00:00:00Z",
        },
        "bulk_changes": {
            "id": new_id(),
            "tenant_id": tenant_id,
            "kind": "user",
            "change": Jsonb({}),
            "created_by": refs.get("user", ""),
        },
        "bulk_change_items": {
            "tenant_id": tenant_id,
            "change_id": refs.get("bulk_change", ""),
            "entity_id": new_id(),
            "name": "Someone",
            "before": Jsonb({}),
            "after": Jsonb({}),
            "state": "ready",
        },
        "sign_up_attempts": {
            "tenant_id": tenant_id,
            "email_hash": "a" * 64,
            "address_hash": "b" * 64,
        },
        "mobile_codes": {
            "tenant_id": tenant_id,
            "id": new_id(),
            "user_id": refs.get("user", ""),
            "purpose": "verify",
            "phone": "+919876543210",
            "code_hash": "0" * 64,
            "expires_at": datetime(2027, 1, 1, tzinfo=UTC),
        },
        "idempotency_records": {
            "tenant_id": tenant_id,
            "key_id": new_id(),
            "idempotency_key": "k-1",
            "request_hash": new_id() * 2,
            "status": 201,
            "response": Jsonb({"id": "x"}),
            "created_at": datetime(2027, 1, 1, tzinfo=UTC),
            "expires_at": datetime(2027, 1, 2, tzinfo=UTC),
        },
        "audit_trail": {
            "tenant_id": tenant_id,
            "module": "forms",
            "id": new_id(),
            "at": datetime(2027, 1, 1, tzinfo=UTC),
            "record_type": "checklist",
            "record_id": new_id(),
            "action": "create",
        },
        "inbox": {
            "tenant_id": tenant_id,
            "event_id": new_id(),
            "kind": "activity.recorded",
            "received_at": datetime(2027, 1, 1, tzinfo=UTC),
        },
        "subscriptions": {
            "id": new_id(),
            "tenant_id": tenant_id,
            "provider_id": f"sub_{new_id()[:14]}",
            "plan_code": "standard",
            "cycle": "monthly",
            "full_licences": 3,
            "status": "active",
            "requested_by": refs.get("user"),
        },
        "tenant_plans": {
            "tenant_id": tenant_id,
            "plan_code": "standard",
            "cycle": "monthly",
            "expires_at": datetime(2027, 1, 1, tzinfo=UTC),
            "source": "provider",
            "subscription_id": refs.get("subscription"),
            "updated_by": refs.get("user"),
        },
        "payment_events": {
            "tenant_id": tenant_id,
            "event_id": f"evt_{new_id()[:14]}",
            "event": "subscription.activated",
            "payload": Jsonb({"event": "subscription.activated"}),
        },
        "billing_profiles": {
            "tenant_id": tenant_id,
            "legal_name": "North Ltd",
            "email": "accounts@example.test",
            "address_line1": "1 High Street",
            "city": "Pune",
            "state": "Maharashtra",
            "postcode": "411001",
            "gstin": "27AAAAA0000A1Z5",
            "updated_by": refs.get("user"),
        },
        "activity_log": {
            "id": new_id(),
            "tenant_id": tenant_id,
            "action": "create",
            "entity_type": "company",
            "entity_id": refs.get("company", ""),
        },
    }


def _make_fixture_rows(db, tenant_id: str) -> dict[str, dict[str, Any]]:
    """Create one row per tenant table for a tenant (as the superuser) and return their keys."""
    refs: dict[str, str] = {}
    keys: dict[str, dict[str, Any]] = {"tenants": {"id": tenant_id}}
    with db.admin() as conn, conn.transaction():
        _set_tenant(conn, tenant_id)
        refs["hierarchy_type"] = conn.execute(
            "SELECT id FROM platform.hierarchy_types WHERE tenant_id = %s", (tenant_id,)
        ).fetchone()[0]
        rows: dict[str, dict[str, Any]] = {}
        # Rows are built in three waves because later rows refer to ids of earlier ones.
        waves = [
            [
                "hierarchy_types",
                "hierarchy_nodes",
                "companies",
                "tag_categories",
                "audit_trail",
                "inbox",
                "payment_events",
            ],
            ["locations", "users", "roles", "policies", "departments", "custom_fields"],
            [
                "user_roles",
                "role_policies",
                "code_counters",
                "activity_log",
                "licence_seats",
                "tags",
                "associations",
                "api_keys",
                "governance_settings",
                "idempotency_records",
                "subscriptions",
                "billing_profiles",
                "mobile_codes",
                "ai_switch",
                "sign_up_attempts",
                "trial_reminders",
                "help_requests",
                "staff_members",
                "staff_log",
                "staff_notes",
                "user_sessions",
                "password_resets",
                "bulk_changes",
            ],
            ["tenant_plans", "help_messages", "bulk_change_items"],
        ]
        for wave in waves:
            built = _rows_for(tenant_id, refs)
            for table in wave:
                rows[table] = built[table]
                _insert(conn, table, rows[table])
            if "companies" in rows:
                refs["company"] = rows["companies"]["id"]
                refs["tag_category"] = rows["tag_categories"]["id"]
            if "subscriptions" in rows:
                refs["subscription"] = rows["subscriptions"]["id"]
                refs["help_request"] = rows["help_requests"]["id"]
                refs["bulk_change"] = rows["bulk_changes"]["id"]
            if "users" in rows:
                refs.update(user=rows["users"]["id"], role=rows["roles"]["id"])
                refs["policy"] = rows["policies"]["id"]
        for table, case in TABLE_CASES.items():
            if table != "tenants":
                keys[table] = {col: rows[table][col] for col in case.key}
    keys["_refs"] = refs
    return keys


@pytest.fixture(scope="module")
def two_tenants(migrated_db):
    a, b = migrated_db.make_tenant(), migrated_db.make_tenant()
    return {
        "a": a,
        "b": b,
        "rows_a": _make_fixture_rows(migrated_db, a),
        "rows_b": _make_fixture_rows(migrated_db, b),
    }


def _where(key: dict[str, Any]) -> tuple[sql.Composable, tuple[Any, ...]]:
    clause = sql.SQL(" AND ").join(
        sql.SQL("{} = {}").format(sql.Identifier(col), sql.Placeholder()) for col in key
    )
    return clause, tuple(key.values())


def _count(conn: psycopg.Connection, table: str, key: dict[str, Any]) -> int:
    clause, params = _where(key)
    query = sql.SQL("SELECT count(*) FROM platform.{} WHERE {}").format(
        sql.Identifier(table), clause
    )
    return conn.execute(query, params).fetchone()[0]


def _run_as_app(db, tenant_id: str, query: sql.Composable, params: tuple[Any, ...]) -> int | str:
    """Run one statement as platform_app with the tenant set. Returns rowcount or 'refused'."""
    with db.app() as conn:
        try:
            with conn.transaction():
                _set_tenant(conn, tenant_id)
                cur = conn.execute(query, params)
                return cur.rowcount
        except psycopg.errors.InsufficientPrivilege:
            return "refused"


TABLES = sorted(TABLE_CASES)


@pytest.mark.parametrize("table", TABLES)
def test_select_sees_own_row_and_not_the_other_tenants(migrated_db, two_tenants, table):
    with migrated_db.app() as conn, conn.transaction():
        _set_tenant(conn, two_tenants["a"])
        own = _count(conn, table, two_tenants["rows_a"][table])
        other = _count(conn, table, two_tenants["rows_b"][table])
        column = TABLE_CASES[table].tenant_column
        other_any = _count(conn, table, {column: two_tenants["b"]})
    assert own == 1
    assert other == 0
    assert other_any == 0


@pytest.mark.parametrize("table", TABLES)
def test_insert_for_the_other_tenant_is_refused(migrated_db, two_tenants, table):
    b = two_tenants["b"]
    row = _rows_for(b, two_tenants["rows_b"]["_refs"])[table]
    if table == "tenants":
        row = {**row, "id": new_id()}
    query = sql.SQL("INSERT INTO platform.{} ({}) VALUES ({})").format(
        sql.Identifier(table),
        sql.SQL(", ").join(map(sql.Identifier, row)),
        sql.SQL(", ").join(sql.Placeholder() * len(row)),
    )
    assert _run_as_app(migrated_db, two_tenants["a"], query, tuple(row.values())) == "refused"


@pytest.mark.parametrize("table", TABLES)
def test_update_of_the_other_tenants_row_changes_nothing(migrated_db, two_tenants, table):
    column = TABLE_CASES[table].tenant_column
    clause, params = _where(two_tenants["rows_b"][table])
    query = sql.SQL("UPDATE platform.{} SET {} = {} WHERE {}").format(
        sql.Identifier(table), sql.Identifier(column), sql.Identifier(column), clause
    )
    assert _run_as_app(migrated_db, two_tenants["a"], query, params) in (0, "refused")


@pytest.mark.parametrize("table", TABLES)
def test_moving_own_row_to_the_other_tenant_is_refused(migrated_db, two_tenants, table):
    column = TABLE_CASES[table].tenant_column
    clause, params = _where(two_tenants["rows_a"][table])
    query = sql.SQL("UPDATE platform.{} SET {} = {} WHERE {}").format(
        sql.Identifier(table), sql.Identifier(column), sql.Placeholder(), clause
    )
    result = _run_as_app(migrated_db, two_tenants["a"], query, (two_tenants["b"], *params))
    assert result == "refused"


@pytest.mark.parametrize("table", TABLES)
def test_delete_of_the_other_tenants_row_removes_nothing(migrated_db, two_tenants, table):
    clause, params = _where(two_tenants["rows_b"][table])
    query = sql.SQL("DELETE FROM platform.{} WHERE {}").format(sql.Identifier(table), clause)
    assert _run_as_app(migrated_db, two_tenants["a"], query, params) in (0, "refused")
    with migrated_db.admin() as conn:
        assert _count(conn, table, two_tenants["rows_b"][table]) == 1
