"""SES events to the delivery log (006 T24; FR-006-37; BR-006-07; plan A19).

SES publishes the events of the notifications configuration set to an SNS topic, which feeds an
SQS queue; its event source invokes this function, and the Lambda Web Adapter posts the batch to
/events. Each email was sent tagged with its delivery id and tenant id (`send.py`), so an event
updates exactly that delivery inside that tenant's transaction:

- Delivery: `sent` becomes `delivered`;
- Bounce: a permanent bounce marks the delivery `bounced` and stops email to the address for 30
  days; a transient bounce only notes the reason;
- Complaint: the reason is noted and the address is suppressed for 30 days;
- Reject or Rendering Failure: `failed` with the reason.

An event without our tags (for example a test email sent from the console) is ignored. A record
that cannot be read, or a database error, is reported back so SQS delivers it again and finally
moves it to the dead-letter queue.

    uvicorn getaudits_notifications.ses_app:app
        GETAUDITS_DATABASE_URL    the notifications_app connection
"""

from __future__ import annotations

import json
import logging
import os
import re
from collections.abc import Callable, Mapping, Sequence
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from typing import Any

from fastapi import FastAPI, Request
from getaudits_shared.db import make_pool, tenant_transaction
from getaudits_shared.timeutil import utc_now
from psycopg import AsyncCursor
from psycopg_pool import AsyncConnectionPool

log = logging.getLogger("getaudits_notifications.ses")
SUPPRESS_FOR = timedelta(days=30)
_ID = re.compile(r"^[0-9a-f]{32}$")
OPEN_TIMEOUT_SECONDS = 20.0


def _tag(mail: Mapping[str, Any], name: str) -> str | None:
    values = (mail.get("tags") or {}).get(name) or []
    value = values[0] if isinstance(values, list) and values else None
    return value if isinstance(value, str) and _ID.match(value) else None


def parse(body: str) -> dict[str, Any]:
    """The SES event from an SQS body: an SNS notification holding it, or the event itself."""
    raw = json.loads(body)
    if isinstance(raw, dict) and raw.get("Type") == "Notification" and "Message" in raw:
        raw = json.loads(raw["Message"])
    if not isinstance(raw, dict):
        raise ValueError("not an SES event")
    return raw


async def _suppress(
    cur: AsyncCursor, tenant_id: str, addresses: list[str], reason: str, now: datetime
) -> None:
    for address in {a.strip().lower() for a in addresses if a and a.strip()}:
        await cur.execute(
            "INSERT INTO notifications.suppressions (tenant_id, address, reason, until, updated_at)"
            " VALUES (%s, %s, %s, %s, %s) ON CONFLICT (tenant_id, address) DO UPDATE SET"
            " reason = EXCLUDED.reason, until = GREATEST(notifications.suppressions.until,"
            " EXCLUDED.until), updated_at = EXCLUDED.updated_at",
            (tenant_id, address[:320], reason, now + SUPPRESS_FOR, now),
        )


async def _update(
    cur: AsyncCursor, delivery_id: str, status: str | None, reason: str | None, now: datetime
) -> None:
    await cur.execute(
        "UPDATE notifications.deliveries SET status = COALESCE(%s, status),"
        " reason = COALESCE(%s, reason), updated_at = %s WHERE id = %s AND channel = 'email'",
        (status, reason[:500] if reason else None, now, delivery_id),
    )


async def apply(cur: AsyncCursor, tenant_id: str, delivery_id: str, event: dict, now: datetime):
    kind = event.get("eventType") or event.get("notificationType")
    if kind == "Delivery":
        await cur.execute(
            "UPDATE notifications.deliveries SET status = 'delivered', updated_at = %s"
            " WHERE id = %s AND channel = 'email' AND status = 'sent'",
            (now, delivery_id),
        )
    elif kind == "Bounce":
        bounce = event.get("bounce") or {}
        addresses = [r.get("emailAddress", "") for r in bounce.get("bouncedRecipients") or []]
        detail = "; ".join(
            filter(None, [r.get("diagnosticCode") for r in bounce.get("bouncedRecipients") or []])
        )
        reason = f"{bounce.get('bounceType', 'Bounce')} bounce" + (f": {detail}" if detail else "")
        if bounce.get("bounceType") == "Permanent":
            await _update(cur, delivery_id, "bounced", reason, now)
            await _suppress(cur, tenant_id, addresses, "bounce", now)
        else:
            await _update(cur, delivery_id, None, reason, now)
    elif kind == "Complaint":
        complaint = event.get("complaint") or {}
        addresses = [r.get("emailAddress", "") for r in complaint.get("complainedRecipients") or []]
        await _update(cur, delivery_id, None, "The recipient marked the email as spam", now)
        await _suppress(cur, tenant_id, addresses, "complaint", now)
    elif kind in ("Reject", "Rendering Failure"):
        detail = (event.get("reject") or event.get("failure") or {}).get("reason") or kind
        await _update(cur, delivery_id, "failed", str(detail), now)


async def handle_records(
    pool: AsyncConnectionPool,
    records: Sequence[Mapping[str, Any]],
    clock: Callable[[], datetime] = utc_now,
) -> list[str]:
    """Apply a batch; returns the message ids to deliver again."""
    failed: list[str] = []
    for record in records:
        message_id = str(record.get("messageId", ""))
        try:
            event = parse(str(record.get("body", "")))
            mail = event.get("mail") or {}
            delivery_id, tenant_id = _tag(mail, "delivery_id"), _tag(mail, "tenant_id")
            if delivery_id is None or tenant_id is None:
                continue
            async with tenant_transaction(pool, tenant_id) as cur:
                await apply(cur, tenant_id, delivery_id, event, clock())
        except Exception:
            log.exception("SES event in message %s failed", message_id)
            failed.append(message_id)
    return failed


def create_ses_app(
    *,
    database_url: str | None = None,
    pool_factory: Callable[[str], AsyncConnectionPool] | None = None,
    clock: Callable[[], datetime] = utc_now,
    open_timeout: float = OPEN_TIMEOUT_SECONDS,
) -> FastAPI:
    url = database_url if database_url is not None else os.environ.get("GETAUDITS_DATABASE_URL", "")
    factory = pool_factory or (lambda u: make_pool(conninfo=u, min_size=1, max_size=2))

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        pool = factory(url)
        await pool.open(wait=True, timeout=open_timeout)
        app.state.pool = pool
        try:
            yield
        finally:
            await pool.close()

    app = FastAPI(
        title="GetAudits notifications SES events", docs_url=None, redoc_url=None, lifespan=lifespan
    )

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/events")
    async def consume(request: Request) -> dict[str, list[dict[str, str]]]:
        body = await request.json()
        records = body.get("Records", []) if isinstance(body, dict) else []
        failed = await handle_records(request.app.state.pool, records, clock)
        return {"batchItemFailures": [{"itemIdentifier": m} for m in failed]}

    return app


app = create_ses_app()
