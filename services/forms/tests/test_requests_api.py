"""Feature 008 T3 (FR-008-06, 07, BR-008-03, 04, AC-008-05 to 07): template requests.

"Build it for me" sends one file and notes; "Request a template" sends an industry, a name and
notes. Each request gets a reference, shows on My requests and emails GetAudits support. At most
10 requests are open per tenant. Files and requests never cross tenants.
"""

import asyncio
import uuid

import pytest
from fastapi.testclient import TestClient
from getaudits_forms.access import CREATE, VIEW
from getaudits_forms.app import API_PREFIX, create_app
from getaudits_shared.blobs import DOCX, LocalBlobStore

URL = f"{API_PREFIX}/library/requests"
SUPPORT = "support@example.test"
PDF = b"%PDF-1.7\n" + b"0" * 64


class Outbox:
    def __init__(self) -> None:
        self.sent: list = []
        self.on_send = None

    def send(self, email) -> None:
        if self.on_send is not None:
            self.on_send(email)
        self.sent.append(email)


class Client:
    def __init__(self, client, base_api, mail: Outbox) -> None:
        self.client = client
        self.base = base_api
        self.mail = mail

    def as_user(self, tenant: str, **kw) -> dict:
        return self.base.as_user(tenant, **kw)


@pytest.fixture(scope="module")
def outbox() -> Outbox:
    return Outbox()


@pytest.fixture(scope="module")
def rapi(api, migrated_db, outbox, tmp_path_factory):
    from getaudits_shared.access_grant import GrantVerifier, jwks_of
    from getaudits_shared.auth import TokenVerifier
    from getaudits_shared.db import make_pool

    issuer, signer = api.issuer, api.signer
    verifier = TokenVerifier(
        issuer.issuer, issuer.client_id, issuer.jwks_url, jwks_fetcher=issuer.jwks
    )
    grants = GrantVerifier("forms", jwks_fetcher=lambda: jwks_of(signer))
    pool = make_pool(conninfo=migrated_db.app_url, min_size=1, max_size=2)
    blobs = LocalBlobStore(tmp_path_factory.mktemp("blobs"), b"forms-test", prefix=API_PREFIX)
    app = create_app(
        token_verifier=verifier,
        grant_verifier=grants,
        pool=pool,
        blob_store=blobs,
        mail=outbox,
        support_email=SUPPORT,
    )
    with TestClient(
        app,
        backend_options={"loop_factory": asyncio.SelectorEventLoop},
        raise_server_exceptions=False,
    ) as client:
        yield Client(client, api, outbox)


@pytest.fixture(autouse=True)
def _clear(outbox):
    outbox.sent.clear()
    outbox.on_send = None


def uploaded(rapi, headers, data=PDF, content_type="application/pdf", name="menu.pdf") -> dict:
    r = rapi.client.post(
        f"{URL}/upload-url",
        json={"fileName": name, "contentType": content_type, "size": len(data)},
        headers=headers,
    )
    assert r.status_code == 200, r.text
    form = r.json()
    put = rapi.client.post(
        form["upload"]["url"],
        data=form["upload"]["fields"],
        files={"file": ("f", data, content_type)},
    )
    assert put.status_code == 204, put.text
    return {"key": form["key"], "fileName": name, "contentType": content_type, "size": len(data)}


def build(rapi, tenant, headers=None, notes="Our opening checks, as in the attached sheet."):
    headers = headers or rapi.as_user(tenant)
    body = {"kind": "build", "notes": notes, "file": uploaded(rapi, headers)}
    return rapi.client.post(URL, json=body, headers=headers)


def test_build_it_for_me_saves_the_request_and_emails_support(rapi, tenant) -> None:
    """AC-008-05: a reference, Received on My requests, one email to support."""
    r = build(rapi, tenant)
    assert r.status_code == 201, r.text
    made = r.json()
    assert made["reference"] == "REQ-000001"
    assert made["status"] == "received"
    assert made["fileName"] == "menu.pdf"
    mine = rapi.client.get(URL, headers=rapi.as_user(tenant, actions=[VIEW, CREATE])).json()
    assert [m["reference"] for m in mine["items"]] == ["REQ-000001"]
    assert len(rapi.mail.sent) == 1
    sent = rapi.mail.sent[0]
    assert sent.to == SUPPORT
    assert "REQ-000001" in sent.subject
    assert tenant in sent.text and "Our opening checks" in sent.text
    second = build(rapi, tenant)
    assert second.json()["reference"] == "REQ-000002"


def test_request_a_template_needs_industry_name_and_notes(rapi, tenant) -> None:
    headers = rapi.as_user(tenant)
    body = {"kind": "template", "industry": "retail", "name": "Click and collect", "notes": "Desk"}
    r = rapi.client.post(URL, json=body, headers=headers)
    assert r.status_code == 201, r.text
    assert r.json()["fileName"] is None
    missing = rapi.client.post(URL, json={**body, "name": None}, headers=headers)
    assert missing.status_code == 422
    unknown = rapi.client.post(URL, json={**body, "industry": "space"}, headers=headers)
    assert unknown.status_code == 422
    with_file = rapi.client.post(
        URL, json={**body, "file": uploaded(rapi, headers)}, headers=headers
    )
    assert with_file.status_code == 422


