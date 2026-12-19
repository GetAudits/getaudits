"""Due reminders (006 T10; plan A13).

Each run sends `action.changed` with change `due_soon` once per action due within the next 24
hours, and `overdue` once per action whose due time passed within the last 24 hours (older
ones are never sent, so a first run or a long outage does not flood anyone). Only open, in
progress and rejected actions that are not archived are reminded. Each reminder is marked with
the due date it was for, so a moved due date gets its own reminders. Rows are claimed with
SKIP LOCKED so two overlapping runs never send one twice.
"""

from __future__ import annotations

from datetime import datetime

from psycopg import AsyncCursor

from getaudits_actions.raising import Actor, send_changed
from getaudits_actions.routes.actions import assignees_of

BATCH = 500
SYSTEM = Actor(user_id=None, name="GetAudits")
DUE_SOON = (
    "SELECT a.* FROM actions.actions a"
    " WHERE a.status IN (1, 2, 4) AND NOT a.archived AND a.due_at IS NOT NULL"
    " AND a.due_at > %(now)s AND a.due_at <= %(now)s + interval '24 hours'"
    " AND a.due_soon_sent_for IS DISTINCT FROM a.due_at"
    " ORDER BY a.due_at, a.id LIMIT %(limit)s FOR UPDATE OF a SKIP LOCKED"
)
OVERDUE = (
    "SELECT a.* FROM actions.actions a"
    " WHERE a.status IN (1, 2, 4) AND NOT a.archived AND a.due_at IS NOT NULL"
    " AND a.due_at <= %(now)s AND a.due_at > %(now)s - interval '24 hours'"
    " AND a.overdue_sent_for IS DISTINCT FROM a.due_at"
    " ORDER BY a.due_at, a.id LIMIT %(limit)s FOR UPDATE OF a SKIP LOCKED"
)
MARK = {
    "due_soon": "UPDATE actions.actions SET due_soon_sent_for = due_at WHERE id = ANY(%s)",
    "overdue": "UPDATE actions.actions SET overdue_sent_for = due_at WHERE id = ANY(%s)",
}


async def tenants_with_reminders(cur: AsyncCursor, now: datetime) -> list[str]:
    """Tenant ids with a reminder to send (migration 0005), in id order."""
    await cur.execute("SELECT actions.tenants_with_reminders(%s) AS tenant", (now,))
    return [row["tenant"] for row in await cur.fetchall()]


async def sweep_reminders(cur: AsyncCursor, now: datetime) -> int:
    """Send the current tenant's reminders and mark each; the number sent."""
    sent = 0
    for change, query in (("due_soon", DUE_SOON), ("overdue", OVERDUE)):
        await cur.execute(query, {"now": now, "limit": BATCH})
        rows = await cur.fetchall()
        if not rows:
            continue
        people = await assignees_of(cur, [r["id"] for r in rows])
        for row in rows:
            await send_changed(cur, row, people[row["id"]], change, SYSTEM, {"reason": change})
        await cur.execute(MARK[change], ([r["id"] for r in rows],))
        sent += len(rows)
    return sent
