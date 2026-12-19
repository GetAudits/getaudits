"""Timed sweeper app (006 T1; plan A13)."""

import asyncio
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from getaudits_shared.ids import new_id
from getaudits_shared.sweeper import create_sweeper_app

NOW = datetime(2027, 1, 11, 9, 0, tzinfo=UTC)
LOOP = {"loop_factory": asyncio.SelectorEventLoop}  # psycopg async needs it on Windows


def _app(pg_url, tenant_ids, sweep):
    async def tenants(cur, now):
        assert now == NOW
        return tenant_ids

    return create_sweeper_app(
        "test", tenants, sweep, database_url=pg_url, clock=lambda: NOW, open_timeout=5
    )


def test_each_tenant_is_swept_in_its_own_transaction(pg_url):
    a, b = new_id(), new_id()
    seen = []

    async def sweep(cur, now):
        await cur.execute("SELECT current_setting('app.tenant_id') AS t")
        seen.append((await cur.fetchone())["t"])
        return 2

    with TestClient(_app(pg_url, [a, b], sweep), backend_options=LOOP) as client:
        answer = client.post("/events", json={"source": "aws.events"})
    assert answer.status_code == 200
    assert answer.json() == {"status": "ok", "tenants": 2, "items": 4, "failed": 0}
    assert seen == [a, b]


def test_one_tenant_failing_does_not_stop_the_others_but_fails_the_run(pg_url):
    a, b = new_id(), new_id()
    done = []

    async def sweep(cur, now):
        await cur.execute("SELECT current_setting('app.tenant_id') AS t")
        tenant = (await cur.fetchone())["t"]
        if tenant == a:
            raise RuntimeError("boom")
        done.append(tenant)
        return 1

    with TestClient(_app(pg_url, [a, b], sweep), backend_options=LOOP) as client:
        answer = client.post("/events", json={})
    assert answer.status_code == 500
    assert answer.json()["failed"] == 1
    assert done == [b]


@pytest.mark.parametrize("bad", ["not-an-id", "x' OR 1=1"])
def test_a_bad_tenant_id_is_a_failure_not_an_injection(pg_url, bad):
    async def sweep(cur, now):
        return 1

    with TestClient(_app(pg_url, [bad], sweep), backend_options=LOOP) as client:
        answer = client.post("/events", json={})
    assert answer.status_code == 500
    assert answer.json()["failed"] == 1
