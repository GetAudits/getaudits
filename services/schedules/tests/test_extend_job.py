"""The daily extension job across tenants (004 T15; plan A1, AWS resources).

Row-level security keeps the app role inside one tenant, so the job learns which tenants have
schedules due through `schedules.tenants_to_extend(until)`: a function that returns tenant ids
only. The job then extends each tenant inside that tenant's own transaction.
"""

import asyncio
import uuid
from datetime import date, timedelta

import psycopg
import pytest
from fastapi.testclient import TestClient
from getaudits_schedules.extend_app import create_extend_app, tenants_due

from .conftest import NOW
from .test_occurrence_actions import daily
from .test_schedules_api import occurrences

LATER = NOW + timedelta(days=10)


def _due(migrated_db, until: date) -> list[str]:
    from getaudits_shared.db import make_pool

    async def main():
        pool = make_pool(conninfo=migrated_db.app_url, min_size=1, max_size=1)
        await pool.open()
        try:
            return await tenants_due(pool, until)
        finally:
            await pool.close()

    return asyncio.run(main(), loop_factory=asyncio.SelectorEventLoop)


def test_lists_only_tenants_with_active_schedules_short_of_the_horizon(api, migrated_db):
    one, two, idle = (uuid.uuid4().hex for _ in range(3))
    daily(api, one)
    daily(api, two)
    archived = daily(api, idle)
    api.client.post(f"/api/schedules/schedules/{archived['id']}/archive", headers=api.as_user(idle))
    due = _due(migrated_db, date(2027, 4, 16))
    assert {one, two} <= set(due)
    assert idle not in due
    assert due == sorted(due)
    assert one not in _due(migrated_db, date(2027, 4, 6)), "already extended that far"


def test_the_app_role_still_sees_no_rows_without_a_tenant(api, migrated_db):
    daily(api, uuid.uuid4().hex)
    with migrated_db.app() as conn:
        assert conn.execute("SELECT count(*) FROM schedules.schedules").fetchone()[0] == 0
        assert conn.execute("SELECT count(*) FROM schedules.occurrences").fetchone()[0] == 0


def test_the_job_role_cannot_be_assumed_or_read_whole_rows(migrated_db):
    with migrated_db.app() as conn, pytest.raises(psycopg.errors.InsufficientPrivilege):
        conn.execute("SET ROLE schedules_job")
    with migrated_db.admin() as conn:
        row = conn.execute(
            "SELECT rolcanlogin, rolbypassrls FROM pg_roles WHERE rolname = 'schedules_job'"
        ).fetchone()
        assert row == (False, False)
        conn.execute("BEGIN")
        conn.execute("SET LOCAL ROLE schedules_job")
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute("SELECT title FROM schedules.schedules")
        conn.execute("ROLLBACK")


def test_the_event_extends_every_due_tenant(api, migrated_db, db_rows):
    one, two = uuid.uuid4().hex, uuid.uuid4().hex
    first, second = daily(api, one), daily(api, two)
    app = create_extend_app(database_url=migrated_db.app_url, clock=lambda: LATER)
    with TestClient(app, backend_options={"loop_factory": asyncio.SelectorEventLoop}) as client:
        assert client.get("/health").json() == {"status": "ok"}
        res = client.post("/events", json={"source": "aws.scheduler"})
        assert res.status_code == 200, res.text
        body = res.json()
        assert body["status"] == "ok"
        assert body["tenants"] >= 2
        assert body["schedules"] >= 2
        for tenant, created in ((one, first), (two, second)):
            rows = occurrences(db_rows, tenant, created["id"])
            assert max(r["slot_date"] for r in rows) == date(2027, 4, 16)
        again = client.post("/events", json={})
        assert again.json()["schedules"] == 0


def test_a_failure_answers_500_without_connection_details(migrated_db):
    broken = migrated_db.app_url.replace("schedules_app:", "schedules_app:wrong-", 1)
    app = create_extend_app(database_url=broken, clock=lambda: LATER, open_timeout=2)
    with TestClient(app, backend_options={"loop_factory": asyncio.SelectorEventLoop}) as client:
        res = client.post("/events", json={})
    assert res.status_code == 500
    assert res.json() == {"status": "failed", "error": "extension failed; see the function log"}
