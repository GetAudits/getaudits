"""Report PDFs made on submit, stored, announced and linked (006 T20; FR-006-26; AC-006-07;
plan A16, A17; BR-006-05)."""

from datetime import timedelta
from urllib.parse import urlsplit

from getaudits_reports.consumer_app import make_handlers
from getaudits_shared.ids import new_id

from .conftest import NOW
from .test_consumer import event
from .test_reports import AT, CHECKLIST, LOCATION, audit_read, get, seed, submitted


def submit(in_tenant, internal, reporter, tenant: str, at=AT, audit_id: str | None = None) -> str:
    """Submit an audit through the consumer with the report maker on."""
    audits, platform = internal
    audit_id = audit_id or new_id()
    audits.answers[(tenant, audit_id)] = audit_read(audit_id, submittedAt=at.isoformat())
    from .test_reports import PLACE

    platform.answers[(tenant, LOCATION)] = PLACE
    e = submitted(
        tenant,
        at,
        audit_id=audit_id,
        checklist_id=CHECKLIST,
        company_id="a" * 32,
        location_id=LOCATION,
        department_ids=["e" * 32],
    )
    handlers = make_handlers(reporter)
    in_tenant(tenant, lambda cur: handlers[e.kind](cur, e))
    return audit_id


def reports_of(db_rows, tenant: str, audit_id: str) -> list[dict]:
    return db_rows(
        tenant,
        "SELECT * FROM reports.reports WHERE audit_id = %s ORDER BY version",
        (audit_id,),
    )


def download(api, url: str) -> bytes:
    parts = urlsplit(url)
    r = api.client.get(f"{parts.path}?{parts.query}")
    assert r.status_code == 200, r.text
    return r.content


def test_submitting_makes_stores_and_announces_the_pdf(
    api, tenant, in_tenant, internal, reporter, db_rows, blobs
):
    audit_id = submit(in_tenant, internal, reporter, tenant)
    [row] = reports_of(db_rows, tenant, audit_id)
    assert (row["version"], row["settings_version"], row["withdrawn"]) == (1, 1, False)
    assert row["storage_key"] == f"{tenant}/{audit_id}/v1"
    pdf = blobs.get(row["storage_key"])
    assert pdf.startswith(b"%PDF")
    assert b"Score by section" in pdf and b"Failed answers" in pdf
    [ready] = db_rows(tenant, "SELECT kind, data FROM reports.outbox")
    assert ready["kind"] == "report.ready"
    data = ready["data"]["data"]
    assert (data["audit_id"], data["version"], data["report_no"]) == (audit_id, 1, "AUD-000005")
    assert (data["location_name"], data["percentage"], data["rating"]) == ("Site One", 66.7, "poor")
    assert data["link"].startswith("/api/reports/files/")
    # The link in the event opens the PDF.
    r = api.client.get(data["link"], follow_redirects=False)
    assert r.status_code == 302
    assert download(api, r.headers["location"]) == pdf


def test_resubmitting_after_a_reopen_makes_a_new_version(
    tenant, in_tenant, internal, reporter, db_rows
):
    audit_id = submit(in_tenant, internal, reporter, tenant)
    handlers = make_handlers(reporter)
    reopen = event("audit.reopened", tenant, AT + timedelta(hours=1), audit_id=audit_id)
    in_tenant(tenant, lambda cur: handlers[reopen.kind](cur, reopen))
    submit(in_tenant, internal, reporter, tenant, AT + timedelta(hours=2), audit_id=audit_id)
    assert [(r["version"], r["withdrawn"]) for r in reports_of(db_rows, tenant, audit_id)] == [
        (1, True),
        (2, False),
    ]


def test_no_pdf_when_the_audit_is_no_longer_submitted(
    tenant, in_tenant, internal, reporter, db_rows
):
    """A reopen the copy has not seen yet: the audits read refuses, so nothing is made."""
    audit_id = new_id()
    internal[0].refusals[(tenant, audit_id)] = "not_submitted"
    e = submitted(tenant, AT, audit_id=audit_id)
    handlers = make_handlers(reporter)
    internal[0].answers.pop((tenant, audit_id), None)
    in_tenant(tenant, lambda cur: handlers[e.kind](cur, e))
    assert reports_of(db_rows, tenant, audit_id) == []
    assert db_rows(tenant, "SELECT * FROM reports.outbox") == []


