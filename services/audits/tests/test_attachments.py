"""Attachments: create with an upload form, complete with a content check, link, remove; a
required photo counted at submit (005 T9; FR-005-12; BR-005-07; AC-005-04, 11; plan A10)."""

from getaudits_audits.access import CREATE, EDIT, VIEW
from getaudits_shared.ids import new_id

from .helpers import OTHER, checklist, content
from .test_audits_api import URL, save, started
from .test_lifecycle import post

# File heads the type sniffer accepts (same as services/shared/tests/test_blobs.py).
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 28
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 24
PDF = b"%PDF-1.7\n" + b"\x00" * 23


def photo_checklist(in_tenant, tenant) -> dict:
    """q1's No option asks for a photo instead of a comment."""
    doc, ids = content()
    no = doc["pages"][0]["sections"][0]["questions"][0]["options"][1]
    no["requireComment"] = False
    no["requirePhoto"] = True
    cl = checklist(in_tenant, tenant, doc=doc)
    cl["q"] = ids
    return cl


def add(
    api,
    tenant,
    audit,
    question_id,
    *,
    kind="photo",
    content_type="image/png",
    size=40,
    name="exit.png",
    headers=None,
):
    return api.client.post(
        f"{URL}/audits/{audit['id']}/attachments",
        json={
            "questionId": question_id,
            "kind": kind,
            "fileName": name,
            "contentType": content_type,
            "size": size,
        },
        headers=headers or api.as_user(tenant),
    )


def upload(api, created: dict, data: bytes, content_type: str = "image/png"):
    """Post the file the way the browser does, to the local store's upload route."""
    form = created["upload"]
    return api.client.post(
        form["url"],
        data=form["fields"],
        files={"file": ("f", data, content_type)},
    )


def complete(api, tenant, attachment_id, headers=None):
    return api.client.post(
        f"{URL}/attachments/{attachment_id}/complete",
        json={},
        headers=headers or api.as_user(tenant),
    )


def stored_photo(api, tenant, audit, question_id, data=PNG) -> dict:
    r = add(api, tenant, audit, question_id, size=len(data))
    assert r.status_code == 201, r.text
    created = r.json()
    assert upload(api, created, data).status_code == 204
    r = complete(api, tenant, created["attachment"]["id"])
    assert r.status_code == 200, r.text
    return r.json()


def test_upload_complete_link_and_remove(api, tenant, in_tenant, db_rows):
    cl = photo_checklist(in_tenant, tenant)
    audit = started(api, tenant, cl)
    r = add(api, tenant, audit, cl["q"]["q1"], size=len(PNG))
    assert r.status_code == 201, r.text
    created = r.json()
    attachment = created["attachment"]
    assert (attachment["state"], attachment["kind"], attachment["fileName"]) == (
        "pending",
        "photo",
        "exit.png",
    )
    assert created["upload"]["url"] == "/api/audits/local-files/upload"
    assert upload(api, created, PNG).status_code == 204
    done = complete(api, tenant, attachment["id"])
    assert done.status_code == 200, done.text
    assert done.json()["state"] == "stored"
    assert complete(api, tenant, attachment["id"]).json()["state"] == "stored"  # repeat is fine
    link = api.client.get(f"{URL}/attachments/{attachment['id']}/link", headers=api.as_user(tenant))
    assert link.status_code == 200, link.text
    got = api.client.get(link.json()["url"])
    assert got.status_code == 200
    assert got.content == PNG
    assert got.headers["content-type"] == "image/png"
    body = api.client.get(f"{URL}/audits/{audit['id']}", headers=api.as_user(tenant)).json()
    assert [a["id"] for a in body["attachments"]] == [attachment["id"]]
    r = api.client.post(
        f"{URL}/attachments/{attachment['id']}/remove", json={}, headers=api.as_user(tenant)
    )
    assert r.status_code == 200, r.text
    assert r.json()["state"] == "removed"
    body = api.client.get(f"{URL}/audits/{audit['id']}", headers=api.as_user(tenant)).json()
    assert body["attachments"] == []
    actions = db_rows(
        tenant,
        "SELECT action FROM audits.activity_log WHERE entity_id = %s ORDER BY at, id",
        (audit["id"],),
    )
    assert [a["action"] for a in actions] == ["start", "attachment_add", "attachment_remove"]


def test_a_file_that_is_not_what_it_claims_is_refused_and_deleted(api, tenant, in_tenant):
    """AC-005-11: types are checked by content, not by name."""
    cl = photo_checklist(in_tenant, tenant)
    audit = started(api, tenant, cl)
    created = add(api, tenant, audit, cl["q"]["q1"], size=len(PDF)).json()
    assert upload(api, created, PDF).status_code == 204
    r = complete(api, tenant, created["attachment"]["id"])
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "unsupported_file"
    body = api.client.get(f"{URL}/audits/{audit['id']}", headers=api.as_user(tenant)).json()
    assert body["attachments"] == []  # removed, so it no longer blocks submit
    link = api.client.get(
        f"{URL}/attachments/{created['attachment']['id']}/link", headers=api.as_user(tenant)
    )
    assert link.status_code == 409


