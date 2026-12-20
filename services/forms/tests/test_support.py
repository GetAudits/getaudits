"""Feature 008 T3 (FR-008-17, plan A6): the support command for template requests.

Support works one tenant at a time inside its row security: list a tenant's requests, show one,
and set its status and reply. A status change is logged and emails the requester when they left
an address.
"""

import uuid

import pytest
from getaudits_forms import support
from getaudits_shared.ids import new_id


class Outbox:
    def __init__(self) -> None:
        self.sent: list = []

    def send(self, email) -> None:
        self.sent.append(email)


def seed(migrated_db, tenant: str, number: int = 1, email: str | None = "pat@example.test") -> str:
    rid = new_id()
    with migrated_db.admin() as conn:
        conn.execute(
            "INSERT INTO forms.template_requests (id, tenant_id, number, kind, industry, name,"
            " notes, requested_by, requester_name, requester_email)"
            " VALUES (%s, %s, %s, 'template', 'retail', 'Till checks', 'Daily till checks',"
            " %s, 'Pat', %s)",
            (rid, tenant, number, "a" * 32, email),
        )
    return rid


def test_list_and_show_stay_in_one_tenant(migrated_db) -> None:
    a, b = uuid.uuid4().hex, uuid.uuid4().hex
    seed(migrated_db, a)
    seed(migrated_db, b)
    rows = support.list_requests(migrated_db.admin_url, a)
    assert [r["reference"] for r in rows] == ["REQ-000001"]
    assert rows[0]["status"] == "received"
    shown = support.show_request(migrated_db.admin_url, a, "REQ-000001")
    assert shown["notes"] == "Daily till checks"
    with pytest.raises(support.SupportError):
        support.show_request(migrated_db.admin_url, a, "REQ-000002")


def test_set_status_logs_and_emails_the_requester(migrated_db) -> None:
    tenant = uuid.uuid4().hex
    rid = seed(migrated_db, tenant)
    mail = Outbox()
    support.set_status(
        migrated_db.admin_url, tenant, "REQ-000001", "done", "Added as Till checks.", mail=mail
    )
    shown = support.show_request(migrated_db.admin_url, tenant, "REQ-000001")
    assert (shown["status"], shown["reply"]) == ("done", "Added as Till checks.")
    assert len(mail.sent) == 1
    assert mail.sent[0].to == "pat@example.test"
    assert "REQ-000001" in mail.sent[0].subject and "Done" in mail.sent[0].text
    with migrated_db.admin() as conn:
        row = conn.execute(
            "SELECT action, user_id, request_id, after FROM forms.activity_log"
            " WHERE tenant_id = %s AND entity_id = %s",
            (tenant, rid),
        ).fetchone()
    assert row[0] == "request_status" and row[1] is None and row[2] == "support"
    assert row[3]["status"] == "done"


def test_set_status_without_an_address_sends_nothing(migrated_db) -> None:
    tenant = uuid.uuid4().hex
    seed(migrated_db, tenant, email=None)
    mail = Outbox()
    support.set_status(migrated_db.admin_url, tenant, "REQ-000001", "in_progress", None, mail=mail)
    assert mail.sent == []


@pytest.mark.parametrize(
    ("tenant", "ref", "status"),
    [("not-hex", "REQ-000001", "done"), (None, "REQ-1", "done"), (None, "REQ-000001", "lost")],
)
def test_bad_input_is_refused(migrated_db, tenant, ref, status) -> None:
    good = uuid.uuid4().hex
    seed(migrated_db, good)
    with pytest.raises(support.SupportError):
        support.set_status(migrated_db.admin_url, tenant or good, ref, status, None, mail=None)


def test_main_reports_a_missing_database_url(monkeypatch, capsys) -> None:
    monkeypatch.delenv("GETAUDITS_SUPPORT_DATABASE_URL", raising=False)
    assert support.main(["list", "--tenant", "a" * 32]) == 2
    assert "GETAUDITS_SUPPORT_DATABASE_URL" in capsys.readouterr().err


def test_show_gives_support_the_file_to_fetch(migrated_db) -> None:
    """Support reads a Build it for me file from the requests bucket by its key (BR-008-03)."""
    tenant = uuid.uuid4().hex
    rid = seed(migrated_db, tenant)
    key = f"{tenant}/requests/{rid}"
    with migrated_db.admin() as conn:
        conn.execute(
            "UPDATE forms.template_requests SET kind = 'build', file_name = 'kitchen.pdf',"
            " content_type = 'application/pdf', size = 2048, storage_key = %s WHERE id = %s",
            (key, rid),
        )
    shown = support.show_request(migrated_db.admin_url, tenant, "REQ-000001")
    assert shown["file_name"] == "kitchen.pdf"
    assert shown["storage_key"] == key
    assert shown["content_type"] == "application/pdf"
    assert shown["size"] == 2048
