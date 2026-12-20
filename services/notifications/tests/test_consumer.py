"""The notifications consumer (006 T24; FR-006-31, 33 to 35, 40; BR-006-07; AC-006-08 to 10)."""

from datetime import UTC, datetime, timedelta

import pytest
from getaudits_notifications.consumer_app import make_handlers
from getaudits_notifications.internal import Platform
from getaudits_notifications.notices import Notifier
from getaudits_notifications.send import Sender
from getaudits_shared.events import Event
from getaudits_shared.ids import new_id

AT = datetime(2027, 1, 6, 12, 0, tzinfo=UTC)
ORIGIN = "https://app.example.test"
ADA, BOB, CAL = "2" * 32, "3" * 32, "4" * 32
ROLE = "9" * 32
CHECKLIST, LOCATION = "c" * 32, "b" * 32
RULES = (
    "distribution:portal:view",
    "distribution:portal:create",
    "distribution:portal:edit",
    "distribution:portal:archive",
)
ADMIN = (
    "notification_setting:portal:view",
    "notification_setting:portal:create",
    "notification_setting:portal:edit",
    "notification_setting:portal:archive",
)


class Directory:
    """The platform's `recipients` operation over a fixed list of active users."""

    def __init__(self) -> None:
        self.people = {
            ADA: ("Ada Lovelace", "ada@example.test"),
            BOB: ("Bob Stone", "bob@example.test"),
            CAL: ("Cal Moss", "cal@example.test"),
        }
        self.roles = {ROLE: [CAL]}
        self.calls: list[dict] = []

    async def call(self, op, tenant_id, **args):
        assert op == "recipients"
        self.calls.append(args)
        ids = set(args.get("users") or [])
        for role in args.get("roles") or []:
            ids |= set(self.roles.get(role, []))
        return [
            {"id": uid, "name": name, "email": email}
            for uid, (name, email) in self.people.items()
            if uid in ids
        ]


class Mail:
    def __init__(self) -> None:
        self.sent: list = []

    def send(self, email) -> str:
        self.sent.append(email)
        return f"msg-{len(self.sent)}"


@pytest.fixture
def setup():
    directory, mail = Directory(), Mail()
    handlers = make_handlers(Notifier(Platform(directory), Sender(mail), ORIGIN))
    return directory, mail, handlers


def run(in_tenant, handlers, event: Event) -> None:
    in_tenant(event.tenant_id, lambda cur: handlers[event.kind](cur, event))


def event(kind: str, tenant: str, producer: str, **data) -> Event:
    return Event(id=new_id(), kind=kind, tenant_id=tenant, at=AT, producer=producer, data=data)


def report_ready(tenant: str, audit_id: str) -> Event:
    return event(
        "report.ready",
        tenant,
        "reports",
        audit_id=audit_id,
        report_no="AUD-000007",
        checklist_id=CHECKLIST,
        checklist_name="Fire safety",
        location_id=LOCATION,
        location_name="Site One",
        location_code="S1",
        percentage=82,
        rating="good",
        rating_label="Good",
        auditor_name="Ada Lovelace",
        audit_date="2027-01-06",
        link=f"{ORIGIN}/r/token-abc",
    )


def deliveries(db_rows, tenant: str) -> list[dict]:
    return db_rows(
        tenant,
        "SELECT key, recipient, channel, status, provider_id FROM notifications.deliveries"
        " ORDER BY channel, recipient",
    )


def make_rule(api, tenant, recipients, **over) -> dict:
    h = api.as_user(tenant, ADMIN, distribution=RULES)
    templates = api.client.get("/api/notifications/templates", headers=h).json()["items"]
    template = next(t["id"] for t in templates if t["defaultKey"] == "completion")
    r = api.client.post(
        "/api/notifications/distribution-rules",
        json={
            "name": "Fire safety reports",
            "checklistIds": [CHECKLIST],
            "locationIds": [],
            "recipients": recipients,
            "templateId": template,
            **over,
        },
        headers=h,
    )
    assert r.status_code == 201, r.text
    return r.json()


