"""Forms feeds the audit trail (009 T16; FR-009-21; AC-009-07; plan A11).

Each activity log row adds one `activity.recorded` event to the outbox in the same transaction,
with who, the record and its reference, the action and the names of the fields that changed. The
migration sends the rows logged before it once. Every module service runs the same SQL
(`getaudits_shared.trail`); forms stands for them here.
"""

import hashlib

from alembic import command
from getaudits_shared.events import Event
from getaudits_shared.ids import new_id
from psycopg import sql
from psycopg.types.json import Jsonb

from .test_checklist_events import create


def trail_events(db, tenant) -> list[Event]:
    with db.admin() as conn:
        rows = conn.execute(
            "SELECT data FROM forms.outbox WHERE tenant_id = %s AND kind = 'activity.recorded'"
            " ORDER BY created_at, id",
            (tenant,),
        ).fetchall()
    return [Event.model_validate(row[0]) for row in rows]


def test_each_logged_change_sends_one_trail_event(api, migrated_db, tenant):
    cid = create(api, tenant, "Kitchen checks")
    renamed = api.client.put(
        f"/api/forms/checklists/{cid}", json={"name": "Kitchen safety"}, headers=api.as_user(tenant)
    )
    assert renamed.status_code == 200, renamed.text
    with migrated_db.admin() as conn:
        logged = conn.execute(
            "SELECT id, action FROM forms.activity_log WHERE tenant_id = %s ORDER BY at, id",
            (tenant,),
        ).fetchall()
    sent = trail_events(migrated_db, tenant)
    assert [e.data["activity_id"] for e in sent] == [row[0] for row in logged]
    assert all(e.producer == "forms" and e.tenant_id == tenant for e in sent)
    last = sent[-1].data
    assert last["module"] == "forms"
    assert (last["record_type"], last["record_id"]) == ("checklist", cid)
    assert last["reference"] == "Kitchen safety"
    assert "name" in last["summary"]
    assert last["user_id"]
    assert sent[-1].id == hashlib.md5(f"trail:{logged[-1][0]}".encode()).hexdigest()  # noqa: S324


def test_the_migration_sends_earlier_rows_once(empty_db, make_alembic_config):
    cfg = make_alembic_config(empty_db.admin_url)
    command.upgrade(cfg, "0004")
    tenant, row_id = new_id(), new_id()
    with empty_db.admin() as conn, conn.transaction():
        conn.execute(sql.SQL("SET LOCAL app.tenant_id = {}").format(sql.Literal(tenant)))
        conn.execute(
            "INSERT INTO forms.activity_log (id, tenant_id, user_id, action, entity_type,"
            " entity_id, before, after) VALUES (%s, %s, NULL, 'publish', 'checklist', %s,"
            " %s, %s)",
            (row_id, tenant, new_id(), Jsonb({"status": 1}), Jsonb({"status": 2, "code": "C-1"})),
        )
    command.upgrade(cfg, "head")
    with empty_db.admin() as conn:
        rows = conn.execute(
            "SELECT id, data FROM forms.outbox WHERE kind = 'activity.recorded'"
        ).fetchall()
        forced = conn.execute(
            "SELECT relname FROM pg_class WHERE relnamespace = 'forms'::regnamespace"
            " AND relname IN ('activity_log', 'outbox') AND relforcerowsecurity ORDER BY 1"
        ).fetchall()
    assert len(rows) == 1
    event = Event.model_validate(rows[0][1])
    assert (event.tenant_id, event.data["activity_id"], event.data["user_id"]) == (
        tenant,
        row_id,
        None,
    )
    assert (event.data["reference"], event.data["summary"]) == ("C-1", ["code", "status"])
    assert [r[0] for r in forced] == ["activity_log", "outbox"]  # row security is back on
    command.downgrade(cfg, "0004")
    command.upgrade(cfg, "head")  # the backfill again finds the rows already sent
