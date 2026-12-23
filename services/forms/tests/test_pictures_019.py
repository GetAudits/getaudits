"""Question pictures: upload and read links (019 T3; FR-019-03, 04; BR-019-03; plan A3, A4)."""

import asyncio
import uuid

import pytest
from fastapi.testclient import TestClient
from getaudits_forms.access import EDIT, VIEW
from getaudits_forms.app import API_PREFIX
from getaudits_forms.internal_app import create_forms_internal_app

from .test_drafts_api import create
from .test_requests_api import Client, outbox, rapi  # noqa: F401 (fixtures)

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 64
PNG_SIZE = len(PNG)
URL = f"{API_PREFIX}/checklists"


def upload_link(rapi, cid, headers, content_type="image/png", size=PNG_SIZE):  # noqa: F811
    return rapi.client.post(
        f"{URL}/{cid}/pictures",
        json={"fileName": "sink.png", "contentType": content_type, "size": size},
        headers=headers,
    )


def uploaded(rapi, tenant, cid, data=PNG) -> str:  # noqa: F811
    r = upload_link(rapi, cid, rapi.as_user(tenant))
    assert r.status_code == 200, r.text
    form = r.json()
    put = rapi.client.post(
        form["upload"]["url"],
        data=form["upload"]["fields"],
        files={"file": ("f", data, "image/png")},
    )
    assert put.status_code == 204, put.text
    return form["key"]


def test_an_editor_gets_an_upload_link_under_the_tenant_prefix(rapi, tenant):  # noqa: F811
    cid = create(rapi.base, tenant)["id"]
    key = uploaded(rapi, tenant, cid)
    picture_id = key.rsplit("/", 1)[1]
    assert key == f"{tenant}/question-pictures/{cid}/{picture_id}"
    r = rapi.client.get(f"{URL}/{cid}/pictures/{picture_id}", headers=rapi.as_user(tenant))
    assert r.status_code == 200, r.text
    link = r.json()["url"]
    got = rapi.client.get(link)
    assert got.status_code == 200 and got.content == PNG


def test_upload_needs_edit_and_a_picture_type_within_the_limit(rapi, tenant):  # noqa: F811
    cid = create(rapi.base, tenant)["id"]
    viewer = rapi.as_user(tenant, actions=(VIEW,))
    assert upload_link(rapi, cid, viewer).status_code == 403
    editor = rapi.as_user(tenant, actions=(VIEW, EDIT))
    assert upload_link(rapi, cid, editor, content_type="image/gif").status_code == 422
    assert upload_link(rapi, cid, editor, size=11 * 1024 * 1024).status_code == 422
    assert upload_link(rapi, uuid.uuid4().hex, editor).status_code == 404


def test_another_tenant_cannot_read_the_picture(rapi, tenant):  # noqa: F811
    cid = create(rapi.base, tenant)["id"]
    picture_id = uploaded(rapi, tenant, cid).rsplit("/", 1)[1]
    other = rapi.as_user(uuid.uuid4().hex)
    assert rapi.client.get(f"{URL}/{cid}/pictures/{picture_id}", headers=other).status_code == 404


def test_a_missing_or_non_picture_file_has_no_link(rapi, tenant):  # noqa: F811
    cid = create(rapi.base, tenant)["id"]
    h = rapi.as_user(tenant)
    missing = uuid.uuid4().hex
    assert rapi.client.get(f"{URL}/{cid}/pictures/{missing}", headers=h).status_code == 404
    assert rapi.client.get(f"{URL}/{cid}/pictures/not-an-id", headers=h).status_code == 422
    fake = uploaded(rapi, tenant, cid, data=b"%PDF-1.7\n" + b"0" * 64).rsplit("/", 1)[1]
    assert rapi.client.get(f"{URL}/{cid}/pictures/{fake}", headers=h).status_code == 404


@pytest.fixture(scope="module")
def internal(migrated_db, rapi):  # noqa: F811
    blobs = rapi.client.app.state.blobs
    app = create_forms_internal_app(
        database_url=migrated_db.app_url, open_timeout=5, blob_store=blobs
    )
    loop = {"loop_factory": asyncio.SelectorEventLoop}
    with TestClient(app, backend_options=loop, raise_server_exceptions=False) as client:
        yield client


def test_internal_picture_link_stays_in_the_caller_tenant(rapi, tenant, internal):  # noqa: F811
    """Plan A4: audits asks forms for a short-lived link, only under its own tenant."""
    cid = create(rapi.base, tenant)["id"]
    key = uploaded(rapi, tenant, cid)
    body = {"op": "picture_link", "tenant_id": tenant, "args": {"key": key}}
    out = internal.post("/invoke", json=body).json()
    assert out["ok"], out
    assert rapi.client.get(out["result"]["url"]).content == PNG
    other = {**body, "tenant_id": uuid.uuid4().hex}
    refused = internal.post("/invoke", json=other).json()
    assert not refused["ok"]
    bad = {**body, "args": {"key": f"{tenant}/requests/{uuid.uuid4().hex}"}}
    assert not internal.post("/invoke", json=bad).json()["ok"]
