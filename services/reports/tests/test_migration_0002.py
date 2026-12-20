"""Report settings, logo uploads and the activity log (006 T21; FR-006-27; plan A14)."""

import psycopg
import pytest
from alembic import command
from getaudits_shared.ids import new_id
from psycopg import sql
from psycopg.types.json import Jsonb


def as_tenant(conn: psycopg.Connection, tenant_id: str) -> None:
    conn.execute(sql.SQL("SET LOCAL app.tenant_id = {}").format(sql.Literal(tenant_id)))


def test_up_and_down_to_0001(empty_db, make_alembic_config):
    cfg = make_alembic_config(empty_db.admin_url)
    command.upgrade(cfg, "head")
    command.downgrade(cfg, "0001")
    command.upgrade(cfg, "head")


def test_settings_overrides_archive_and_logos_have_states(migrated_db):
    tenant = new_id()
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, tenant)
        sid = new_id()
        conn.execute(
            "INSERT INTO reports.settings (tenant_id, id, checklist_id, payload, updated_by)"
            " VALUES (%s, %s, %s, %s, %s)",
            (tenant, sid, new_id(), Jsonb({}), new_id()),
        )
        row = conn.execute("SELECT archived FROM reports.settings WHERE id = %s", (sid,)).fetchone()
        assert row == (False,)
        lid = new_id()
        conn.execute(
            "INSERT INTO reports.logos (tenant_id, id, storage_key, content_type, size_bytes,"
            " file_name, created_by) VALUES (%s, %s, 'k', 'image/png', 10, 'logo.png', %s)",
            (tenant, lid, new_id()),
        )
        state = conn.execute("SELECT state FROM reports.logos WHERE id = %s", (lid,)).fetchone()
        assert state == ("pending",)
        with pytest.raises(psycopg.errors.CheckViolation):
            conn.execute("UPDATE reports.logos SET state = 'gone' WHERE id = %s", (lid,))


def test_activity_log_is_tenant_scoped_and_append_only(migrated_db):
    a, b = new_id(), new_id()
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, a)
        conn.execute(
            "INSERT INTO reports.activity_log (id, tenant_id, user_id, user_name, action,"
            " entity_type, entity_id) VALUES (%s, %s, %s, 'Ada', 'update', 'report_settings', %s)",
            (new_id(), a, new_id(), new_id()),
        )
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, b)
        assert conn.execute("SELECT count(*) FROM reports.activity_log").fetchone() == (0,)
    with migrated_db.app() as conn, conn.transaction():
        as_tenant(conn, a)
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute("UPDATE reports.activity_log SET action = 'x'")
