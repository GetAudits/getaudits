"""Outbox, relay and consumer between services (005 T1; plan A1 to A4; ADR-002 rule 2)."""

import json
from datetime import UTC, datetime

import psycopg
import pytest
from getaudits_shared import outbox
from getaudits_shared.consumer import create_consumer_app, handle_records
from getaudits_shared.db import tenant_transaction
from getaudits_shared.events import (
    ROUTES,
    SERVICES,
    Event,
    consumers_of,
    filter_policy,
    kinds_for,
)
from getaudits_shared.ids import new_id
from getaudits_shared.relay import HttpTransport, SnsTransport, relay_once
from psycopg import sql
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

pytestmark = pytest.mark.anyio

SCHEMA = "evt_test"
OWNER, APP = "evt_test_owner", "evt_test_app"
NOW = datetime(2027, 1, 11, 9, 0, tzinfo=UTC)


def _db_url(pg_url: str, name: str) -> str:
    base, _, _ = pg_url.rpartition("/")
    return f"{base}/{name}"


@pytest.fixture(scope="module")
def database(pg_url):
    name = "evt_" + new_id()[:12]
    with psycopg.connect(pg_url, autocommit=True) as conn:
        conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
        for role in (OWNER, APP):
            exists = conn.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (role,)).fetchone()
            if exists is None:
                conn.execute(
                    sql.SQL("CREATE ROLE {} NOLOGIN NOBYPASSRLS").format(sql.Identifier(role))
                )
    url = _db_url(pg_url, name)
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute(f"GRANT {OWNER} TO current_user")
        conn.execute(f"CREATE SCHEMA {SCHEMA} AUTHORIZATION {OWNER}")
        conn.execute(f"GRANT USAGE ON SCHEMA {SCHEMA} TO {APP}")
        with conn.transaction():
            for statement in outbox.upgrade_sql(SCHEMA, OWNER, APP):
                conn.execute(statement)
    yield url
    with psycopg.connect(url, autocommit=True) as conn, conn.transaction():
        for statement in outbox.downgrade_sql(SCHEMA, OWNER, APP):
            conn.execute(statement)
    with psycopg.connect(pg_url, autocommit=True) as conn:
        conn.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(name)))


def app_pool(url: str) -> AsyncConnectionPool:
    """A closed pool whose connections act as the app role, as the proxy user does in AWS."""

    async def as_app(conn):
        await conn.execute(f"SET ROLE {APP}")
        await conn.commit()

    return AsyncConnectionPool(
        url,
        min_size=1,
        max_size=2,
        open=False,
        configure=as_app,
        kwargs={"prepare_threshold": None, "row_factory": dict_row},
    )


@pytest.fixture
async def pool(database):
    p = app_pool(database)
    with psycopg.connect(database, autocommit=True) as admin:
        admin.execute(f"TRUNCATE {SCHEMA}.outbox, {SCHEMA}.inbox")
    await p.open()
    yield p
    await p.close()


def _event(kind: str = "audit.started", tenant: str | None = None) -> Event:
    return Event(
        id=new_id(),
        kind=kind,
        tenant_id=tenant or new_id(),
        at=NOW,
        producer="audits",
        data={"audit_id": new_id()},
    )


def test_routes_name_each_consumer():
    assert ROUTES["checklist.changed"] == ("audits",)
    assert set(kinds_for("schedules")) == {"audit.started", "audit.submitted", "audit.reopened"}
    assert filter_policy("audits") == {
        "kind": sorted(
            [
                "checklist.changed",
                "occurrence.link_refused",
                "approval.started",
                "approval.decided",
            ]
        )
    }


def test_006_kinds_are_known_before_their_consumers_exist():
    """006 T1 (plan A2): each kind is accepted now; its consumers join as their services land."""
    for kind in ("audit.archived", "occurrence.changed", "action.changed", "report.ready"):
        assert kind in ROUTES
        _event(kind)
    assert "audits" not in kinds_for("actions")


def test_the_platform_takes_the_audit_trail_feed():
    """009 T16 (plan A11): every module's activity log rows reach the platform's audit trail."""
    _event("activity.recorded")
    assert consumers_of("activity.recorded") == ("platform",)
    # 010 T9 (FR-010-02): and the AI switch, so `/me` hides Copilot while AI is off.
    assert kinds_for("platform") == ["activity.recorded", "ai.setting_changed"]
    assert consumers_of("ai.setting_changed") == ("platform",)
    assert "platform" in SERVICES


