"""Migrations 0007 and 0008 (feature 002 T12): managed tags with the free-text tag migration,
departments, custom fields, and the indexes for dynamic selections (plan A13 as changed in the
T12 log: records keep tag labels; the catalogue lists every label)."""

import psycopg
import pytest
from alembic import command
from getaudits_shared.ids import new_id
from psycopg import sql

TAGGED = {
    "locations": ["Region: North", "vip", "Region: South"],
    "users": ["Region: North", "night shift"],
    "hierarchy_nodes": ["Area: West: Coast", "vip"],
}


def _as_tenant(conn, tenant: str) -> None:
    conn.execute(sql.SQL("SET app.tenant_id = {}").format(sql.Literal(tenant)))


def _tag_records(conn, tenant: str) -> None:
    """One tagged location, user and hierarchy node, written as 001 wrote them (free text)."""
    company = new_id()
    conn.execute(
        "INSERT INTO platform.companies (id, tenant_id, name, code) VALUES (%s, %s, 'C', %s)",
        (company, tenant, f"C{company[:6]}"),
    )
    conn.execute(
        "INSERT INTO platform.locations (id, tenant_id, company_id, name, code, time_zone, tags)"
        " VALUES (%s, %s, %s, 'L', %s, 'UTC', %s)",
        (new_id(), tenant, company, f"L{company[:6]}", TAGGED["locations"]),
    )
    uid = new_id()
    conn.execute(
        "INSERT INTO platform.users (id, tenant_id, auth_subject, name, licence_type, tags)"
        " VALUES (%s, %s, %s, 'U', 'FULL', %s)",
        (uid, tenant, f"sub-{uid}", TAGGED["users"]),
    )
    htype = conn.execute(
        "SELECT id FROM platform.hierarchy_types WHERE tenant_id = %s", (tenant,)
    ).fetchone()[0]
    conn.execute(
        "INSERT INTO platform.hierarchy_nodes"
        " (id, tenant_id, hierarchy_type_id, name, code, path, tags)"
        " VALUES (%s, %s, %s, 'N', %s, '/n', %s)",
        (new_id(), tenant, htype, f"N{uid[:6]}", TAGGED["hierarchy_nodes"]),
    )


def _tags_on_records(conn, tenant: str) -> dict[str, list[str]]:
    return {
        table: conn.execute(
            sql.SQL("SELECT tags FROM platform.{} WHERE tenant_id = %s AND tags <> '{{}}'").format(
                sql.Identifier(table)
            ),
            (tenant,),
        ).fetchone()[0]
        for table in TAGGED
    }


def _catalogue(conn, tenant: str) -> set[tuple[str, str]]:
    rows = conn.execute(
        "SELECT c.name, t.name FROM platform.tags t"
        " JOIN platform.tag_categories c ON c.id = t.category_id AND c.tenant_id = t.tenant_id"
        " WHERE t.tenant_id = %s",
        (tenant,),
    ).fetchall()
    return {(c, t) for c, t in rows}


def test_free_text_tags_move_to_the_catalogue_and_records_keep_every_value(
    empty_db, make_alembic_config
):
    cfg = make_alembic_config(empty_db.admin_url)
    command.upgrade(cfg, "0006")
    tenant = empty_db.make_tenant()
    other = empty_db.make_tenant()
    with empty_db.admin() as conn, conn.transaction():
        _as_tenant(conn, tenant)
        _tag_records(conn, tenant)
        before = _tags_on_records(conn, tenant)

    command.upgrade(cfg, "0007")

    with empty_db.admin() as conn:
        after = _tags_on_records(conn, tenant)
        assert after == before  # count before equals count after, value for value
        assert _catalogue(conn, tenant) == {
            ("Region", "North"),
            ("Region", "South"),
            ("Area", "West: Coast"),  # split at the first ": " only
            ("Uncategorised", "vip"),
            ("Uncategorised", "night shift"),
        }
        assert _catalogue(conn, other) == set()  # nothing leaks to another tenant
    command.upgrade(cfg, "head")
    command.downgrade(cfg, "0006")
    with empty_db.admin() as conn:
        assert _tags_on_records(conn, tenant) == before  # downgrade loses nothing either


def test_tag_names_are_unique_within_a_category_and_categories_have_no_colon(migrated_db):
    tenant = migrated_db.make_tenant()
    with migrated_db.admin() as conn:
        _as_tenant(conn, tenant)
        cat, cat2 = new_id(), new_id()
        conn.execute(
            "INSERT INTO platform.tag_categories (id, tenant_id, name) VALUES (%s, %s, 'Area'),"
            " (%s, %s, 'Shift')",
            (cat, tenant, cat2, tenant),
        )
        conn.execute(
            "INSERT INTO platform.tags (id, tenant_id, category_id, name) VALUES (%s, %s, %s, 'A')",
            (new_id(), tenant, cat),
        )
        conn.execute(  # the same name in another category is fine
            "INSERT INTO platform.tags (id, tenant_id, category_id, name) VALUES (%s, %s, %s, 'A')",
            (new_id(), tenant, cat2),
        )
        with pytest.raises(psycopg.errors.UniqueViolation), conn.transaction():
            conn.execute(
                "INSERT INTO platform.tags (id, tenant_id, category_id, name)"
                " VALUES (%s, %s, %s, 'A')",
                (new_id(), tenant, cat),
            )
        with pytest.raises(psycopg.errors.CheckViolation), conn.transaction():
            conn.execute(
                "INSERT INTO platform.tag_categories (id, tenant_id, name)"
                " VALUES (%s, %s, 'Bad: name')",
                (new_id(), tenant),
            )


def test_department_and_custom_field_rules(migrated_db):
    tenant = migrated_db.make_tenant()
    with migrated_db.admin() as conn:
        _as_tenant(conn, tenant)
        conn.execute(
            "INSERT INTO platform.departments (id, tenant_id, name) VALUES (%s, %s, 'Kitchen')",
            (new_id(), tenant),
        )
        with pytest.raises(psycopg.errors.UniqueViolation), conn.transaction():
            conn.execute(
                "INSERT INTO platform.departments (id, tenant_id, name) VALUES (%s, %s, 'Kitchen')",
                (new_id(), tenant),
            )
        conn.execute(
            "INSERT INTO platform.custom_fields (id, tenant_id, field_name, field_type, options)"
            " VALUES (%s, %s, 'shift', 'single_choice', '[\"Day\", \"Night\"]')",
            (new_id(), tenant),
        )
        with pytest.raises(psycopg.errors.UniqueViolation), conn.transaction():
            conn.execute(
                "INSERT INTO platform.custom_fields (id, tenant_id, field_name, field_type)"
                " VALUES (%s, %s, 'shift', 'text')",
                (new_id(), tenant),
            )
        with pytest.raises(psycopg.errors.CheckViolation), conn.transaction():
            conn.execute(
                "INSERT INTO platform.custom_fields (id, tenant_id, field_name, field_type)"
                " VALUES (%s, %s, 'other', 'date')",
                (new_id(), tenant),
            )


def test_indexes_for_dynamic_selections_exist(migrated_db):
    with migrated_db.admin() as conn:
        rows = conn.execute(
            "SELECT indexname, indexdef FROM pg_indexes WHERE schemaname = 'platform'"
        ).fetchall()
    defs = {name: d for name, d in rows}
    for table in ("locations", "users", "hierarchy_nodes"):
        assert "USING gin (tags)" in defs[f"{table}_tags_gin"]
    assert "text_pattern_ops" in defs["hierarchy_nodes_path_prefix"]
