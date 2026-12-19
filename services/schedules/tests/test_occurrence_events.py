"""`occurrence.changed` for notifications (006 T3; FR-006-34; plan A2, A13).

A skip sends one event from the skip route. A missed occurrence (window and late period over)
sends one event from the timed sweeper, once, and only if it became missed in the last 24 hours,
so a first run after an outage or a deploy does not flood people with old news.
"""

import asyncio
import uuid
from datetime import timedelta

from fastapi.testclient import TestClient
from getaudits_schedules.access import SKIP
from getaudits_schedules.missed_app import create_missed_app

from .conftest import NOW
from .test_occurrence_actions import act, daily, without
from .test_schedules_api import _mark, occurrences

LOOP = {"loop_factory": asyncio.SelectorEventLoop}


def changed(db_rows, tenant) -> list[dict]:
    rows = db_rows(
        tenant,
        "SELECT data FROM schedules.outbox WHERE kind = 'occurrence.changed'"
        " ORDER BY created_at, id",
    )
    return [r["data"] for r in rows]


def test_a_skip_sends_one_event_with_what_notifications_need(api, tenant, db_rows):
    occ = occurrences(db_rows, tenant, daily(api, tenant)["id"])[0]
    no_skip = api.as_user(tenant, actions=without(SKIP))
    assert act(api, no_skip, occ["id"], "skip", {"reason": "Closed for works"}).status_code == 403
    assert changed(db_rows, tenant) == []
    done = act(api, api.as_user(tenant), occ["id"], "skip", {"reason": "Closed for works"})
    assert done.status_code == 200, done.text
    [event] = changed(db_rows, tenant)
    assert event["kind"] == "occurrence.changed"
    assert event["producer"] == "schedules"
    data = event["data"]
    assert data["reason"] == "skipped"
    assert data["occurrence_id"] == occ["id"]
    assert data["skip_reason"] == "Closed for works"
    assert data["by_user_name"] == "Ada Lovelace"
    for key in (
        "schedule_id",
        "location_id",
        "location_name",
        "company_id",
        "checklist_id",
        "checklist_name",
        "assignee_ids",
        "starts_at",
        "ends_at",
        "time_zone",
    ):
        assert key in data, key
    assert act(api, api.as_user(tenant), occ["id"], "skip", {"reason": "Again"}).status_code == 409
    assert len(changed(db_rows, tenant)) == 1


def _run(migrated_db, now):
    app = create_missed_app(database_url=migrated_db.app_url, clock=lambda: now, open_timeout=5)
    with TestClient(app, backend_options=LOOP) as client:
        res = client.post("/events", json={"source": "aws.scheduler"})
    assert res.status_code == 200, res.text
    return res.json()


def test_each_missed_occurrence_is_sent_once(api, migrated_db, db_rows):
    tenant = uuid.uuid4().hex
    rows = occurrences(db_rows, tenant, daily(api, tenant)["id"])
    just_missed, long_ago, started, skipped, future = (r["id"] for r in rows[:5])
    _mark(
        db_rows,
        tenant,
        just_missed,
        starts_at=NOW - timedelta(hours=3),
        ends_at=NOW - timedelta(hours=2),
    )
    _mark(
        db_rows,
        tenant,
        long_ago,
        starts_at=NOW - timedelta(days=3, hours=1),
        ends_at=NOW - timedelta(days=3),
    )
    _mark(
        db_rows,
        tenant,
        started,
        starts_at=NOW - timedelta(hours=3),
        ends_at=NOW - timedelta(hours=2),
        status=2,
    )
    _mark(
        db_rows,
        tenant,
        skipped,
        starts_at=NOW - timedelta(hours=3),
        ends_at=NOW - timedelta(hours=2),
        status=4,
    )
    first = _run(migrated_db, NOW)
    assert first["failed"] == 0
    events = changed(db_rows, tenant)
    assert [e["data"]["occurrence_id"] for e in events] == [just_missed]
    assert events[0]["data"]["reason"] == "missed"
    assert future not in [e["data"]["occurrence_id"] for e in events]
    _run(migrated_db, NOW + timedelta(minutes=15))
    assert len(changed(db_rows, tenant)) == 1, "sent once"


def test_a_tenant_with_nothing_missed_is_not_visited(api, migrated_db, db_rows):
    quiet = uuid.uuid4().hex
    daily(api, quiet)
    before = _run(migrated_db, NOW)
    assert changed(db_rows, quiet) == []
    assert before["status"] == "ok"


def test_the_job_role_reads_only_the_columns_it_needs(migrated_db):
    import psycopg
    import pytest

    with migrated_db.admin() as conn:
        conn.execute("BEGIN")
        conn.execute("SET LOCAL ROLE schedules_job")
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute("SELECT location_name FROM schedules.occurrences")
        conn.execute("ROLLBACK")
