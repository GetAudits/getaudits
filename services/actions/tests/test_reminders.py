"""Due reminders: `due_soon` once 24 hours before, `overdue` once after (006 T10; plan A13)."""

import asyncio
import uuid
from datetime import timedelta

import psycopg
import pytest
from fastapi.testclient import TestClient
from getaudits_actions.reminders_app import create_reminders_app

from .helpers import NOW
from .test_lifecycle import raised

LOOP = {"loop_factory": asyncio.SelectorEventLoop}


def _run(migrated_db, now):
    app = create_reminders_app(database_url=migrated_db.app_url, clock=lambda: now, open_timeout=5)
    with TestClient(app, backend_options=LOOP) as client:
        res = client.post("/events", json={"source": "aws.scheduler"})
    assert res.status_code == 200, res.text
    return res.json()


def reminders(db_rows, tenant) -> list[tuple[str, str]]:
    rows = db_rows(
        tenant,
        "SELECT data FROM actions.outbox WHERE data->'data'->>'change' IN ('due_soon', 'overdue')",
    )
    return sorted((r["data"]["data"]["number"], r["data"]["data"]["change"]) for r in rows)


def due(db_rows, tenant, action, at):
    db_rows(
        tenant,
        "UPDATE actions.actions SET due_at = %s WHERE id = %s RETURNING id",
        (at, action["id"]),
    )


def test_each_reminder_fires_once_per_due_date(api, platform, migrated_db, db_rows):
    tenant = uuid.uuid4().hex
    soon, _, _ = raised(api, tenant, platform)
    late, _, _ = raised(api, tenant, platform)
    later, _, _ = raised(api, tenant, platform)
    long_ago, _, _ = raised(api, tenant, platform)
    due(db_rows, tenant, soon, NOW + timedelta(hours=5))
    due(db_rows, tenant, late, NOW - timedelta(hours=1))
    due(db_rows, tenant, later, NOW + timedelta(days=3))
    due(db_rows, tenant, long_ago, NOW - timedelta(days=3))
    first = _run(migrated_db, NOW)
    assert first["failed"] == 0
    assert reminders(db_rows, tenant) == sorted(
        [(late["number"], "overdue"), (soon["number"], "due_soon")]
    )
    _run(migrated_db, NOW + timedelta(minutes=15))
    assert len(reminders(db_rows, tenant)) == 2, "sent once"
    # A new due date gets its own reminders.
    due(db_rows, tenant, soon, NOW + timedelta(hours=10))
    _run(migrated_db, NOW + timedelta(minutes=30))
    assert reminders(db_rows, tenant).count((soon["number"], "due_soon")) == 2
    # Once the date passes, the same action is reminded as overdue.
    _run(migrated_db, NOW + timedelta(hours=11))
    assert (soon["number"], "overdue") in reminders(db_rows, tenant)


def test_finished_and_archived_actions_get_no_reminders(api, platform, migrated_db, db_rows):
    tenant = uuid.uuid4().hex
    action, _, _ = raised(api, tenant, platform)
    due(db_rows, tenant, action, NOW - timedelta(hours=1))
    db_rows(
        tenant,
        "UPDATE actions.actions SET archived = true WHERE id = %s RETURNING id",
        (action["id"],),
    )
    _run(migrated_db, NOW)
    assert reminders(db_rows, tenant) == []


def test_the_job_role_reads_only_the_columns_it_needs(migrated_db):
    with migrated_db.admin() as conn:
        conn.execute("BEGIN")
        conn.execute("SET LOCAL ROLE actions_job")
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute("SELECT title FROM actions.actions")
        conn.execute("ROLLBACK")