def test_media_takes_its_files_and_report_requests():
    """009 T10 (plan A2, A7, A8): the media consumer keeps the gallery and makes reports."""
    for kind in ("media.added", "media.removed", "media.report_requested"):
        _event(kind)
        assert consumers_of(kind) == ("media",)
    assert set(kinds_for("media")) == {"media.added", "media.removed", "media.report_requested"}
    assert "media" in SERVICES


def test_workflows_takes_submissions_and_the_audit_moves_that_end_them():
    """009 T6 (plan A2): a submitted audit or action starts an approval; reopening or archiving
    the audit, or the action leaving review, cancels a pending one."""
    assert "workflows" in SERVICES
    assert set(kinds_for("workflows")) == {
        "audit.submitted",
        "audit.reopened",
        "audit.archived",
        "action.changed",
    }


def test_approval_events_reach_the_records_notifications_and_analytics():
    """009 T4 (plan A2, A3): audits and actions hold and release the record, notifications tells
    approvers and submitters, analytics keeps pending audits out of scores."""
    for kind in ("approval.started", "approval.decided"):
        _event(kind)
        assert set(consumers_of(kind)) == {"audits", "actions", "notifications", "analytics"}


def test_actions_takes_the_audit_events():
    """006 T7 (plan A2): actions raises on failure and notes reopen and archive."""
    assert set(kinds_for("actions")) == {
        "audit.submitted",
        "audit.reopened",
        "audit.archived",
        "approval.started",
        "approval.decided",
    }
    assert "actions" in SERVICES


def test_reports_takes_the_audit_events_and_action_changes():
    """006 T18 (plan A2, A14): reports keeps copies and withdraws them on reopen and archive;
    T21: it also remakes its PDFs when report settings change."""
    assert set(kinds_for("reports")) == {
        "audit.submitted",
        "audit.reopened",
        "audit.archived",
        "action.changed",
        "report.settings_changed",
    }
    assert "reports" in SERVICES


async def test_http_transport_skips_kinds_with_no_consumer_yet(monkeypatch):
    # Every kind has a consumer since 006 T24; a kind without one is still published and dropped.
    monkeypatch.setitem(ROUTES, "report.ready", ())
    posts: list[tuple[str, str]] = []
    transport = HttpTransport({}, post=lambda url, body: posts.append((url, body)))
    await transport.send([_event("report.ready")])
    assert posts == []


def test_notifications_takes_reports_actions_occurrences_and_submits():
    """006 T24 (plan A2): distribution, system and custom notifications."""
    assert set(kinds_for("notifications")) == {
        "report.ready",
        "action.changed",
        "occurrence.changed",
        "audit.submitted",
        "approval.started",
        "approval.decided",
        "ai.allowance_warning",  # 010 T3
    }
    assert "notifications" in SERVICES


def test_unknown_kind_is_refused():
    with pytest.raises(ValueError, match="kind"):
        _event("audit.exploded")


async def test_enqueue_is_tenant_bound_and_relayed_in_order(pool):
    a, b = new_id(), new_id()
    async with tenant_transaction(pool, a) as cur:
        first = await outbox.enqueue(cur, SCHEMA, "audit.started", {"n": 1}, producer="audits")
        second = await outbox.enqueue(cur, SCHEMA, "audit.submitted", {"n": 2}, producer="audits")
    async with tenant_transaction(pool, b) as cur:
        await cur.execute("SELECT count(*) AS n FROM evt_test.outbox")
        assert (await cur.fetchone())["n"] == 0  # another tenant sees nothing
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            await cur.execute(
                "INSERT INTO evt_test.outbox (id, tenant_id, kind, data, created_at)"
                " VALUES (%s, %s, 'audit.started', '{}', now())",
                (new_id(), a),
            )

    sent: list[Event] = []

    class Fake:
        async def send(self, events):
            sent.extend(events)

    assert await relay_once(pool, SCHEMA, Fake()) == 2
    assert [e.id for e in sent] == [first, second]
    assert all(e.tenant_id == a for e in sent)
    assert await relay_once(pool, SCHEMA, Fake()) == 0  # marked sent


async def test_a_failed_send_leaves_events_pending(pool):
    async with tenant_transaction(pool, new_id()) as cur:
        await outbox.enqueue(cur, SCHEMA, "audit.started", {}, producer="audits")

    class Broken:
        async def send(self, events):
            raise RuntimeError("queue down")

    with pytest.raises(RuntimeError):
        await relay_once(pool, SCHEMA, Broken())

    class Fake:
        sent = 0

        async def send(self, events):
            Fake.sent += len(events)

    assert await relay_once(pool, SCHEMA, Fake()) == 1