def test_notes_are_required_and_limited(rapi, tenant) -> None:
    assert build(rapi, tenant, notes=" ").status_code == 422
    assert build(rapi, tenant, notes="x" * 2001).status_code == 422


def test_files_over_10_mb_or_of_other_types_are_refused_before_upload(rapi, tenant) -> None:
    headers = rapi.as_user(tenant)
    big = {"fileName": "big.pdf", "contentType": "application/pdf", "size": 10 * 1024 * 1024 + 1}
    assert rapi.client.post(f"{URL}/upload-url", json=big, headers=headers).status_code == 422
    exe = {"fileName": "run.exe", "contentType": "application/octet-stream", "size": 10}
    assert rapi.client.post(f"{URL}/upload-url", json=exe, headers=headers).status_code == 422


def test_a_file_whose_content_does_not_match_its_type_is_refused(rapi, tenant) -> None:
    headers = rapi.as_user(tenant)
    fake = uploaded(rapi, headers, data=b"not a word file at all", content_type=DOCX, name="a.docx")
    r = rapi.client.post(URL, json={"kind": "build", "notes": "x", "file": fake}, headers=headers)
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "unsupported_file"


def test_a_pdf_that_starts_a_program_is_refused(rapi, tenant) -> None:
    """026 FR-026-08."""
    headers = rapi.as_user(tenant)
    bad = uploaded(rapi, headers, data=PDF + b"<< /S /Launch >>")
    r = rapi.client.post(URL, json={"kind": "build", "notes": "x", "file": bad}, headers=headers)
    assert (r.status_code, r.json()["error"]["code"]) == (422, "unsafe_file")


def test_a_file_key_from_another_tenant_is_refused(rapi, tenant) -> None:
    other = uuid.uuid4().hex
    theirs = uploaded(rapi, rapi.as_user(other))
    r = rapi.client.post(
        URL, json={"kind": "build", "notes": "x", "file": theirs}, headers=rapi.as_user(tenant)
    )
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "bad_file_key"


def test_an_eleventh_open_request_is_refused(rapi, tenant) -> None:
    """AC-008-06 (BR-008-04)."""
    headers = rapi.as_user(tenant)
    body = {"kind": "template", "industry": "retail", "name": "Request", "notes": "Please"}
    for i in range(10):
        assert (
            rapi.client.post(URL, json={**body, "name": f"R{i}"}, headers=headers).status_code
            == 201
        )
    r = rapi.client.post(URL, json=body, headers=headers)
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "too_many_open_requests"
    assert "10" in r.json()["error"]["message"]


def test_the_file_link_is_short_lived_and_stays_in_the_tenant(rapi, tenant) -> None:
    """AC-008-07 and BR-008-03: tenant B sees nothing of tenant A's requests or files."""
    made = build(rapi, tenant).json()
    link = rapi.client.get(f"{URL}/{made['id']}/file", headers=rapi.as_user(tenant))
    assert link.status_code == 200, link.text
    assert link.json()["url"].startswith(f"{API_PREFIX}/local-files/")
    other = rapi.as_user(uuid.uuid4().hex)
    assert rapi.client.get(URL, headers=other).json()["items"] == []
    assert rapi.client.get(f"{URL}/{made['id']}/file", headers=other).status_code == 404


def test_requests_need_create_access(rapi, tenant) -> None:
    viewer = rapi.as_user(tenant, actions=[VIEW])
    body = {"kind": "template", "industry": "retail", "name": "Request", "notes": "Please"}
    assert rapi.client.post(URL, json=body, headers=viewer).status_code == 403


def test_without_a_support_address_the_request_is_saved_and_no_email_sent(api, tenant) -> None:
    """Plan A5: the main test app has no support address and no blob store."""
    body = {"kind": "template", "industry": "retail", "name": "Request", "notes": "Please"}
    r = api.client.post(URL, json=body, headers=api.as_user(tenant))
    assert r.status_code == 201, r.text
    build_body = {
        "kind": "build",
        "notes": "x",
        "file": {
            "key": f"{tenant}/requests/{'a' * 32}",
            "fileName": "a.pdf",
            "contentType": "application/pdf",
            "size": 10,
        },
    }
    no_store = api.client.post(URL, json=build_body, headers=api.as_user(tenant))
    assert no_store.status_code == 503


def test_support_is_emailed_only_after_the_request_is_saved(rapi, tenant, migrated_db) -> None:
    """CodeAnt on #375: the email goes after the commit, so a rollback never emails support."""
    seen: list = []

    def check(email) -> None:
        with migrated_db.admin() as conn:
            seen.append(
                conn.execute(
                    "SELECT count(*) FROM forms.template_requests WHERE tenant_id = %s",
                    (tenant,),
                ).fetchone()[0]
            )

    rapi.mail.on_send = check
    assert build(rapi, tenant).status_code == 201
    assert seen == [1]
