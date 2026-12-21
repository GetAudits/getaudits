"""Tenant AI usage for the month (feature 010 T2, T3; FR-010-04; plan A9).

Usage is counted in model tokens per calendar month in UTC. The allowance resets on the first
day of the next month.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime

from psycopg import AsyncCursor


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
