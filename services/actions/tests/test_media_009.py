"""Action evidence for the media gallery (009 T7; plan A2, A7; FR-009-13).

A stored file sends `media.added`; each change of the action sends its files again with the new
status; removing a file or archiving the action sends `media.removed`; notes never go. The
internal function gives the media service short links (`media_link`) and replays existing files
(`media_snapshot`, the backfill).
"""

import asyncio

import pytest
from fastapi.testclient import TestClient
from getaudits_actions.access import ARCHIVE, OTHERS, VIEW
from getaudits_actions.internal_app import create_actions_internal_app
from getaudits_actions.media import STATUS
from getaudits_actions.raising import STATUS_NAMES
from getaudits_shared.blobs import LocalBlobStore

from .test_evidence import PNG, add, stored
from .test_lifecycle import post, raised, worker


@pytest.fixture(scope="module")
def internal(migrated_db, tmp_path_factory):
    store = LocalBlobStore(tmp_path_factory.mktemp("media"), b"media-secret", prefix="/api/actions")
    app = create_actions_internal_app(
        database_url=migrated_db.app_url, blob_store=store, open_timeout=5
    )
    loop = {"loop_factory": asyncio.SelectorEventLoop}
    with TestClient(app, backend_options=loop, raise_server_exceptions=False) as client:
        yield client


def invoke(internal, tenant, op, args):
    return internal.post("/invoke", json={"op": op, "tenant_id": tenant, "args": args}).json()


def media(db_rows, tenant, kind):
    rows = db_rows(tenant, "SELECT kind, data FROM actions.outbox ORDER BY created_at, id")
    return [r["data"]["data"] for r in rows if r["kind"] == kind]


def test_the_status_names_match_the_actions_ones():
    assert STATUS == STATUS_NAMES


def test_a_stored_file_goes_to_the_gallery_and_follows_the_action(api, tenant, platform, db_rows):
    action, place, person = raised(api, tenant, platform)
    h = worker(api, tenant, person)
    r = add(
        api, action, h, kind="note", note="Gate checked", fileName=None, contentType=None, size=None
    )
    assert r.status_code == 201, r.text
    photo = stored(api, action, h)
    [item] = media(db_rows, tenant, "media.added")
    assert item["source"] == "action"
    assert item["owner"] == "actions"
    assert item["record_id"] == action["id"]
    assert item["file_id"] == photo["id"]
    assert (item["kind"], item["content_type"], item["size"]) == ("photo", "image/png", len(PNG))
    assert item["captured_by"] == person
    assert item["captured_by_name"] == "Bea Brown"
    assert item["action_status"] == "open"
    assert item["location_id"] == place["location_id"]
    assert item["record_title"].endswith("Fix the gate")
    assert item["failed"] is False

    # Starting the action sends its file again with the new status.
    assert post(api, f"{action['id']}/start", h).status_code == 200
    assert media(db_rows, tenant, "media.added")[-1]["action_status"] == "in_progress"

    # A removed file leaves the gallery; notes never went.
    r = api.client.post(f"/api/actions/evidence/{photo['id']}/remove", json={}, headers=h)
    assert r.status_code == 200, r.text
    [gone] = media(db_rows, tenant, "media.removed")
    assert (gone["record_id"], gone["file_id"]) == (action["id"], photo["id"])


def test_archive_removes_the_files_and_restore_adds_them(api, tenant, platform, db_rows):
    """FR-009-13: archived actions leave the gallery while archived."""
    action, _, person = raised(api, tenant, platform)
    photo = stored(api, action, worker(api, tenant, person))
    admin = api.as_user(tenant, (VIEW, OTHERS, ARCHIVE))
    assert (
        post(api, f"{action['id']}/archive", admin, {"reason": "Raised twice"}).status_code == 200
    )
    assert [e["file_id"] for e in media(db_rows, tenant, "media.removed")] == [photo["id"]]
    assert post(api, f"{action['id']}/restore", admin).status_code == 200
    assert media(db_rows, tenant, "media.added")[-1]["file_id"] == photo["id"]


def test_media_link_and_snapshot(api, tenant, platform, db_rows, internal):
    first, _, person = raised(api, tenant, platform)
    second, _, other = raised(api, tenant, platform, assignee_name="Cal Cole")
    files = [
        stored(api, first, worker(api, tenant, person))["id"],
        stored(api, second, worker(api, tenant, other))["id"],
    ]
    link = invoke(internal, tenant, "media_link", {"file_id": files[0]})
    assert link["ok"] is True, link
    assert link["result"]["url"].startswith("/api/actions/local-files/")
    assert invoke(internal, "e" * 32, "media_link", {"file_id": files[0]})["error"]["code"] == (
        "not_found"
    )

    before = len(media(db_rows, tenant, "media.added"))
    page = invoke(internal, tenant, "media_snapshot", {"after": None, "limit": 1})
    assert page["ok"] is True, page
    assert (page["result"]["count"], page["result"]["next"] is not None) == (1, True)
    rest = invoke(internal, tenant, "media_snapshot", {"after": page["result"]["next"]})
    assert (rest["result"]["count"], rest["result"]["next"]) == (1, None)
    replayed = [e["file_id"] for e in media(db_rows, tenant, "media.added")[before:]]
    assert sorted(replayed) == sorted(files)
    assert invoke(internal, tenant, "media_snapshot", {"limit": 101})["error"]["code"] == (
        "invalid_request"
    )

    admin = api.as_user(tenant, (VIEW, OTHERS, ARCHIVE))
    assert post(api, f"{first['id']}/archive", admin, {"reason": "Done twice"}).status_code == 200
    assert invoke(internal, tenant, "media_link", {"file_id": files[0]})["error"]["code"] == (
        "not_found"
    )
