"""AI allowance notice (010 T3; FR-010-04; plan A9)."""

import pytest
from getaudits_notifications.consumer_app import make_handlers
from getaudits_notifications.internal import Platform
from getaudits_notifications.notices import Notifier
from getaudits_notifications.send import Sender
from getaudits_shared.events import ROUTES, Event
from getaudits_shared.ids import new_id

from .test_consumer import ADA, AT, ORIGIN, Directory, Mail, deliveries, run


@pytest.fixture
def setup():
    directory, mail = Directory(), Mail()
    handlers = make_handlers(Notifier(Platform(directory), Sender(mail), ORIGIN))
    return directory, mail, handlers


def warning(tenant: str, administrator: str | None = ADA) -> Event:
    return Event(
        id=new_id(),
        kind="ai.allowance_warning",
        tenant_id=tenant,
        at=AT,
        producer="copilot",
        data={
            "used": 1_600_000,
            "allowance": 2_000_000,
            "percent": 80,
            "month": "2027-01-01",
            "resets_at": "2027-02-01T00:00:00+00:00",
            "administrator_id": administrator,
        },
    )


def test_the_administrator_hears_eighty_percent_is_used(in_tenant, setup, tenant, db_rows):
    _, mail, handlers = setup
    run(in_tenant, handlers, warning(tenant))
    sent = deliveries(db_rows, tenant)
    assert {(d["key"], d["recipient"], d["channel"]) for d in sent} >= {
        ("ai_allowance", "ada@example.test", "email")
    }
    [message] = mail.sent
    assert message.subject == "AI allowance 80 percent used"
    assert "1,600,000 of its 2,000,000 AI tokens" in message.text
    assert "2027-02-01" in message.text
    [item] = db_rows(tenant, "SELECT key, link FROM notifications.items")
    assert item == {"key": "ai_allowance", "link": "/configuration/ai-settings"}


def test_no_administrator_on_record_sends_nothing(in_tenant, setup, tenant, db_rows):
    _, mail, handlers = setup
    run(in_tenant, handlers, warning(tenant, None))
    assert deliveries(db_rows, tenant) == [] and mail.sent == []


def test_the_event_goes_only_to_notifications():
    assert ROUTES["ai.allowance_warning"] == ("notifications",)
