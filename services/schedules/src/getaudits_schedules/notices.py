"""`occurrence.changed` events for notifications (006 T3; FR-006-34; plan A2, A13).

Reasons: `skipped` (sent by the skip route in the same transaction as the skip), `missed`
(sent by the timed sweeper once an occurrence's window and late period are over) and
`completed` (sent by the consumer when a submitted audit completes the occurrence, so its
assignees hear of the audit; 006 T24). The payload
carries what a notification needs to name the occurrence and its people without calling back:
schedule, location, company, checklist, assignees, window and time zone.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from getaudits_shared import outbox
from psycopg import AsyncCursor

PRODUCER = "schedules"
KIND = "occurrence.changed"
MISSED_BATCH = 500


def occurrence_data(row: dict[str, Any], reason: str) -> dict[str, Any]:
    return {
        "reason": reason,
        "occurrence_id": row["id"],
        "schedule_id": row["schedule_id"],
        "schedule_title": row["title"],
        "location_id": row["location_id"],
        "location_name": row["location_name"],
        "company_id": row["company_id"],
        "company_name": row["company_name"],
        "checklist_id": row["checklist_id"],
        "checklist_name": row["checklist_name"],
        "assignee_ids": list(row["assignee_ids"] or []),
        "starts_at": row["starts_at"].isoformat(),
        "ends_at": row["ends_at"].isoformat(),
        "time_zone": row["time_zone"],
    }


async def send_skipped(
    cur: AsyncCursor, row: dict[str, Any], *, by_user_id: str, by_user_name: str
) -> None:
    data = occurrence_data(row, "skipped")
    data |= {
        "skip_reason": row["skip_reason"],
        "by_user_id": by_user_id,
        "by_user_name": by_user_name,
    }
    await outbox.enqueue(cur, "schedules", KIND, data, producer=PRODUCER)


async def send_completed(
    cur: AsyncCursor, occurrence_id: str, *, audit_id: str, report_no: str | None, by_user_id: str
) -> None:
    """`completed` for an occurrence a submitted audit just completed (current tenant)."""
    await cur.execute(
        "SELECT o.id, o.schedule_id, s.title, o.location_id, o.location_name, o.company_id,"
        " o.company_name, o.checklist_id, o.checklist_name, o.assignee_ids, o.starts_at,"
        " o.ends_at, o.time_zone"
        " FROM schedules.occurrences o JOIN schedules.schedules s ON s.id = o.schedule_id"
        " WHERE o.id = %s",
        (occurrence_id,),
    )
    row = await cur.fetchone()
    if row is None:
        return
    data = occurrence_data(row, "completed")
    data |= {"audit_id": audit_id, "report_no": report_no, "by_user_id": by_user_id}
    await outbox.enqueue(cur, "schedules", KIND, data, producer=PRODUCER)


async def tenants_with_missed(cur: AsyncCursor, now: datetime) -> list[str]:
    """Tenant ids with newly missed occurrences not sent yet (migration 0006), in id order."""
    await cur.execute("SELECT schedules.tenants_with_missed(%s) AS tenant", (now,))
    return [row["tenant"] for row in await cur.fetchall()]


async def sweep_missed(cur: AsyncCursor, now: datetime) -> int:
    """Send one `missed` event per newly missed occurrence in the current tenant; mark each.

    Same window as `tenants_with_missed`: missed in the last 24 hours, so older ones are never
    sent. Rows are claimed with SKIP LOCKED so two overlapping runs never send one twice.
    """
    await cur.execute(
        "SELECT o.id, o.schedule_id, s.title, o.location_id, o.location_name, o.company_id,"
        " o.company_name, o.checklist_id, o.checklist_name, o.assignee_ids, o.starts_at,"
        " o.ends_at, o.time_zone"
        " FROM schedules.occurrences o JOIN schedules.schedules s ON s.id = o.schedule_id"
        " WHERE o.status = 1 AND o.missed_notified_at IS NULL AND o.ends_at <= %(now)s"
        "   AND o.ends_at + make_interval(mins => s.late_minutes) <= %(now)s"
        "   AND o.ends_at + make_interval(mins => s.late_minutes)"
        "       > %(now)s - interval '24 hours'"
        " ORDER BY o.ends_at, o.id LIMIT %(limit)s FOR UPDATE OF o SKIP LOCKED",
        {"now": now, "limit": MISSED_BATCH},
    )
    rows = await cur.fetchall()
    for row in rows:
        await outbox.enqueue(
            cur, "schedules", KIND, occurrence_data(row, "missed"), producer=PRODUCER, at=now
        )
    if rows:
        await cur.execute(
            "UPDATE schedules.occurrences SET missed_notified_at = %s WHERE id = ANY(%s)",
            (now, [row["id"] for row in rows]),
        )
    return len(rows)