def test_ac_006_08_rule_sends_each_address_once_with_the_link(
    api, tenant, in_tenant, db_rows, setup
):
    _, mail, handlers = setup
    make_rule(api, tenant, {"users": [ADA, BOB], "emails": ["owner@example.test"]})
    # A second rule naming Ada again: still one email to her for this report (BR-006-07).
    make_rule(api, tenant, {"users": [ADA]}, name="Ada again")
    audit_id = new_id()
    ready = report_ready(tenant, audit_id)
    run(in_tenant, handlers, ready)

    assert sorted(e.to for e in mail.sent) == [
        "ada@example.test",
        "bob@example.test",
        "owner@example.test",
    ]
    for email in mail.sent:
        assert f"{ORIGIN}/r/token-abc" in email.text
        assert email.tags["tenant_id"] == tenant and len(email.tags["delivery_id"]) == 32
    logged = [d for d in deliveries(db_rows, tenant) if d["channel"] == "email"]
    assert [(d["recipient"], d["status"]) for d in logged] == [
        ("ada@example.test", "sent"),
        ("bob@example.test", "sent"),
        ("owner@example.test", "sent"),
    ]
    assert all(d["provider_id"] for d in logged)
    # Account holders also find the report in the product.
    items = db_rows(tenant, "SELECT user_id, link FROM notifications.items ORDER BY user_id")
    assert [(i["user_id"], i["link"]) for i in items] == [
        (ADA, f"/reports/{audit_id}"),
        (BOB, f"/reports/{audit_id}"),
    ]

    # The queue delivering the same event again sends nothing more.
    run(in_tenant, handlers, ready)
    assert len(mail.sent) == 3


def test_rules_for_other_checklists_or_inactive_send_nothing(api, tenant, in_tenant, setup):
    _, mail, handlers = setup
    make_rule(api, tenant, {"users": [ADA]}, checklistIds=["e" * 32])
    make_rule(api, tenant, {"users": [BOB]}, active=False)
    run(in_tenant, handlers, report_ready(tenant, new_id()))
    assert mail.sent == []


def test_suppressed_address_is_skipped_and_logged(api, tenant, in_tenant, db_rows, setup):
    _, mail, handlers = setup
    make_rule(api, tenant, {"emails": ["owner@example.test"]})
    db_rows(
        tenant,
        "INSERT INTO notifications.suppressions (tenant_id, address, reason, until)"
        " VALUES (%s, 'owner@example.test', 'bounce', %s)",
        (tenant, AT + timedelta(days=10)),
    )
    run(in_tenant, handlers, report_ready(tenant, new_id()))
    assert mail.sent == []
    assert [d["status"] for d in deliveries(db_rows, tenant)] == ["skipped"]


def action(tenant: str, change: str = "raised", **over) -> Event:
    data = {
        "action_id": new_id(),
        "number": "ACT-000001",
        "title": "Fix the <door>",
        "status": "open",
        "archived": False,
        "due_at": (AT + timedelta(days=3)).isoformat(),
        "time_zone": "Europe/London",
        "location_name": "Site One",
        "raised_by": CAL,
        "assignees": [{"user_id": ADA, "name": "Ada Lovelace"}],
        "change": change,
        "user_id": CAL,
        "user_name": "Cal Moss",
        **over,
    }
    return event("action.changed", tenant, "actions", **data)


def test_ac_006_09_action_assigned_then_turned_off(tenant, in_tenant, db_rows, setup):
    _, mail, handlers = setup
    first = action(tenant)
    run(in_tenant, handlers, first)
    items = db_rows(tenant, "SELECT user_id, title, link FROM notifications.items")
    assert [(i["user_id"], i["link"]) for i in items] == [
        (ADA, f"/actions/{first.data['action_id']}")
    ]
    assert [e.to for e in mail.sent] == ["ada@example.test"]
    # Values are escaped in the HTML part.
    assert "&lt;door&gt;" in mail.sent[0].html and "<door>" not in mail.sent[0].html

    db_rows(
        tenant,
        "INSERT INTO notifications.preferences (tenant_id, user_id, key) VALUES (%s, %s, %s)",
        (tenant, ADA, "action_assigned"),
    )
    run(in_tenant, handlers, action(tenant))
    assert len(db_rows(tenant, "SELECT id FROM notifications.items")) == 1
    assert len(mail.sent) == 1


def test_a_manual_reminder_resends_the_assignment_notice(tenant, in_tenant, db_rows, setup):
    """007 plan A14: change `reminder` tells the assignees again; `snapshot` tells no one."""
    _, mail, handlers = setup
    run(in_tenant, handlers, action(tenant, "reminder"))
    assert [e.to for e in mail.sent] == ["ada@example.test"]
    run(in_tenant, handlers, action(tenant, "snapshot"))
    assert len(mail.sent) == 1


def test_the_actor_is_not_told_about_their_own_change(tenant, in_tenant, setup):
    _, mail, handlers = setup
    run(in_tenant, handlers, action(tenant, user_id=ADA))
    assert mail.sent == []


def test_switched_off_system_notification_sends_nothing(api, tenant, in_tenant, setup):
    _, mail, handlers = setup
    r = api.client.put(
        "/api/notifications/system-notifications/action_assigned",
        json={"enabled": False, "channels": [], "userControlled": True},
        headers=api.as_user(tenant, ADMIN),
    )
    assert r.status_code == 200
    run(in_tenant, handlers, action(tenant))
    assert mail.sent == []


