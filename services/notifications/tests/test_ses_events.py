"""SES events update the delivery log and suppress bad addresses (006 T24; FR-006-37; BR-006-07)."""

import asyncio
import json
from datetime import UTC, datetime, timedelta

from getaudits_notifications.ses_app import create_ses_app
from getaudits_shared.ids import new_id

NOW = datetime(2027, 1, 6, 13, 0, tzinfo=UTC)


def add_delivery(db_rows, tenant: str, address: str = "ada@example.test") -> str:
    delivery_id = new_id()
    db_rows(
        tenant,
        "INSERT INTO notifications.deliveries (tenant_id, id, key, feature, name, recipient,"
        " channel, status, event_id) VALUES (%s, %s, 'distribution', 'reports', 'Rule', %s,"
        " 'email', 'sent', %s)",
        (tenant, delivery_id, address, new_id()),
    )
    return delivery_id


def record(tenant: str, delivery_id: str, event_type: str, **extra) -> dict:
    ses = {
        "eventType": event_type,
        "mail": {"tags": {"delivery_id": [delivery_id], "tenant_id": [tenant]}},
        **extra,
    }
    sns = {"Type": "Notification", "Message": json.dumps(ses)}
    return {"messageId": new_id(), "body": json.dumps(sns)}


def post(migrated_db, records: list[dict]) -> dict:
    from fastapi.testclient import TestClient
    from getaudits_shared.db import make_pool

    app = create_ses_app(
        database_url=migrated_db.app_url,
        pool_factory=lambda u: make_pool(conninfo=u, min_size=1, max_size=1),
        clock=lambda: NOW,
    )
    with TestClient(app, backend_options={"loop_factory": asyncio.SelectorEventLoop}) as client:
        r = client.post("/events", json={"Records": records})
        assert r.status_code == 200, r.text
        return r.json()


def status(db_rows, tenant: str, delivery_id: str) -> dict:
    return db_rows(
        tenant,
        "SELECT status, reason FROM notifications.deliveries WHERE id = %s",
        (delivery_id,),
    )[0]


def test_delivery_marks_delivered(migrated_db, db_rows, tenant):
    d = add_delivery(db_rows, tenant)
    assert post(migrated_db, [record(tenant, d, "Delivery")]) == {"batchItemFailures": []}
    assert status(db_rows, tenant, d)["status"] == "delivered"


def test_permanent_bounce_marks_bounced_and_suppresses_30_days(migrated_db, db_rows, tenant):
    d = add_delivery(db_rows, tenant)
    bounce = {
        "bounceType": "Permanent",
        "bouncedRecipients": [{"emailAddress": "Ada@Example.test", "diagnosticCode": "550 no"}],
    }
    post(migrated_db, [record(tenant, d, "Bounce", bounce=bounce)])
    row = status(db_rows, tenant, d)
    assert row["status"] == "bounced" and "550 no" in row["reason"]
    suppressed = db_rows(tenant, "SELECT address, reason, until FROM notifications.suppressions")
    assert [(s["address"], s["reason"]) for s in suppressed] == [("ada@example.test", "bounce")]
    assert suppressed[0]["until"] == NOW + timedelta(days=30)


def test_transient_bounce_only_notes_the_reason(migrated_db, db_rows, tenant):
    d = add_delivery(db_rows, tenant)
    bounce = {"bounceType": "Transient", "bouncedRecipients": [{"emailAddress": "a@b.test"}]}
    post(migrated_db, [record(tenant, d, "Bounce", bounce=bounce)])
    assert status(db_rows, tenant, d) == {"status": "sent", "reason": "Transient bounce"}
    assert db_rows(tenant, "SELECT address FROM notifications.suppressions") == []


def test_complaint_suppresses_and_reject_fails(migrated_db, db_rows, tenant):
    d1 = add_delivery(db_rows, tenant)
    d2 = add_delivery(db_rows, tenant, "bob@example.test")
    complaint = {"complainedRecipients": [{"emailAddress": "ada@example.test"}]}
    post(
        migrated_db,
        [
            record(tenant, d1, "Complaint", complaint=complaint),
            record(tenant, d2, "Reject", reject={"reason": "Bad content"}),
        ],
    )
    assert db_rows(tenant, "SELECT reason FROM notifications.suppressions") == [
        {"reason": "complaint"}
    ]
    assert status(db_rows, tenant, d2) == {"status": "failed", "reason": "Bad content"}


def test_untagged_ignored_unreadable_retried_and_tenants_kept_apart(migrated_db, db_rows, tenant):
    d = add_delivery(db_rows, tenant)
    untagged = {"messageId": "m1", "body": json.dumps({"eventType": "Delivery", "mail": {}})}
    broken = {"messageId": "m2", "body": "not json"}
    other_tenant = record(new_id(), d, "Delivery")
    result = post(migrated_db, [untagged, broken, other_tenant])
    assert result == {"batchItemFailures": [{"itemIdentifier": "m2"}]}
    # The other tenant's transaction cannot see this delivery: it stays `sent`.
    assert status(db_rows, tenant, d)["status"] == "sent"