def test_an_unreachable_audits_function_fails_the_event(tenant, in_tenant, internal, reporter):
    """The queue retries the event; no report is built on guessed data."""
    import pytest
    from getaudits_shared.errors import ApiError

    internal[0].down = True
    with pytest.raises(ApiError) as err:
        submit(in_tenant, internal, reporter, tenant)
    assert err.value.code == "audits_unavailable"


def test_signed_in_users_get_a_short_link_to_the_current_pdf(
    api, tenant, in_tenant, internal, reporter
):
    audit_id = submit(in_tenant, internal, reporter, tenant)
    r = api.client.get(f"/api/reports/reports/{audit_id}/pdf", headers=api.as_user(tenant))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["expiresAt"].startswith((NOW + timedelta(minutes=5)).isoformat()[:16])
    assert download(api, body["url"]).startswith(b"%PDF")


def test_pdf_link_before_the_pdf_exists_is_pending(api, tenant, in_tenant, internal):
    audit_id = seed(in_tenant, internal, tenant)
    r = api.client.get(f"/api/reports/reports/{audit_id}/pdf", headers=api.as_user(tenant))
    assert (r.status_code, r.json()["error"]["code"]) == (404, "report_pending")


def test_pdf_link_needs_view_access_in_scope(api, tenant, in_tenant, internal, reporter):
    audit_id = submit(in_tenant, internal, reporter, tenant)
    url = f"/api/reports/reports/{audit_id}/pdf"
    assert api.client.get(url, headers=api.as_user(tenant, actions=())).status_code == 403
    outside = api.as_user(tenant, location_ids=["f" * 32])
    assert api.client.get(url, headers=outside).json()["error"]["code"] == "out_of_scope"


def test_a_share_link_lasts_7_days_and_stops_when_the_audit_is_reopened(
    api, tenant, in_tenant, internal, reporter
):
    audit_id = submit(in_tenant, internal, reporter, tenant)
    r = api.client.post(f"/api/reports/reports/{audit_id}/link", headers=api.as_user(tenant))
    assert r.status_code == 200, r.text
    link = r.json()
    assert link["expiresAt"].startswith((NOW + timedelta(days=7)).isoformat()[:16])
    # Opened without signing in.
    assert api.client.get(link["url"], follow_redirects=False).status_code == 302
    handlers = make_handlers(reporter)
    reopen = event("audit.reopened", tenant, AT + timedelta(hours=1), audit_id=audit_id)
    in_tenant(tenant, lambda cur: handlers[reopen.kind](cur, reopen))
    r = api.client.get(link["url"], follow_redirects=False)
    assert (r.status_code, r.json()["error"]["code"]) == (410, "report_withdrawn")


def test_expired_and_forged_links(api, tenant, in_tenant, internal, reporter):
    from getaudits_reports import links

    from .conftest import LINK_KEY

    audit_id = submit(in_tenant, internal, reporter, tenant)
    old, _ = links.sign(LINK_KEY, tenant, audit_id, 1, NOW - timedelta(days=8))
    r = api.client.get(f"/api/reports/files/{old}", follow_redirects=False)
    assert (r.status_code, r.json()["error"]["code"]) == (410, "link_expired")
    forged, _ = links.sign(b"another-key", tenant, audit_id, 1, NOW)
    assert api.client.get(f"/api/reports/files/{forged}").status_code == 404
    # A real signature for another tenant finds nothing: the row is not in that tenant.
    other, _ = links.sign(LINK_KEY, new_id(), audit_id, 1, NOW)
    assert api.client.get(f"/api/reports/files/{other}").status_code == 404


def test_the_report_json_still_answers_after_the_pdf(api, tenant, in_tenant, internal, reporter):
    audit_id = submit(in_tenant, internal, reporter, tenant)
    assert get(api, tenant, audit_id).status_code == 200
