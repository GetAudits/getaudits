"""One reminder, two days before an invitation ends (feature 033 T2; FR-033-09).

A daily rule runs this. Only a hash of each link is kept, so a reminder carries a new link, and
the old one stops working. When the email cannot be sent the change is undone, the old link still
works, and the next run tries again.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta
from typing import Any

from getaudits_shared.activity import write_activity
from getaudits_shared.sweeper import Sweep
from psycopg import AsyncCursor

from getaudits_joining import emails, repo
from getaudits_joining.access import Tools
from getaudits_joining.invite import entity, seen

log = logging.getLogger("getaudits_joining.remind")
BEFORE = timedelta(days=2)
BATCH = 200


async def tenants_to_remind(cur: AsyncCursor, now: datetime) -> list[str]:
    await cur.execute("SELECT joining.tenants_to_remind(%s) AS tenant", (now,))
    return [row["tenant"] for row in await cur.fetchall()]


def make_sweep(tools: Tools) -> Sweep:
    async def sweep(cur: AsyncCursor, now: datetime) -> int:
        if tools.mail is None:
            log.warning("reminders are off: no email sender is set")
            return 0
        if not (await repo.settings(cur))["remind"]:
            return 0
        await cur.execute(
            "SELECT * FROM joining.invitations WHERE state = 'waiting' AND sent_at IS NOT NULL"
            " AND reminded_at IS NULL AND ends_at > %s AND ends_at <= %s"
            " ORDER BY ends_at, id LIMIT %s FOR UPDATE SKIP LOCKED",
            (now, now + BEFORE, BATCH),
        )
        return sum([await _remind(cur, tools, row, now) for row in await cur.fetchall()])

    return sweep


async def _remind(cur: AsyncCursor, tools: Tools, row: dict[str, Any], now: datetime) -> int:
    assert tools.mail is not None  # noqa: S101  (checked by the caller; for the type checker)
    link, secret = tools.links.new(row["tenant_id"])
    try:
        async with cur.connection.transaction():
            await repo.update(
                cur, row["id"], {"secret_hash": secret, "reminded_at": now, "updated_at": now}
            )
            await write_activity(
                cur,
                tenant_id=row["tenant_id"],
                user_id=None,
                user_name="GetAudits",
                action="remind",
                entity_type=entity(row["kind"]),
                entity_id=row["id"],
                before=None,
                after=seen(row, "waiting"),
                request_id=f"remind-{row['id'][:8]}",
                schema="joining",
            )
            await asyncio.to_thread(tools.mail.send, emails.invitation(row, link, reminder=True))
    except Exception as exc:
        log.error("invitation %s was not reminded: %s", row["id"], type(exc).__name__)
        return 0
    return 1