def occurrence(tenant: str, reason: str, **over) -> Event:
    data = {
        "occurrence_id": new_id(),
        "schedule_id": new_id(),
        "schedule_title": "Weekly fire check",
        "checklist_name": "Fire safety",
        "location_name": "Site One",
        "starts_at": "2027-01-04T09:00:00+00:00",
        "ends_at": "2027-01-04T11:00:00+00:00",
        "time_zone": "Europe/London",
        "assignee_ids": [ADA, BOB],
        "reason": reason,
        **over,
    }
    return event("occurrence.changed", tenant, "schedules", **data)


def test_occurrence_missed_and_completed_tell_the_assignees(tenant, in_tenant, db_rows, setup):
    _, mail, handlers = setup
    run(in_tenant, handlers, occurrence(tenant, "missed"))
    audit_id = new_id()
    run(
        in_tenant,
        handlers,
        occurrence(tenant, "completed", audit_id=audit_id, report_no="AUD-000009"),
    )
    keys = db_rows(tenant, "SELECT key, user_id, link FROM notifications.items ORDER BY key")
    assert sorted((k["key"], k["user_id"]) for k in keys) == [
        ("audit_submitted", ADA),
        ("audit_submitted", BOB),
        ("schedule_missed", ADA),
        ("schedule_missed", BOB),
    ]
    assert {k["link"] for k in keys if k["key"] == "audit_submitted"} == {f"/reports/{audit_id}"}
    assert len(mail.sent) == 4
    # Other reasons (for example a reassignment) send nothing.
    run(in_tenant, handlers, occurrence(tenant, "reassigned"))
    assert len(mail.sent) == 4


def submitted(tenant: str, percentage: float, **over) -> Event:
    data = {
        "audit_id": new_id(),
        "report_no": "AUD-000010",
        "percentage": percentage,
        "failed_questions": [{"id": "d" * 32, "text": "Door shut?"}],
        "checklist_id": CHECKLIST,
        "checklist_name": "Fire safety",
        "company_id": "a" * 32,
        "location_id": LOCATION,
        "location_name": "Site One",
        "department_ids": [],
        "audit_date": "2027-01-06",
        "auditor_name": "Ada Lovelace",
        **over,
    }
    return event("audit.submitted", tenant, "audits", **data)


def test_ac_006_10_score_below_70_notifies_at_65_not_75(api, tenant, in_tenant, db_rows, setup):
    directory, mail, handlers = setup
    r = api.client.post(
        "/api/notifications/custom-notifications",
        json={
            "name": "Score below 70",
            "feature": "audits",
            "trigger": {"type": "score_below", "value": 70},
            "scope": {"locationIds": [LOCATION]},
            "recipients": {"roles": [ROLE]},
            "channels": ["in_app", "email"],
        },
        headers=api.as_user(tenant, ADMIN),
    )
    assert r.status_code == 201, r.text
    run(in_tenant, handlers, submitted(tenant, 75))
    assert mail.sent == []
    run(in_tenant, handlers, submitted(tenant, 65))
    assert [e.to for e in mail.sent] == ["cal@example.test"]
    assert "65%" in mail.sent[0].text
    assert directory.calls[-1]["roles"] == [ROLE]
    items = db_rows(tenant, "SELECT key FROM notifications.items")
    assert [i["key"] for i in items] == [f"custom:{r.json()['id']}"]
    # Another location is out of scope.
    run(in_tenant, handlers, submitted(tenant, 10, location_id="f" * 32))
    assert len(mail.sent) == 1


def test_failed_question_trigger(api, tenant, in_tenant, setup):
    _, mail, handlers = setup
    api.client.post(
        "/api/notifications/custom-notifications",
        json={
            "name": "Door failed",
            "feature": "audits",
            "trigger": {"type": "failed_question", "questionIds": ["d" * 32]},
            "recipients": {"users": [BOB]},
            "channels": ["email"],
        },
        headers=api.as_user(tenant, ADMIN),
    )
    run(in_tenant, handlers, submitted(tenant, 95, failed_questions=[]))
    assert mail.sent == []
    run(in_tenant, handlers, submitted(tenant, 95))
    assert [e.to for e in mail.sent] == ["bob@example.test"]


def test_without_mail_the_email_is_logged_failed(api, tenant, in_tenant, db_rows):
    handlers = make_handlers(Notifier(Platform(Directory()), Sender(None), ORIGIN))
    run(in_tenant, handlers, action(tenant))
    statuses = {d["channel"]: d["status"] for d in deliveries(db_rows, tenant)}
    assert statuses == {"email": "failed", "in_app": "delivered"}
