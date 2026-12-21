"""Media reports: ask, make, list, download, expiry (009 T9; FR-009-12; AC-009-05, 10)."""

from datetime import timedelta

import pytest
from getaudits_shared.events import Event
from getaudits_shared.ids import new_id

from .conftest import NOW
from .test_gallery import COMPANY, OTHER_COMPANY, action_file, audit_file, removed, send

OTHER_USER = "2" * 32


@pytest.fixture
def tenant():
    return new_id()


def ask(stack, tenant, item_ids, headers=None, **body):
    return stack["api"].client.post(
        "/api/media/reports",
        json={"title": "Fire doors", "itemIds": item_ids, **body},
        headers=headers or stack["api"].as_user(tenant),
    )


def outbox_rows(migrated_db, tenant) -> list[dict]:
    """Unsent `media.report_requested` events, read as the relay would (not the app role)."""
    with migrated_db.admin() as conn:
        rows = conn.execute(
            "SELECT id, data FROM media.outbox WHERE tenant_id = %s"
            " AND kind = 'media.report_requested' AND sent_at IS NULL ORDER BY created_at",
            (tenant,),
        ).fetchall()
    return [{"id": r[0], "data": r[1]} for r in rows]


def make_queued(stack, tenant, migrated_db) -> None:
    """Hand the queued events to the consumer, as the relay and the queue would."""
    for row in outbox_rows(migrated_db, tenant):
        event = Event.model_validate(row["data"])
        res = stack["consumer"].post(
            "/events", json={"Records": [{"messageId": row["id"], "body": event.model_dump_json()}]}
        )
        assert res.json() == {"batchItemFailures": []}
        with migrated_db.admin() as conn:
            conn.execute("UPDATE media.outbox SET sent_at = now() WHERE id = %s", (row["id"],))


def get(stack, tenant, path, headers=None):
    return stack["api"].client.get(path, headers=headers or stack["api"].as_user(tenant))


def test_three_items_make_a_pdf_with_a_cover_and_three_pages(
    migrated_db, stack, tenant, db_rows, owners, files, fetch
):
    """AC-009-05."""
    photo = audit_file(file_name="door.png")
    video = audit_file(kind="video", content_type="video/mp4", file_name="walk.mp4")
    evidence = action_file(file_name="invoice.pdf")
    for data in (photo, video, evidence):
        send(stack, tenant, "media.added", data)
    owners.files[("audits", photo["file_id"])] = "https://files.example/door.png"
    chosen = [photo["file_id"], video["file_id"], evidence["file_id"]]
    res = ask(
        stack,
        tenant,
        chosen,
        filters=[
            {"label": "Location", "value": "Leeds kitchen"},
            {"label": "Failed", "value": "Yes"},
        ],
    )
    assert res.status_code == 202, res.text
    report = res.json()
    assert report["status"] == "queued"
    assert report["itemCount"] == 3
    assert report["expiresAt"].startswith((NOW + timedelta(days=30)).date().isoformat())
    log = db_rows(
        tenant,
        "SELECT action, entity_type, user_name FROM media.activity_log WHERE entity_id = %s",
        (report["id"],),
    )
    assert log == [{"action": "create", "entity_type": "media_report", "user_name": "Ada Lovelace"}]

    make_queued(stack, tenant, migrated_db)
    ready = get(stack, tenant, f"/api/media/reports/{report['id']}").json()
    assert ready["status"] == "ready"
    assert ready["pages"] == 4  # the cover and one page per item
    assert ready["itemCount"] == 3
    assert "https://files.example/door.png" in fetch.urls

    listed = get(stack, tenant, "/api/media/reports").json()
    assert [r["id"] for r in listed["items"]] == [report["id"]]
    link = get(stack, tenant, f"/api/media/reports/{report['id']}/link").json()
    assert link["expiresIn"] == 300
    # On this machine the link is served by the media app itself (found by the e2e run).
    served = stack["api"].client.get(link["url"])
    assert served.status_code == 200 and served.content.startswith(b"%PDF")
    [key] = db_rows(tenant, "SELECT storage_key FROM media.reports WHERE id = %s", (report["id"],))
    pdf = files.get(key["storage_key"])
    assert pdf.startswith(b"%PDF")
    for text in (b"Fire doors", b"Leeds kitchen", b"Is the fire door closed?", b"walk.mp4"):
        assert text in pdf, text
    assert b"Propped open with a chair" in pdf


def test_201_items_are_refused(stack, tenant):
    res = ask(stack, tenant, [new_id() for _ in range(201)])
    assert res.status_code == 422
    assert res.json()["error"]["code"] == "too_many_items"