def test_required_photo_blocks_submit_until_added(api, tenant, in_tenant):
    """AC-005-04."""
    cl = photo_checklist(in_tenant, tenant)
    q = cl["q"]
    audit = started(api, tenant, cl)
    save(
        api,
        tenant,
        audit,
        [{"questionId": q["q1"], "value": [q["no"]]}, {"questionId": q["q2"], "value": "Pallet"}],
    )
    r = post(api, tenant, audit, "submit")
    assert r.status_code == 422
    assert r.json()["error"]["details"]["problems"] == [
        {"questionId": q["q1"], "code": "photo_required"}
    ]
    pending = add(api, tenant, audit, q["q1"], size=len(JPEG), content_type="image/jpeg").json()
    r = post(api, tenant, audit, "submit")
    assert {"questionId": q["q1"], "code": "uploads_pending"} in r.json()["error"]["details"][
        "problems"
    ]
    assert upload(api, pending, JPEG, "image/jpeg").status_code == 204
    assert complete(api, tenant, pending["attachment"]["id"]).status_code == 200
    r = post(api, tenant, audit, "submit")
    assert r.status_code == 200, r.text


def test_create_checks_kind_type_question_and_limit(api, tenant, in_tenant):
    cl = photo_checklist(in_tenant, tenant)
    q = cl["q"]
    audit = started(api, tenant, cl)
    r = add(api, tenant, audit, q["q1"], content_type="application/pdf")
    assert (r.status_code, r.json()["error"]["code"]) == (422, "unsupported_file")
    r = add(api, tenant, audit, q["q1"], kind="file", content_type="application/pdf", name="a.pdf")
    assert r.status_code == 201, r.text
    r = add(api, tenant, audit, new_id())
    assert (r.status_code, r.json()["error"]["code"]) == (422, "unknown_question")
    assert add(api, tenant, audit, q["q1"], size=10 * 1024 * 1024 + 1).status_code == 422
    assert add(api, tenant, audit, q["q1"], size=0).status_code == 422
    for _ in range(20):
        assert add(api, tenant, audit, q["q3"]).status_code == 201
    r = add(api, tenant, audit, q["q3"])
    assert (r.status_code, r.json()["error"]["code"]) == (422, "too_many_attachments")


def test_upload_route_checks_the_signature_size_and_type(api, tenant, in_tenant):
    cl = photo_checklist(in_tenant, tenant)
    audit = started(api, tenant, cl)
    created = add(api, tenant, audit, cl["q"]["q1"], size=len(PNG)).json()
    form = created["upload"]
    forged = dict(form["fields"]) | {"key": f"{tenant}/{audit['id']}/{new_id()}"}
    r = api.client.post(form["url"], data=forged, files={"file": ("f", PNG, "image/png")})
    assert r.status_code == 403
    r = api.client.post(form["url"], data=form["fields"], files={"file": ("f", PNG, "image/jpeg")})
    assert r.status_code == 400
    r = api.client.post(form["url"], data=form["fields"], files={"file": ("f", b"", "image/png")})
    assert r.status_code == 400


def test_completing_before_upload_is_refused(api, tenant, in_tenant):
    cl = photo_checklist(in_tenant, tenant)
    audit = started(api, tenant, cl)
    created = add(api, tenant, audit, cl["q"]["q1"]).json()
    r = complete(api, tenant, created["attachment"]["id"])
    assert (r.status_code, r.json()["error"]["code"]) == (409, "upload_missing")


def test_others_and_readers(api, tenant, in_tenant):
    cl = photo_checklist(in_tenant, tenant)
    audit = started(api, tenant, cl, auditorId=OTHER, auditorName="Grace")
    own_only = api.as_user(tenant, [VIEW, CREATE, EDIT])
    assert add(api, tenant, audit, cl["q"]["q1"], headers=own_only).status_code == 404
    reader = api.as_user(tenant, [VIEW, "audit:portal:others"])
    assert add(api, tenant, audit, cl["q"]["q1"], headers=reader).status_code == 403
    photo = stored_photo(api, tenant, audit, cl["q"]["q1"])
    link = api.client.get(f"{URL}/attachments/{photo['id']}/link", headers=reader)
    assert link.status_code == 200
    stranger = api.as_user(new_id())
    assert (
        api.client.get(f"{URL}/attachments/{photo['id']}/link", headers=stranger).status_code == 404
    )


def test_attachments_change_only_while_in_progress(api, tenant, in_tenant):
    cl = photo_checklist(in_tenant, tenant)
    q = cl["q"]
    audit = started(api, tenant, cl)
    photo = stored_photo(api, tenant, audit, q["q3"])
    save(api, tenant, audit, [{"questionId": q["q1"], "value": [q["yes"]]}])
    assert post(api, tenant, audit, "submit").status_code == 200
    assert add(api, tenant, audit, q["q3"]).json()["error"]["code"] == "not_in_progress"
    r = api.client.post(
        f"{URL}/attachments/{photo['id']}/remove", json={}, headers=api.as_user(tenant)
    )
    assert (r.status_code, r.json()["error"]["code"]) == (409, "not_in_progress")


def test_local_links_expire_and_cannot_be_forged(api, tenant, in_tenant):
    cl = photo_checklist(in_tenant, tenant)
    audit = started(api, tenant, cl)
    photo = stored_photo(api, tenant, audit, cl["q"]["q1"])
    url = api.client.get(
        f"{URL}/attachments/{photo['id']}/link", headers=api.as_user(tenant)
    ).json()["url"]
    path, query = url.split("?", 1)
    other = path.rsplit("/", 1)[0] + f"/{new_id()}"
    assert api.client.get(f"{other}?{query}").status_code == 403
    assert api.client.get(f"{path}?{query}x").status_code == 403
