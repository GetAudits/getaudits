"""Schedules schema (004 T4; plan data model; constitution Articles 2 and 4)."""

from datetime import UTC, datetime, timedelta

import psycopg
import pytest
from alembic import command
from getaudits_shared.ids import new_id
from psycopg import sql
from psycopg.types.json import Jsonb

TABLES = ["schedules", "occurrences", "activity_log", "idempotency_records"]
USER = "1" * 32
START = datetime(2027, 1, 4, 9, 0, tzinfo=UTC)


def as_tenant(conn: psycopg.Connection, tenant_id: str) -> None:
    conn.execute(sql.SQL("SET LOCAL app.tenant_id = {}").format(sql.Literal(tenant_id)))


def add_schedule(conn, tenant_id: str, title: str = "Opening checks") -> str:
    schedule = new_id()
    conn.execute(
        "INSERT INTO schedules.schedules (id, tenant_id, company_id, company_name, title,"
        " assignee_mode, rule, start_time, duration_minutes, created_by, created_by_name,"
        " updated_by) VALUES (%s, %s, %s, 'Company One', %s, 'any', %s, '09:00', 60,"
        " %s, 'Ada', %s)",
        (schedule, tenant_id, "c" * 32, title, Jsonb({"kind": "daily"}), USER, USER),
    )
    return schedule


def add_occurrence(conn, tenant_id: str, schedule: str, *, assignee_key: str = "") -> str:
    occurrence = new_id()
    conn.execute(
        "INSERT INTO schedules.occurrences (id, tenant_id, schedule_id, location_id,"
        " location_name, time_zone, company_id, company_name, checklist_id, checklist_name,"
        " assignee_ids, assignee_key, mode, slot_date, starts_at, ends_at)"
        " VALUES (%s, %s, %s, %s, 'Site One', 'UTC', %s, 'Company One', %s, 'Safety',"
        " %s, %s, 'any', %s, %s, %s)",
        (
            occurrence,
            tenant_id,
            schedule,
            "3" * 32,
            "c" * 32,
            "d" * 32,
            [USER],
            assignee_key,
            START.date(),
            START,
            START + timedelta(hours=1),
        ),
    )
    return occurrence


def test_up_and_down(empty_db, make_alembic_config):
    cfg = make_alembic_config(empty_db.admin_url)
    command.upgrade(cfg, "head")
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")


def test_app_role_cannot_bypass_row_security(migrated_db):
    with migrated_db.admin() as conn:
        row = conn.execute(
            "SELECT rolbypassrls, rolsuper FROM pg_roles WHERE rolname = 'schedules_app'"
        ).fetchone()
    assert row == (False, False)


@pytest.mark.parametrize("table", TABLES)
def test_every_table_forces_row_security(migrated_db, table):
    with migrated_db.admin() as conn:
        row = conn.execute(
            "SELECT relrowsecurity, relforcerowsecurity FROM pg_class c"
            " JOIN pg_namespace n ON n.oid = c.relnamespace"
            " WHERE n.nspname = 'schedules' AND c.relname = %s",
            (table,),
        ).fetchone()
    assert row == (True, True)


def test_cross_tenant_rows_are_invisible_and_unwritable(migrated_db):
    """One tenant never sees or writes another tenant's rows, in every table."""
    a, b = new_id(), new_id()
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, a)
        schedule = add_schedule(conn, a)
        add_occurrence(conn, a, schedule)
        conn.execute(
            "INSERT INTO schedules.activity_log (id, tenant_id, user_id, action, entity_type,"
            " entity_id) VALUES (%s, %s, %s, 'create', 'schedule', %s)",
            (new_id(), a, USER, schedule),
        )
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, b)
        for table in TABLES:
            count = conn.execute(f"SELECT count(*) FROM schedules.{table}").fetchone()  # noqa: S608
            assert count == (0,), table
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            add_schedule(conn, a)
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, b)
        with pytest.raises(psycopg.errors.ForeignKeyViolation):
            # Another tenant's schedule id cannot be used: the key includes the tenant.
            add_occurrence(conn, b, schedule)
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, a)
        assert conn.execute("SELECT count(*) FROM schedules.occurrences").fetchone() == (1,)


def test_without_a_tenant_nothing_is_visible(migrated_db):
    with migrated_db.app() as conn, conn.transaction():
        assert conn.execute("SELECT count(*) FROM schedules.schedules").fetchone() == (0,)


def test_app_role_deletes_only_occurrences(migrated_db):
    """Constitution Article 4, plan A9: only never-started occurrences are replaced."""
    tenant = new_id()
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, tenant)
        schedule = add_schedule(conn, tenant, "Kept")
        add_occurrence(conn, tenant, schedule)
    for table in ["schedules", "activity_log"]:
        with migrated_db.app() as conn, conn.transaction():
            as_tenant(conn, tenant)
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                conn.execute(f"DELETE FROM schedules.{table}")  # noqa: S608
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, tenant)
        conn.execute("DELETE FROM schedules.occurrences WHERE schedule_id = %s", (schedule,))


def test_generation_is_idempotent_per_slot(migrated_db):
    """One row per schedule, location, checklist, assignee key and start."""
    tenant = new_id()
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, tenant)
        schedule = add_schedule(conn, tenant, "Slots")
        add_occurrence(conn, tenant, schedule)
        add_occurrence(conn, tenant, schedule, assignee_key=USER)
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, tenant)
        with pytest.raises(psycopg.errors.UniqueViolation):
            add_occurrence(conn, tenant, schedule)


@pytest.mark.parametrize(
    ("column", "value"),
    [
        ("status", 5),
        ("mode", "some"),
        ("ends_at", START - timedelta(minutes=1)),
    ],
)
def test_occurrence_checks(migrated_db, column, value):
    tenant = new_id()
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, tenant)
        schedule = add_schedule(conn, tenant, f"Checks {column}")
        occurrence = add_occurrence(conn, tenant, schedule)
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, tenant)
        with pytest.raises(psycopg.errors.CheckViolation):
            conn.execute(
                sql.SQL("UPDATE schedules.occurrences SET {} = %s WHERE id = %s").format(
                    sql.Identifier(column)
                ),
                (value, occurrence),
            )


@pytest.mark.parametrize(
    ("column", "value"),
    [("assignee_mode", "some"), ("duration_minutes", 10), ("status", 3), ("title", " ")],
)
def test_schedule_checks(migrated_db, column, value):
    tenant = new_id()
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, tenant)
        schedule = add_schedule(conn, tenant, f"Checks {column}")
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, tenant)
        with pytest.raises(psycopg.errors.CheckViolation):
            conn.execute(
                sql.SQL("UPDATE schedules.schedules SET {} = %s WHERE id = %s").format(
                    sql.Identifier(column)
                ),
                (value, schedule),
            )
