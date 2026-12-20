"""Actions for analytics (007 T4; FR-007-36; plan A3, A14, A16; AC-007-04)."""

import asyncio

import pytest
from fastapi.testclient import TestClient
from getaudits_actions.access import EDIT, OTHERS, VIEW
from getaudits_actions.internal_app import create_actions_internal_app

from .test_lifecycle import ACTIONS, post, raised

MANAGER = (VIEW, EDIT, OTHERS)


@pytest.fixture(scope="module")
def internal(migrated_db):
    app = create_actions_internal_app(database_url=migrated_db.app_url, open_timeout=5)
    loop = {"loop_factory": asyncio.SelectorEventLoop}
    with TestClient(app, backend_options=loop, raise_server_exceptions=False) as client:
        yield client


def events(db_rows, tenant, action_id, change):
    return [
        r["data"]["data"]
        for r in db_rows(
            tenant,
            "SELECT data FROM actions.outbox"
            " WHERE data->'data'->>'action_id' = %s AND data->'data'->>'change' = %s",
            (action_id, change),
        )
    ]


def test_action_changed_carries_raised_closed_and_pending_due(api, tenant, platform, db_rows):
    """A3: raised_at, closed_at (null while open) and pending_due_at (null without a request)."""
    action, _, _ = raised(api, tenant, platform)
    (data,) = events(db_rows, tenant, action["id"], "raised")
    assert data["raised_at"].startswith("20")
    assert data["closed_at"] is None
    assert data["pending_due_at"] is None


def test_remind_sends_a_reminder_once_an_hour(api, tenant, platform, db_rows):
    """A14: a reminder event and activity entry; a second within the hour is 429."""
    action, _, _ = raised(api, tenant, platform)
    manager = api.as_user(tenant, MANAGER, user_id="7" * 32, name="Max Manager")
    r = post(api, f"{action['id']}/remind", manager)
    assert r.status_code == 204, r.text
    (data,) = events(db_rows, tenant, action["id"], "reminder")
    assert data["user_name"] == "Max Manager"
    assert [a["user_id"] for a in data["assignees"]]
    r = post(api, f"{action['id']}/remind", manager)
    assert r.status_code == 429
    assert r.json()["error"]["code"] == "reminder_too_soon"
    db_rows(
        tenant,
        "UPDATE actions.actions SET last_reminded_at = last_reminded_at - interval '61 minutes'"
        " WHERE id = %s",
        (action["id"],),
    )
    assert post(api, f"{action['id']}/remind", manager).status_code == 204
    logged = db_rows(
        tenant,
        "SELECT action FROM actions.activity_log WHERE entity_id = %s AND action = 'remind'",
        (action["id"],),
    )
    assert len(logged) == 2


def test_remind_needs_edit_and_an_open_action(api, tenant, platform):
    action, _, _ = raised(api, tenant, platform)
    viewer = api.as_user(tenant, (VIEW, OTHERS), user_id="6" * 32, name="Vi Viewer")
    assert post(api, f"{action['id']}/remind", viewer).status_code == 403
    other = api.as_user("f" * 32, MANAGER, user_id="7" * 32, name="Max Manager")
    assert post(api, f"{action['id']}/remind", other).status_code == 404
    admin = api.as_user(tenant)
    assert post(api, f"{action['id']}/archive", admin).status_code == 200
    manager = api.as_user(tenant, MANAGER, user_id="7" * 32, name="Max Manager")
    assert post(api, f"{action['id']}/remind", manager).status_code == 409


def snapshot(internal, tenant, **args):
    return internal.post(
        "/invoke", json={"op": "snapshot", "tenant_id": tenant, "args": args}
    ).json()


def test_snapshot_enqueues_one_event_per_action_in_pages(api, tenant, platform, db_rows, internal):
    """A16: change `snapshot` for every action, paged by id; other tenants untouched."""
    first, _, _ = raised(api, tenant, platform)
    r = api.client.post(
        ACTIONS,
        json={
            "source": "ad_hoc",
            "locationId": first["locationId"],
            "title": "Paint the wall",
        },
        headers=api.as_user(tenant),
    )
    assert r.status_code == 201, r.text
    ids = sorted([first["id"], r.json()["id"]])
    page = snapshot(internal, tenant, limit=1)
    assert page == {"ok": True, "result": {"count": 1, "next": ids[0]}}
    page = snapshot(internal, tenant, after=ids[0], limit=500)
    assert page["result"] == {"count": 1, "next": None}
    for action_id in ids:
        assert len(events(db_rows, tenant, action_id, "snapshot")) == 1
    assert snapshot(internal, "e" * 32)["result"] == {"count": 0, "next": None}
    assert snapshot(internal, tenant, limit=0)["error"]["code"] == "invalid_request"
