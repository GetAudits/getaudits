"""The notifications sweeper: action copies, overdue days, escalations, 90-day expiry (006 T25;
FR-006-35, 36; plan A13)."""

from datetime import timedelta

import pytest
from getaudits_notifications.consumer_app import make_handlers
from getaudits_notifications.internal import Platform
from getaudits_notifications.notices import Notifier
from getaudits_notifications.send import Sender
from getaudits_notifications.sweep import sweep_tenant, tenants_with_work
from getaudits_shared.events import Event
from getaudits_shared.ids import new_id

from .conftest import NOW

ORIGIN = "https://app.example.test"
LEAD, BOSS = "5" * 32, "6" * 32
LOCATION = "b" * 32
ADMIN = (
    "notification_setting:portal:view",
    "notification_setting:portal:create",
)


class People:
    async def call(self, op, tenant_id, **args):
        names = {LEAD: "Lee Lead", BOSS: "Bea Boss"}
        return [
            {"id": u, "name": names[u], "email": f"{names[u].split()[0].lower()}@example.test"}
            for u in args.get("users") or []
            if u in names
        ]


class Mail:
    def __init__(self) -> None:
        self.sent: list = []

    def send(self, email) -> str:
        self.sent.append(email)
        return f"m{len(self.sent)}"


@pytest.fixture
def notifier():
    return Notifier(Platform(People()), Sender(Mail()), ORIGIN)


def changed(tenant, action_id, at, status="open", due=None, **over) -> Event:
    data = {
        "action_id": action_id,
        "number": "ACT-000004",
        "title": "Fix the gate",
        "status": status,
        "archived": False,
        "due_at": (due or NOW - timedelta(days=5)).isoformat(),
        "time_zone": "Europe/London",
        "company_id": "a" * 32,
        "location_id": LOCATION,
        "location_name": "Site One",
        "checklist_id": "c" * 32,
        "assignees": [],
        "change": "reminder",
        "user_id": None,
        **over,
    }
    return Event(
        id=new_id(), kind="action.changed", tenant_id=tenant, at=at, producer="actions", data=data
    )


def overdue_rule(api, tenant, days=3, escalation=None, scope=None) -> dict:
    body = {
        "name": "Overdue three days",
        "feature": "actions",
        "trigger": {"type": "overdue_days", "days": days},
        "scope": scope or {},
        "recipients": {"users": [LEAD]},
        "channels": ["in_app", "email"],
    }
    if escalation:
        body["escalation"] = escalation
    r = api.client.post(
        "/api/notifications/custom-notifications", json=body, headers=api.as_user(tenant, ADMIN)
    )
    assert r.status_code == 201, r.text
    return r.json()


def test_copies_follow_events_and_only_status_changes_move_them(
    tenant, in_tenant, db_rows, notifier
):
    handlers = make_handlers(notifier)
    action_id = new_id()
    first = changed(tenant, action_id, NOW - timedelta(days=4))
    in_tenant(tenant, lambda cur: handlers["action.changed"](cur, first))
    same = changed(tenant, action_id, NOW - timedelta(days=2), title="Fix the gate now")
    in_tenant(tenant, lambda cur: handlers["action.changed"](cur, same))
    copy = db_rows(tenant, "SELECT title, status, moved_at FROM notifications.action_copies")[0]
    assert copy["title"] == "Fix the gate now" and copy["moved_at"] == NOW - timedelta(days=4)
    moved = changed(tenant, action_id, NOW - timedelta(days=1), status="in_progress")
    in_tenant(tenant, lambda cur: handlers["action.changed"](cur, moved))
    # An older event arriving late changes nothing.
    in_tenant(tenant, lambda cur: handlers["action.changed"](cur, first))
    copy = db_rows(tenant, "SELECT status, moved_at FROM notifications.action_copies")[0]
    assert copy == {"status": "in_progress", "moved_at": NOW - timedelta(days=1)}


def test_overdue_days_tell_once_then_escalate_after_hours(
    api, tenant, in_tenant, db_rows, notifier
):
    rule = overdue_rule(api, tenant, escalation={"afterHours": 24, "recipients": {"users": [BOSS]}})
    handlers = make_handlers(notifier)
    late, early = new_id(), new_id()
    # Due five days ago, last moved four days ago: overdue by more than three days.
    ev = changed(tenant, late, NOW - timedelta(days=4))
    in_tenant(tenant, lambda cur: handlers["action.changed"](cur, ev))
    # Due one day ago: not yet.
    ev2 = changed(tenant, early, NOW - timedelta(days=4), due=NOW - timedelta(days=1))
    in_tenant(tenant, lambda cur: handlers["action.changed"](cur, ev2))

    assert tenant in in_tenant(tenant, lambda cur: tenants_with_work(cur, NOW))
    in_tenant(tenant, lambda cur: sweep_tenant(notifier, cur, NOW))
    emails = sorted(e.to for e in notifier.sender.mail.sent)
    # Fired two days ago (due + 3 days), no move since: escalated too.
    assert emails == ["bea@example.test", "lee@example.test"]
    keys = db_rows(tenant, "SELECT DISTINCT key, event_id FROM notifications.deliveries")
    assert {k["key"] for k in keys} == {f"custom:{rule['id']}"}
    assert {k["event_id"][:3] for k in keys} == {"od-", "es-"}
    # Running again sends nothing more.
    in_tenant(tenant, lambda cur: sweep_tenant(notifier, cur, NOW + timedelta(minutes=15)))
    assert len(notifier.sender.mail.sent) == 2


def test_escalation_waits_while_the_action_moved_recently(api, tenant, in_tenant, notifier):
    overdue_rule(api, tenant, escalation={"afterHours": 48, "recipients": {"users": [BOSS]}})
    handlers = make_handlers(notifier)
    action_id = new_id()
    ev = changed(tenant, action_id, NOW - timedelta(days=6))
    in_tenant(tenant, lambda cur: handlers["action.changed"](cur, ev))
    moved = changed(tenant, action_id, NOW - timedelta(hours=10), status="in_progress")
    in_tenant(tenant, lambda cur: handlers["action.changed"](cur, moved))
    in_tenant(tenant, lambda cur: sweep_tenant(notifier, cur, NOW))
    assert [e.to for e in notifier.sender.mail.sent] == ["lee@example.test"]


def test_closed_out_of_scope_and_other_triggers_are_left_alone(api, tenant, in_tenant, notifier):
    overdue_rule(api, tenant, scope={"locationIds": ["f" * 32]})
    handlers = make_handlers(notifier)
    ev = changed(tenant, new_id(), NOW - timedelta(days=4))
    in_tenant(tenant, lambda cur: handlers["action.changed"](cur, ev))
    closed = changed(tenant, new_id(), NOW - timedelta(days=4), status="closed")
    in_tenant(tenant, lambda cur: handlers["action.changed"](cur, closed))
    in_tenant(tenant, lambda cur: sweep_tenant(notifier, cur, NOW))
    assert notifier.sender.mail.sent == []


def test_items_older_than_90_days_are_removed(tenant, in_tenant, db_rows, notifier):
    for age in (91, 89):
        db_rows(
            tenant,
            "INSERT INTO notifications.items (tenant_id, id, user_id, key, title, created_at)"
            " VALUES (%s, %s, %s, 'k', %s, %s)",
            (tenant, new_id(), LEAD, f"{age} days", NOW - timedelta(days=age)),
        )
    assert in_tenant(tenant, lambda cur: sweep_tenant(notifier, cur, NOW)) == 1
    left = db_rows(tenant, "SELECT title FROM notifications.items")
    assert left == [{"title": "89 days"}]
