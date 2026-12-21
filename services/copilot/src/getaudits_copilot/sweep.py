"""Daily copilot sweep (feature 010 T8; FR-010-09, 12; plan A8, A15; spec Q7).

Once a day the sweeper asks which tenants have work (`copilot.tenants_with_sweep_work`), then,
in each tenant's own transaction:

- removes conversations untouched for 90 days, with their messages (FR-010-12). They are not
  business records (spec Q7), so removing them is allowed under article 4;
- deletes the uploaded files of conversions whose 24 hours have passed and marks them deleted
  (FR-010-09). A conversion that was drafted lost its files already; this catches the ones never
  drafted and those the AI service could not reach. The conversion row stays as the record;
- removes AI insights and Refresh counts from earlier days (T12, plan A14): a cache, not records.

In AWS the uploads bucket also expires `uploads/` after a day; the sweep keeps the record true and
cleans the local folder the same way.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from getaudits_shared.blobs import BlobStore
from psycopg import AsyncCursor

KEEP = timedelta(days=90)
BATCH = 500


async def tenants_with_work(cur: AsyncCursor, now: datetime) -> list[str]:
    await cur.execute("SELECT copilot.tenants_with_sweep_work(%s) AS tenant", (now,))
    return [row["tenant"] for row in await cur.fetchall()]


async def sweep_tenant(store: BlobStore | None, cur: AsyncCursor, now: datetime) -> int:
    await cur.execute(
        "DELETE FROM copilot.conversations WHERE id IN (SELECT id FROM copilot.conversations"
        " WHERE updated_at < %s ORDER BY updated_at, id LIMIT %s)",
        (now - KEEP, BATCH),
    )
    removed = cur.rowcount
    # 010 T12 (plan A14): insights and Refresh counts are kept for their day only.
    today = now.astimezone(UTC).date()
    await cur.execute("DELETE FROM copilot.insights WHERE day < %s", (today,))
    removed += cur.rowcount
    await cur.execute("DELETE FROM copilot.insight_refreshes WHERE day < %s", (today,))
    if store is None:
        # No uploads store, so no conversion could have files (Convert document answers 503).
        return removed
    await cur.execute(
        "SELECT id, files FROM copilot.conversions WHERE files_deleted_at IS NULL"
        " AND expires_at <= %s ORDER BY expires_at, id LIMIT %s FOR UPDATE",
        (now, BATCH),
    )
    rows = list(await cur.fetchall())
    for row in rows:
        for f in row["files"]:
            store.delete(f["key"])
        await cur.execute(
            "UPDATE copilot.conversions SET files_deleted_at = %s WHERE id = %s",
            (now, row["id"]),
        )
    return removed + len(rows)
