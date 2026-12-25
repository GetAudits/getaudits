"""Emails before a free trial ends (022 T5; FR-022-05; AC-022-04)."""

import asyncio
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from getaudits_platform.trial_reminders import create_reminders_app, due_kind, message

LOOP = {"loop_factory": asyncio.SelectorEventLoop}
NOW = datetime(2027, 3, 1, 3, 30, tzinfo=UTC)
ENDS = datetime(2027, 3, 5, 15, 0, tzinfo=UTC)
ORIGIN = "https://app.example.test"


class Mail:
    def __init__(self) -> None:
        self.sent = []
        self.fail = False

    def send(self, email):
        if self.fail:
            raise RuntimeError("the sender is down")
        self.sent.append(email)


def _trial(api, db, ends: datetime = ENDS) -> tuple[str, str]:
    """A company that signed up, with its trial ending at `ends`; its id and Owner's email."""
    email = f"r{uuid.uuid4().hex[:10]}@example.test"
    r = api.client.post(
        "/api/platform/sign-up",
        json={
            "companyName": f"Rem {uuid.uuid4().hex[:8]}",
            "firstName": "Asha",
            "lastName": "Rao",
            "email": email,
        },
        headers={"X-Forwarded-For": f"10.{uuid.uuid4().int % 250}.{uuid.uuid4().int % 250}.7"},
    )
    assert r.status_code == 201, r.text
    with db.admin() as conn:
        tenant = conn.execute(
            "SELECT id FROM platform.tenants WHERE code = %s", (r.json()["companyCode"],)
        ).fetchone()[0]
        conn.execute(
            "UPDATE platform.tenant_plans SET expires_at = %s WHERE tenant_id = %s", (ends, tenant)
        )
    return tenant, email


def _run(db, mail, now: datetime, status: int = 200) -> dict:
    app = create_reminders_app(
        mail, ORIGIN, database_url=db.app_url, clock=lambda: now, open_timeout=5
    )
    with TestClient(app, backend_options=LOOP) as client:
        r = client.post("/events", json={"source": "aws.events"})
    assert r.status_code == status, r.text
    return r.json()


def _to(mail, email: str) -> list[str]:
    return [m.subject for m in mail.sent if m.to == email]


def test_each_email_goes_once_and_the_text_is_right(api, migrated_db):
    tenant, email = _trial(api, migrated_db)
    mail = Mail()
    for day in range(-1, 8):
        for _ in range(2):  # running twice a day sends once
            _run(migrated_db, mail, NOW + timedelta(days=day))
    assert _to(mail, email) == [
        "Your GetAudits free trial ends in 4 days",
        "Your GetAudits free trial ends tomorrow",
        "Your GetAudits free trial ends today",
    ]
    first = next(m for m in mail.sent if m.to == email)
    assert "Hello Asha Rao," in first.text and "5 Mar 2027" in first.text
    assert f"{ORIGIN}/configuration/billing" in first.text
    assert "nothing is deleted" in first.text
    with migrated_db.admin() as conn:
        logged = conn.execute(
            "SELECT count(*) FROM platform.activity_log WHERE tenant_id = %s"
            " AND action = 'trial_reminder'",
            (tenant,),
        ).fetchone()[0]
    assert logged == 3


def test_an_email_that_fails_is_sent_by_the_next_run(api, migrated_db):
    _, email = _trial(api, migrated_db)
    mail = Mail()
    mail.fail = True
    assert _run(migrated_db, mail, NOW, status=500)["failed"] >= 1
    mail.fail = False
    _run(migrated_db, mail, NOW + timedelta(days=1))
    assert _to(mail, email) == ["Your GetAudits free trial ends in 3 days"]


def test_a_tenant_that_chose_a_plan_gets_nothing(api, migrated_db):
    tenant, email = _trial(api, migrated_db)
    with migrated_db.admin() as conn:
        conn.execute(
            "UPDATE platform.tenant_plans SET source = 'provider', plan_code = 'starter'"
            " WHERE tenant_id = %s",
            (tenant,),
        )
    mail = Mail()
    _run(migrated_db, mail, NOW)
    assert _to(mail, email) == []


def test_without_a_sender_nothing_is_marked_as_sent(api, migrated_db):
    _, email = _trial(api, migrated_db)
    _run(migrated_db, None, NOW)
    mail = Mail()
    _run(migrated_db, mail, NOW)
    assert len(_to(mail, email)) == 1


@pytest.mark.parametrize(
    ("days", "kind"),
    [
        (5, None),
        (4, "four_days"),
        (2, "four_days"),
        (1, "one_day"),
        (0, "ended"),
        (-2, "ended"),
        (-3, None),
    ],
)
def test_the_reminder_due_by_days_left(days, kind):
    assert due_kind(ENDS, ENDS - timedelta(days=days)) == kind


def test_a_late_email_says_the_trial_has_ended():
    late = message(
        "ended",
        to="a@example.test",
        name="A",
        expires_at=ENDS,
        now=ENDS + timedelta(days=1),
        day="5 Mar 2027",
        origin=ORIGIN,
    )
    assert late.subject == "Your GetAudits free trial has ended"
    assert "ended on 5 Mar 2027" in late.text
