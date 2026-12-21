"""Tenant AI usage for the month (feature 010 T2, T3; FR-010-04; plan A9).

Usage is counted in model tokens per calendar month in UTC. The allowance resets on the first
day of the next month. Each model call adds the tokens the model reported, in the same
transaction as what the call produced (T3). The first call that takes the month to 80 percent
or more queues one `ai.allowance_warning` event, which the notifications service sends to the
administrator who turned AI on (FR-010-04).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime

from getaudits_shared import outbox
from psycopg import AsyncCursor

WARN_AT = 0.8


def month_of(now: datetime) -> date:
    return now.astimezone(UTC).date().replace(day=1)


def next_month(month: date) -> date:
    return date(month.year + month.month // 12, month.month % 12 + 1, 1)


@dataclass(frozen=True)
class Usage:
    month: date
    used: int
    allowance: int
    requests: int
    warned_at: datetime | None

    @property
    def remaining(self) -> int:
        return max(0, self.allowance - self.used)

    @property
    def resets_at(self) -> datetime:
        return datetime.combine(next_month(self.month), datetime.min.time(), tzinfo=UTC)


async def read_usage(cur: AsyncCursor, now: datetime, allowance: int) -> Usage:
    """The tenant's usage this month (the tenant transaction is already set)."""
    month = month_of(now)
    await cur.execute(
        "SELECT input_tokens + output_tokens AS used, requests, warned_at"
        " FROM copilot.ai_usage WHERE month = %s",
        (month,),
    )
    row = await cur.fetchone()
    if row is None:
        return Usage(month, 0, allowance, 0, None)
    return Usage(month, row["used"], allowance, row["requests"], row["warned_at"])


async def record_usage(
    cur: AsyncCursor,
    now: datetime,
    allowance: int,
    *,
    input_tokens: int,
    output_tokens: int,
) -> Usage:
    """Add one model call's tokens to the month; queue the 80 percent warning once."""
    month = month_of(now)
    await cur.execute(
        "INSERT INTO copilot.ai_usage (tenant_id, month, input_tokens, output_tokens, requests)"
        " VALUES (current_setting('app.tenant_id'), %s, %s, %s, 1)"
        " ON CONFLICT (tenant_id, month) DO UPDATE SET"
        " input_tokens = copilot.ai_usage.input_tokens + EXCLUDED.input_tokens,"
        " output_tokens = copilot.ai_usage.output_tokens + EXCLUDED.output_tokens,"
        " requests = copilot.ai_usage.requests + 1"
        " RETURNING input_tokens + output_tokens AS used, requests, warned_at",
        (month, input_tokens, output_tokens),
    )
    row = await cur.fetchone()
    usage = Usage(month, row["used"], allowance, row["requests"], row["warned_at"])
    if usage.warned_at is None and usage.used >= allowance * WARN_AT:
        await cur.execute(
            "UPDATE copilot.ai_usage SET warned_at = %s WHERE month = %s AND warned_at IS NULL"
            " RETURNING warned_at",
            (now, month),
        )
        if await cur.fetchone() is not None:
            await cur.execute("SELECT accepted_by FROM copilot.ai_settings")
            settings = await cur.fetchone()
            await outbox.enqueue(
                cur,
                "copilot",
                "ai.allowance_warning",
                {
                    "used": usage.used,
                    "allowance": allowance,
                    "percent": min(100, round(100 * usage.used / allowance)),
                    "month": month.isoformat(),
                    "resets_at": usage.resets_at.isoformat(),
                    "administrator_id": settings["accepted_by"] if settings else None,
                },
                producer="copilot",
                at=now,
            )
        usage = Usage(month, usage.used, allowance, usage.requests, now)
    return usage