async def test_sns_transport_publishes_each_event_with_its_kind():
    calls = []

    class Client:
        def publish(self, **kwargs):
            calls.append(kwargs)
            return {"MessageId": "x"}

    event = _event()
    await SnsTransport("arn:aws:sns:test-region:000000000000:events", client=Client()).send([event])
    assert calls[0]["TopicArn"].endswith(":events")
    assert calls[0]["MessageAttributes"]["kind"] == {
        "DataType": "String",
        "StringValue": "audit.started",
    }
    assert Event.model_validate_json(calls[0]["Message"]) == event


async def test_http_transport_posts_sqs_shaped_batches_per_consumer():
    posts = []

    def post(url, body):
        posts.append((url, json.loads(body)))

    started, published = _event("audit.started"), _event("checklist.changed")
    transport = HttpTransport(
        {
            "schedules": "http://127.0.0.1:8714/events",
            "audits": "http://127.0.0.1:8715/events",
            "analytics": "http://127.0.0.1:8719/events",
        },
        post=post,
    )
    await transport.send([started, published])
    by_url = dict(posts)
    # 007 T8: a started audit also goes to analytics, in its own batch.
    assert by_url["http://127.0.0.1:8719/events"]["Records"][0]["messageId"] == started.id
    assert by_url["http://127.0.0.1:8714/events"]["Records"][0]["messageId"] == started.id
    record = by_url["http://127.0.0.1:8715/events"]["Records"][0]
    assert Event.model_validate_json(record["body"]) == published


async def test_consumer_applies_each_event_once(pool):
    seen: list[str] = []

    async def handler(cur, event):
        seen.append(event.id)

    event = _event("audit.started")
    record = {"messageId": "m1", "body": event.model_dump_json()}
    handlers = {"audit.started": handler}
    assert await handle_records(pool, SCHEMA, handlers, [record]) == []
    assert await handle_records(pool, SCHEMA, handlers, [record]) == []  # redelivered
    assert seen == [event.id]


async def test_consumer_reports_failures_and_rolls_back(pool):
    async def broken(cur, event):
        raise RuntimeError("bad")

    good_seen: list[str] = []

    async def fine(cur, event):
        good_seen.append(event.id)

    bad, good = _event("audit.started"), _event("audit.submitted")
    records = [
        {"messageId": "bad", "body": bad.model_dump_json()},
        {"messageId": "junk", "body": "not json"},
        {"messageId": "good", "body": good.model_dump_json()},
    ]
    failed = await handle_records(
        pool, SCHEMA, {"audit.started": broken, "audit.submitted": fine}, records
    )
    assert failed == ["bad", "junk"]
    assert good_seen == [good.id]
    async with tenant_transaction(pool, bad.tenant_id) as cur:
        await cur.execute("SELECT count(*) AS n FROM evt_test.inbox")
        assert (await cur.fetchone())["n"] == 0  # retried later, not marked done


async def test_consumer_reads_sns_envelopes_and_ignores_other_kinds(pool):
    seen: list[str] = []

    async def handler(cur, event):
        seen.append(event.kind)

    event = _event("audit.reopened")
    envelope = {"Type": "Notification", "Message": event.model_dump_json()}
    other = _event("checklist.changed")
    records = [
        {"messageId": "a", "body": json.dumps(envelope)},
        {"messageId": "b", "body": other.model_dump_json()},
    ]
    assert await handle_records(pool, SCHEMA, {"audit.reopened": handler}, records) == []
    assert seen == ["audit.reopened"]


def test_consumer_app_answers_partial_batch_failures(database):
    import asyncio

    from fastapi.testclient import TestClient

    async def handler(cur, event):
        raise RuntimeError("no")

    app = create_consumer_app(
        SCHEMA,
        {"audit.started": handler},
        database_url=database,
        pool_factory=app_pool,
        open_timeout=5,
    )
    event = _event("audit.started")
    body = {"Records": [{"messageId": "m", "body": event.model_dump_json()}]}
    with TestClient(app, backend_options={"loop_factory": asyncio.SelectorEventLoop}) as client:
        assert client.get("/health").json() == {"status": "ok"}
        answer = client.post("/events", json=body)
    assert answer.status_code == 200
    assert answer.json() == {"batchItemFailures": [{"itemIdentifier": "m"}]}
