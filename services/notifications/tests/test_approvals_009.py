"""Approval notices (009 T4; FR-009-06, 07; AC-009-01, 03)."""

import pytest
from getaudits_notifications.consumer_app import make_handlers
from getaudits_notifications.internal import Platform
from getaudits_notifications.notices import Notifier
from getaudits_notifications.send import Sender
from getaudits_shared.events import Event
from getaudits_shared.ids import new_id

from .test_consumer import ADA, AT, BOB, CAL, ORIGIN, Directory, Mail, deliveries, run

APPROVAL, RECORD = "a" * 32, "d" * 32


@pytest.fixture
def setup():
    directory, mail = Directory(), Mail()
    handlers = make_handlers(Notifier(Platform(directory), Sender(mail), ORIGIN))
    return directory, mail, handlers


def event(event_kind: str, tenant: str, **data) -> Event:
    return Event(
        id=new_id(), kind=event_kind, tenant_id=tenant, at=AT, producer="workflows", data=data
    )


def started(tenant, change="started", kind="audit"):
    return event(
        "approval.started",
        tenant,
        approval_id=APPROVAL,
        kind=kind,
        record_id=RECORD,
        reference="AUD-000007",
        workflow_name="Low scores",
        change=change,
        level=1,
        levels=2,
        approver_ids=[BOB, CAL],
        due_at="2027-01-07T12:00:00+00:00",
        submitted_by=ADA,
        submitted_by_name="Ada Lovelace",
    )


def decided(tenant, outcome, comment=None, kind="audit"):
    return event(
        "approval.decided",
        tenant,
        approval_id=APPROVAL,
        kind=kind,
        record_id=RECORD,
        reference="AUD-000007",
        workflow_name="Low scores",
        outcome=outcome,
        comment=comment,
        user_id=BOB,
        user_name="Bob Stone",
        submitted_by=ADA,
        submitted_by_name="Ada Lovelace",
    )


def test_approvers_hear_a_level_waits_and_once_more_when_overdue(in_tenant, setup, tenant, db_rows):
    _, mail, handlers = setup
    run(in_tenant, handlers, started(tenant))
    sent = deliveries(db_rows, tenant)
    assert {(d["key"], d["recipient"]) for d in sent if d["channel"] == "email"} == {
        ("approval_waiting", "bob@example.test"),
        ("approval_waiting", "cal@example.test"),
    }
    assert "Approval waiting: Audit AUD-000007" in mail.sent[0].subject
    items = db_rows(tenant, "SELECT user_id, title, link FROM notifications.items ORDER BY user_id")
    assert [i["link"] for i in items] == [f"/audits/{RECORD}"] * 2
    run(in_tenant, handlers, started(tenant, change="overdue"))
    titles = [m.subject for m in mail.sent]
    assert sum("Approval overdue" in t for t in titles) == 2


def test_the_submitter_hears_the_outcome_with_the_reason(in_tenant, setup, tenant, db_rows):
    """AC-009-03: the auditor is notified of the rejection and its reason."""
    _, mail, handlers = setup
    run(in_tenant, handlers, decided(tenant, "rejected", "Photos missing"))
    [email] = [d for d in deliveries(db_rows, tenant) if d["channel"] == "email"]
    assert (email["key"], email["recipient"]) == ("approval_decided", "ada@example.test")
    body = mail.sent[0].text
    assert "Reason: Photos missing" in body and "reopened" in body
    # The in-app notice shows one line, so the reason is in it too (009 T6, e2e).
    [item] = db_rows(tenant, "SELECT body FROM notifications.items WHERE key = 'approval_decided'")
    assert "Reason: Photos missing" in item["body"] and "reopened" in item["body"]
    run(in_tenant, handlers, decided(tenant, "cancelled"))
    assert len(mail.sent) == 1
    run(in_tenant, handlers, decided(tenant, "approved", kind="action"))
    assert mail.sent[-1].subject.startswith("Action AUD-000007 approved")
    features = db_rows(
        tenant,
        "SELECT feature FROM notifications.deliveries WHERE key = 'approval_decided'"
        " AND channel = 'email' ORDER BY created_at, feature",
    )
    assert sorted(f["feature"] for f in features) == ["actions", "audits"]
