"""Migration 0009 (feature 002 T19, plan A19): associations."""

import psycopg
import pytest
from getaudits_shared.ids import new_id
from psycopg import sql


def _as_tenant(conn, tenant: str) -> None:
    conn.execute(sql.SQL("SET app.tenant_id = {}").format(sql.Literal(tenant)))


def _insert(conn, tenant: str, name: str, **extra) -> None:
    row = {"id": new_id(), "tenant_id": tenant, "name": name, **extra}
    conn.execute(
        sql.SQL("INSERT INTO platform.associations ({}) VALUES ({})").format(
            sql.SQL(", ").join(map(sql.Identifier, row)),
            sql.SQL(", ").join(sql.Placeholder() * len(row)),
        ),
        tuple(row.values()),
    )


def test_association_defaults_and_rules(migrated_db):
    tenant = migrated_db.make_tenant()
    with migrated_db.admin() as conn:
        _as_tenant(conn, tenant)
        _insert(conn, tenant, "Opening checks", checklist_ids=[new_id()])
        row = conn.execute(
            "SELECT applies_to, status, company_id, location_ids, custom_field_ids,"
            " checklist_department_ids, checklist_tag_ids FROM platform.associations"
            " WHERE tenant_id = %s",
            (tenant,),
        ).fetchone()
        assert row == ("all", 1, None, [], [], [], [])
        # Names are unique in the tenant, ignoring case and spaces at the ends.
        with pytest.raises(psycopg.errors.UniqueViolation), conn.transaction():
            _insert(conn, tenant, " opening CHECKS ", checklist_ids=[new_id()])
        with pytest.raises(psycopg.errors.CheckViolation), conn.transaction():
            _insert(conn, tenant, "Bad scope", applies_to="everything")
        with pytest.raises(psycopg.errors.CheckViolation), conn.transaction():
            _insert(conn, tenant, "   ")
        with pytest.raises(psycopg.errors.CheckViolation), conn.transaction():
            _insert(conn, tenant, "Bad id", checklist_ids=["not-an-id"])


def test_association_indexes_for_lookups_exist(migrated_db):
    with migrated_db.admin() as conn:
        rows = conn.execute(
            "SELECT indexname, indexdef FROM pg_indexes WHERE schemaname = 'platform'"
            " AND tablename = 'associations'"
        ).fetchall()
    defs = " ".join(d for _, d in rows)
    for column in ("location_ids", "custom_field_ids", "checklist_ids"):
        assert f"USING gin ({column})" in defs
