"""Checklist state events for the audits service (005 T2; FR-005-30; plan A6)."""

import asyncio
import base64
import gzip
import json

from getaudits_forms.app import API_PREFIX
from getaudits_shared.checklist import Content
from getaudits_shared.db import make_pool
from getaudits_shared.events import Event

from tests_forms_helpers import create, publish_ready  # type: ignore[import-not-found]

URL = f"{API_PREFIX}/checklists"


def events(db, tenant) -> list[Event]:
    with db.admin() as conn:
        rows = conn.execute(
            "SELECT data FROM forms.outbox WHERE tenant_id = %s ORDER BY created_at, id",
            (tenant,),
        ).fetchall()
    return [Event.model_validate(row[0]) for row in rows]


def content_of(event: Event) -> Content:
    raw = gzip.decompress(base64.b64decode(event.data["version"]["content_gz"]))
    return Content.model_validate(json.loads(raw))


def test_publish_sends_the_state_and_the_version(api, migrated_db, tenant):
    cid, version = publish_ready(api, tenant, "Fire safety")
    [event] = events(migrated_db, tenant)
    assert event.kind == "checklist.changed"
    assert event.producer == "forms"
    assert event.tenant_id == tenant
    data = event.data
    assert data["checklist_id"] == cid
    assert data["name"] == "Fire safety"
    assert data["status"] == "active"
    assert data["in_use"] is True
    assert data["version"]["number"] == 1
    assert data["version"]["max_score"] == 1
    assert data["version"]["id"] == version
    assert len(list(content_of(event).pages)) == 1


def test_a_draft_alone_sends_nothing(api, migrated_db, tenant):
    create(api, tenant, "Only a draft")
    assert events(migrated_db, tenant) == []


def test_rename_unpublish_archive_and_restore_send_the_new_state(api, migrated_db, tenant):
    cid, _ = publish_ready(api, tenant, "Opening checks")
    h = api.as_user(tenant)
    r = api.client.put(f"{URL}/{cid}", json={"name": "Opening rounds"}, headers=h)
    assert r.status_code == 200, r.text
    assert api.client.post(f"{URL}/{cid}/unpublish", headers=h).status_code == 200
    assert api.client.post(f"{URL}/{cid}/archive", headers=h).status_code == 200
    assert api.client.post(f"{URL}/{cid}/restore", headers=h).status_code == 200
    states = [(e.data["name"], e.data["in_use"], e.data["status"]) for e in events(migrated_db, tenant)]
    assert states[1:] == [
        ("Opening rounds", True, "active"),
        ("Opening rounds", False, "active"),
        ("Opening rounds", False, "archived"),
        ("Opening rounds", False, "active"),
    ]


def test_a_refused_change_sends_nothing(api, migrated_db, tenant):
    cid, _ = publish_ready(api, tenant, "Refused")
    h = api.as_user(tenant)
    assert api.client.post(f"{URL}/{cid}/publish", json={}, headers=h).status_code == 409
    assert len(events(migrated_db, tenant)) == 1


def test_bulk_archive_sends_one_event_per_checklist(api, migrated_db, tenant):
    a, _ = publish_ready(api, tenant, "Bulk one")
    b, _ = publish_ready(api, tenant, "Bulk two")
    r = api.client.post(
        f"{API_PREFIX}/checklists/bulk",
        json={"action": "archive", "ids": [a, b]},
        headers=api.as_user(tenant),
    )
    assert r.status_code == 200, r.text
    archived = [e.data["checklist_id"] for e in events(migrated_db, tenant) if e.data["status"] == "archived"]
    assert sorted(archived) == sorted([a, b])


def test_republish_sends_every_checklist_once_more(api, migrated_db, tenant):
    from getaudits_forms.republish import republish_tenant

    publish_ready(api, tenant, "Backfill one")
    publish_ready(api, tenant, "Backfill two")
    before = len(events(migrated_db, tenant))

    async def run() -> int:
        pool = make_pool(conninfo=migrated_db.app_url, min_size=1, max_size=1)
        await pool.open()
        try:
            return await republish_tenant(pool, tenant)
        finally:
            await pool.close()

    sent = asyncio.run(run(), loop_factory=asyncio.SelectorEventLoop)
    assert sent == 2
    assert len(events(migrated_db, tenant)) == before + 2


def test_another_tenant_never_sees_the_outbox(api, migrated_db, tenant):
    publish_ready(api, tenant, "Private")
    other = "f" * 32
    with migrated_db.app() as conn:
        conn.execute("BEGIN")
        conn.execute(f"SET LOCAL app.tenant_id = '{other}'")
        assert conn.execute("SELECT count(*) FROM forms.outbox").fetchone()[0] == 0