def test_items_out_of_scope_removed_or_repeated_are_refused(stack, tenant):
    mine = audit_file()
    theirs = audit_file(company_id=OTHER_COMPANY)
    gone = audit_file()
    for data in (mine, theirs, gone):
        send(stack, tenant, "media.added", data)
    send(stack, tenant, "media.removed", removed(gone), NOW + timedelta(minutes=1))
    limited = stack["api"].as_user(tenant, entity_ids=[COMPANY])
    res = ask(stack, tenant, [mine["file_id"], theirs["file_id"]], headers=limited)
    assert res.status_code == 422 and res.json()["error"]["code"] == "items_unavailable"
    res = ask(stack, tenant, [mine["file_id"], gone["file_id"]])
    assert res.status_code == 422 and "1 chosen item is" in res.json()["error"]["message"]
    res = ask(stack, tenant, [mine["file_id"], mine["file_id"]])
    assert res.status_code == 422
    assert ask(stack, tenant, [mine["file_id"]], title=" ").status_code == 422
    assert ask(stack, tenant, [mine["file_id"]], headers=limited).status_code == 202


def test_making_needs_create_and_people_see_only_their_own(stack, tenant, db_rows):
    data = audit_file()
    send(stack, tenant, "media.added", data)
    api = stack["api"]
    browse_only = api.as_user(tenant, media=("view",))
    assert ask(stack, tenant, [data["file_id"]], headers=browse_only).status_code == 403
    report = ask(stack, tenant, [data["file_id"]]).json()
    other = api.as_user(tenant, user_id=OTHER_USER, name="Alan Turing")
    assert get(stack, tenant, "/api/media/reports", other).json()["total"] == 0
    assert get(stack, tenant, f"/api/media/reports/{report['id']}", other).status_code == 404
    assert get(stack, tenant, f"/api/media/reports/{report['id']}/link", other).status_code == 404
    # Queued: no download yet.
    res = get(stack, tenant, f"/api/media/reports/{report['id']}/link")
    assert res.status_code == 409 and res.json()["error"]["code"] == "not_ready"
    nobody = api.as_user(tenant, media=())
    assert get(stack, tenant, "/api/media/reports", nobody).status_code == 403


def test_a_removed_item_is_left_out_and_named_on_the_cover(
    migrated_db, stack, tenant, db_rows, files
):
    keep, gone = audit_file(file_name="keep.jpg"), audit_file(file_name="gone.jpg")
    for data in (keep, gone):
        send(stack, tenant, "media.added", data)
    report = ask(stack, tenant, [keep["file_id"], gone["file_id"]]).json()
    send(stack, tenant, "media.removed", removed(gone), NOW + timedelta(minutes=1))
    make_queued(stack, tenant, migrated_db)
    ready = get(stack, tenant, f"/api/media/reports/{report['id']}").json()
    assert ready["status"] == "ready" and ready["itemCount"] == 1 and ready["pages"] == 2
    [row] = db_rows(tenant, "SELECT storage_key FROM media.reports WHERE id = %s", (report["id"],))
    pdf = files.get(row["storage_key"])
    assert b"keep.jpg" in pdf and b"gone.jpg" not in pdf
    assert b"1 chosen item was removed from the gallery" in pdf


def test_a_report_made_once_is_not_made_again(migrated_db, stack, tenant, db_rows):
    data = audit_file()
    send(stack, tenant, "media.added", data)
    report = ask(stack, tenant, [data["file_id"]]).json()
    [row] = db_rows(tenant, "SELECT data FROM media.outbox WHERE kind = 'media.report_requested'")
    make_queued(stack, tenant, migrated_db)
    first = get(stack, tenant, f"/api/media/reports/{report['id']}").json()
    # The same request delivered again under a new event id (a resend) changes nothing.
    again = Event.model_validate({**row["data"], "id": new_id()})
    stack["consumer"].post(
        "/events", json={"Records": [{"messageId": "x", "body": again.model_dump_json()}]}
    )
    assert get(stack, tenant, f"/api/media/reports/{report['id']}").json() == first


def test_after_30_days_a_report_is_expired(migrated_db, stack, tenant, db_rows):
    data = audit_file()
    send(stack, tenant, "media.added", data)
    report = ask(stack, tenant, [data["file_id"]]).json()
    make_queued(stack, tenant, migrated_db)
    db_rows(
        tenant,
        "UPDATE media.reports SET expires_at = %s WHERE id = %s",
        (NOW - timedelta(seconds=1), report["id"]),
    )
    assert get(stack, tenant, f"/api/media/reports/{report['id']}").json()["status"] == "expired"
    res = get(stack, tenant, f"/api/media/reports/{report['id']}/link")
    assert res.status_code == 410 and res.json()["error"]["code"] == "expired"


def test_cross_tenant_reports_are_invisible(stack, tenant, db_rows):
    """AC-009-10."""
    other = new_id()
    data = audit_file()
    send(stack, other, "media.added", data)
    report = ask(stack, other, [data["file_id"]]).json()
    assert get(stack, tenant, "/api/media/reports").json()["total"] == 0
    assert get(stack, tenant, f"/api/media/reports/{report['id']}").status_code == 404
    # Tenant A cannot put tenant B's item in a report.
    assert ask(stack, tenant, [data["file_id"]]).status_code == 422
