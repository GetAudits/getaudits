"""Overdue approval levels (009 T3; FR-009-07; plan A6).

Every 15 minutes the sweeper asks which tenants have a pending approval whose level passed its
due time without a notice yet (`workflows.tenants_with_overdue`), then, in each tenant's own
transaction, marks each such level and sends `approval.started` with the change `overdue`, so
notifications tells the level's approvers once. A new level clears the mark.
"""

from __future__ import annotations

from datetime import datetime

from psycopg import AsyncCursor

from getaudits_workflows import engine

BATCH = 500


async def tenants_with_overdue(cur: AsyncCursor, now: datetime) -> list[str]:
    await cur.execute("SELECT workflows.tenants_with_overdue(%s) AS tenant", (now,))
    return [row["tenant"] for row in await cur.fetchall()]


async def sweep_tenant(cur: AsyncCursor, now: datetime) -> int:
    await cur.execute(
        "SELECT * FROM workflows.approvals WHERE status = 'pending' AND level_due_at <= %s"
        " AND notified_overdue_at IS NULL ORDER BY level_due_at, id LIMIT %s FOR UPDATE",
        (now, BATCH),
    )
    rows = list(await cur.fetchall())
    for row in rows:
        await cur.execute(
            "UPDATE workflows.approvals SET notified_overdue_at = %s, updated_at = %s"
            " WHERE id = %s",
            (now, now, row["id"]),
        )
        await engine.write_log(
            cur,
            row["tenant_id"],
            "overdue",
            row["id"],
            {"level": row["current_level"], "dueAt": row["level_due_at"].isoformat()},
        )
        await engine.level_event(cur, row, "overdue", now)
    return len(rows)
