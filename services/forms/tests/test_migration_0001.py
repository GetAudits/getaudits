"""Forms schema (003 T5; AC-003-12, 13; plan A7, constitution Articles 2 and 4)."""

import psycopg
import pytest
from alembic import command
from getaudits_shared.ids import new_id
from psycopg import sql
from psycopg.types.json import Jsonb

TABLES = [
    "checklists",
    "checklist_versions",
    "favourites",
    "activity_log",
    "template_requests",
    "request_counters",
]


def as_tenant(conn: psycopg.Connection, tenant_id: str) -> None:
    conn.execute(sql.SQL("SET LOCAL app.tenant_id = {}").format(sql.Literal(tenant_id)))


def add_checklist(conn, tenant_id: str, name: str = "Site safety") -> tuple[str, str]:
    checklist, version = new_id(), new_id()
    conn.execute(
        "INSERT INTO forms.checklists (id, tenant_id, name, owner_user_id, owner_name,"
        " created_by, updated_by) VALUES (%s, %s, %s, %s, 'Ada', %s, %s)",
        (checklist, tenant_id, name, "1" * 32, "1" * 32, "1" * 32),
    )
    conn.execute(
        "INSERT INTO forms.checklist_versions (id, tenant_id, checklist_id, content)"
        " VALUES (%s, %s, %s, %s)",
        (version, tenant_id, checklist, Jsonb({"pages": []})),
    )
    conn.execute(
        "UPDATE forms.checklists SET draft_version_id = %s WHERE id = %s", (version, checklist)
    )
    return checklist, version


def test_up_and_down(empty_db, make_alembic_config):
    cfg = make_alembic_config(empty_db.admin_url)
    command.upgrade(cfg, "head")
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")


def test_app_role_cannot_bypass_row_security(migrated_db):
    with migrated_db.admin() as conn:
        row = conn.execute(
            "SELECT rolbypassrls, rolsuper FROM pg_roles WHERE rolname = 'forms_app'"
        ).fetchone()
    assert row == (False, False)


@pytest.mark.parametrize("table", TABLES)
def test_every_table_forces_row_security(migrated_db, table):
    with migrated_db.admin() as conn:
        row = conn.execute(
            "SELECT relrowsecurity, relforcerowsecurity FROM pg_class c"
            " JOIN pg_namespace n ON n.oid = c.relnamespace"
            " WHERE n.nspname = 'forms' AND c.relname = %s",
            (table,),
        ).fetchone()
    assert row == (True, True)


def test_cross_tenant_rows_are_invisible_and_unwritable(migrated_db):
    """AC-003-12: one tenant never sees or writes another tenant's rows, in every table."""
    a, b = new_id(), new_id()
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, a)
        checklist, _ = add_checklist(conn, a)
        conn.execute(
            "INSERT INTO forms.favourites (id, tenant_id, user_id, name, field_type, settings)"
            " VALUES (%s, %s, %s, 'Yes no', 'single-choice', '{}')",
            (new_id(), a, "1" * 32),
        )
        conn.execute(
            "INSERT INTO forms.activity_log (id, tenant_id, user_id, action, entity_type,"
            " entity_id) VALUES (%s, %s, %s, 'create', 'checklist', %s)",
            (new_id(), a, "1" * 32, checklist),
        )
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, b)
        for table in TABLES:
            count = conn.execute(f"SELECT count(*) FROM forms.{table}").fetchone()  # noqa: S608
            assert count == (0,), table
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute(
                "INSERT INTO forms.checklists (id, tenant_id, name, owner_user_id, owner_name,"
                " created_by, updated_by) VALUES (%s, %s, 'X', %s, 'Ada', %s, %s)",
                (new_id(), a, "1" * 32, "1" * 32, "1" * 32),
            )
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, a)
        assert conn.execute("SELECT count(*) FROM forms.checklists").fetchone() == (1,)


def test_without_a_tenant_nothing_is_visible(migrated_db):
    with migrated_db.app() as conn, conn.transaction():
        assert conn.execute("SELECT count(*) FROM forms.checklists").fetchone() == (0,)


def test_published_versions_are_frozen(migrated_db):
    """Plan A7: a published version's content, number and state never change."""
    tenant = new_id()
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, tenant)
        _, version = add_checklist(conn, tenant, "Frozen")
        conn.execute(
            "UPDATE forms.checklist_versions SET state = 2, number = 1, published_at = now()"
            " WHERE id = %s",
            (version,),
        )
    for change in (
        "content = '{\"pages\": [1]}'",
        "number = 2",
        "state = 1",
    ):
        with migrated_db.app() as conn, conn.transaction():
            as_tenant(conn, tenant)
            with pytest.raises(psycopg.errors.RaiseException):
                conn.execute(
                    f"UPDATE forms.checklist_versions SET {change} WHERE id = %s",  # noqa: S608
                    (version,),
                )


def test_app_role_cannot_delete(migrated_db):
    """Constitution Article 4: records are archived, never deleted."""
    tenant = new_id()
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, tenant)
        add_checklist(conn, tenant, "Kept")
    for table in TABLES:
        with migrated_db.app() as conn, conn.transaction():
            as_tenant(conn, tenant)
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                conn.execute(f"DELETE FROM forms.{table}")  # noqa: S608


def test_active_names_are_unique_case_insensitive(migrated_db):
    """BR-003-01: archived names may be reused."""
    tenant = new_id()
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, tenant)
        first, _ = add_checklist(conn, tenant, "Kitchen")
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, tenant)
        with pytest.raises(psycopg.errors.UniqueViolation):
            add_checklist(conn, tenant, "KITCHEN")
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, tenant)
        conn.execute("UPDATE forms.checklists SET status = 2 WHERE id = %s", (first,))
        add_checklist(conn, tenant, "kitchen")


def test_version_numbers_are_unique_per_checklist(migrated_db):
    tenant = new_id()
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, tenant)
        checklist, version = add_checklist(conn, tenant, "Numbers")
        conn.execute(
            "UPDATE forms.checklist_versions SET state = 2, number = 1 WHERE id = %s", (version,)
        )
        with pytest.raises(psycopg.errors.UniqueViolation):
            conn.execute(
                "INSERT INTO forms.checklist_versions (id, tenant_id, checklist_id, content,"
                " state, number) VALUES (%s, %s, %s, '{}', 2, 1)",
                (new_id(), tenant, checklist),
            )


def test_every_tenant_table_is_listed(migrated_db):
    """008 T3: a new table with a tenant column cannot skip the row security checks above."""
    with migrated_db.admin() as conn:
        rows = conn.execute(
            "SELECT table_name FROM information_schema.columns"
            " WHERE table_schema = 'forms' AND column_name = 'tenant_id'"
        ).fetchall()
    tenant_tables = {r[0] for r in rows}
    assert tenant_tables - {"outbox", "inbox"} <= set(TABLES)
