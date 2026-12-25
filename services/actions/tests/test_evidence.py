"""Evidence on actions: notes, photos and PDF files (006 T8; FR-006-09, 14; plan A11)."""

from .test_lifecycle import ACTIONS, post, raised, resolve, reviewer, worker

# File heads the type sniffer accepts (same as services/shared/tests/test_blobs.py).
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 24
PDF = b"%PDF-1.7\n" + b"\x00" * 23
SCRIPTED = PDF + b"<< /S /JavaScript >>"


def add(api, action, headers, **over):
    body = {"kind": "photo", "fileName": "gate.png", "contentType": "image/png", "size": 32}
    return api.client.post(
        f"{ACTIONS}/{action['id']}/evidence", json={**body, **over}, headers=headers
    )


def upload(api, created: dict, data: bytes, content_type: str = "image/png"):
    form = created["upload"]
    return api.client.post(
        form["url"], data=form["fields"], files={"file": ("f", data, content_type)}
    )


def complete(api, evidence_id, headers):
    return api.client.post(
        f"/api/actions/evidence/{evidence_id}/complete", json={}, headers=headers
    )


def stored(api, action, headers, data=PNG, **over) -> dict:
    r = add(api, action, headers, size=len(data), **over)
    assert r.status_code == 201, r.text
    created = r.json()
    assert upload(api, created, data, over.get("contentType", "image/png")).status_code == 204
    r = complete(api, created["evidence"]["id"], headers)
    assert r.status_code == 200, r.text
    return r.json()


def test_photo_upload_complete_link_remove(api, tenant, platform):
    action, _, person = raised(api, tenant, platform)
    h = worker(api, tenant, person)
    r = add(api, action, h, size=len(PNG))
    assert r.status_code == 201, r.text
    created = r.json()
    assert created["evidence"]["state"] == "pending"
    assert created["upload"]["url"] == "/api/actions/local-files/upload"
    assert upload(api, created, PNG).status_code == 204
    evidence = complete(api, created["evidence"]["id"], h).json()
    assert (evidence["state"], evidence["addedByName"]) == ("stored", "Bea Brown")
    r = api.client.get(f"/api/actions/evidence/{evidence['id']}/link", headers=h)
    assert r.status_code == 200
    assert api.client.get(r.json()["url"]).content == PNG
    listed = api.client.get(f"{ACTIONS}/{action['id']}/evidence", headers=h).json()
    assert [e["id"] for e in listed] == [evidence["id"]]
    r = api.client.post(f"/api/actions/evidence/{evidence['id']}/remove", json={}, headers=h)
    assert r.status_code == 200
    assert r.json()["state"] == "removed"
    assert api.client.get(f"{ACTIONS}/{action['id']}/evidence", headers=h).json() == []


def test_a_pdf_with_a_script_is_refused_and_deleted(api, tenant, platform):
    """026 FR-026-08."""
    action, _, person = raised(api, tenant, platform)
    h = worker(api, tenant, person)
    pdf = {"kind": "file", "fileName": "a.pdf", "contentType": "application/pdf"}
    created = add(api, action, h, size=len(SCRIPTED), **pdf).json()
    assert upload(api, created, SCRIPTED, "application/pdf").status_code == 204
    r = complete(api, created["evidence"]["id"], h)
    assert (r.status_code, r.json()["error"]["code"]) == (422, "unsafe_file")
    assert "script" in r.json()["error"]["message"]
    assert complete(api, created["evidence"]["id"], h).status_code == 409  # removed


def test_a_file_whose_content_is_not_its_type_is_refused(api, tenant, platform):
    action, _, person = raised(api, tenant, platform)
    h = worker(api, tenant, person)
    created = add(api, action, h, size=len(PDF)).json()
    assert upload(api, created, PDF).status_code == 204
    r = complete(api, created["evidence"]["id"], h)
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "unsupported_file"
    assert add(api, action, h, contentType="application/zip").status_code == 422


def test_notes_are_kept_at_once(api, tenant, platform):
    action, _, person = raised(api, tenant, platform)
    h = worker(api, tenant, person)
    r = add(
        api,
        action,
        h,
        kind="note",
        note="Ordered a new hinge",
        fileName=None,
        size=None,
        contentType=None,
    )
    assert r.status_code == 201, r.text
    assert r.json()["upload"] is None
    assert r.json()["evidence"]["state"] == "stored"
    assert add(api, action, h, kind="note", note="  ").status_code == 422


def test_required_photo_and_pdf_count_only_when_stored(api, tenant, platform):
    """AC-006-02: with the photo and the root cause the action moves to submitted."""
    action, _, person = raised(
        api,
        tenant,
        platform,
        settings={
            "evidenceRequirements": ["photo", "file"],
            "resolutionRequirements": ["root_cause"],
        },
    )
    h = worker(api, tenant, person)
    assert resolve(api, action, h).status_code == 200
    add(api, action, h)  # pending, never uploaded
    r = post(api, f"{action['id']}/submit", h)
    assert r.json()["error"]["details"]["missing"] == ["photo", "file"]
    stored(api, action, h)
    stored(
        api, action, h, data=PDF, kind="file", fileName="invoice.pdf", contentType="application/pdf"
    )
    r = post(api, f"{action['id']}/submit", h)
    assert r.status_code == 200, r.text


def test_evidence_changes_only_while_the_action_is_worked(api, tenant, platform):
    action, _, person = raised(api, tenant, platform)
    h = worker(api, tenant, person)
    photo = stored(api, action, h)
    assert resolve(api, action, h).status_code == 200
    assert post(api, f"{action['id']}/submit", h).status_code == 200
    r = add(api, action, h)
    assert r.status_code == 409
    r = api.client.post(f"/api/actions/evidence/{photo['id']}/remove", json={}, headers=h)
    assert r.status_code == 409
    # Reviewers still read it.
    rev = reviewer(api, tenant)
    assert (
        api.client.get(f"/api/actions/evidence/{photo['id']}/link", headers=rev).status_code == 200
    )


def test_strangers_cannot_add_or_read_evidence(api, tenant, platform):
    action, _, person = raised(api, tenant, platform)
    photo = stored(api, action, worker(api, tenant, person))
    stranger = api.as_user(
        tenant, user_id="4" * 32, actions=("action:portal:view", "action:portal:edit")
    )
    assert add(api, action, stranger).status_code == 404
    assert (
        api.client.get(f"/api/actions/evidence/{photo['id']}/link", headers=stranger).status_code
        == 404
    )


def test_evidence_is_in_the_activity_log(api, tenant, platform, db_rows):
    action, _, person = raised(api, tenant, platform)
    h = worker(api, tenant, person)
    photo = stored(api, action, h)
    api.client.post(f"/api/actions/evidence/{photo['id']}/remove", json={}, headers=h)
    rows = db_rows(
        tenant,
        "SELECT action FROM actions.activity_log WHERE entity_id = %s ORDER BY at, id",
        (action["id"],),
    )
    assert [r["action"] for r in rows] == ["raise", "evidence_add", "evidence_remove"]
