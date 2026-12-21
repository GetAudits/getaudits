"""Action schedules: their pattern and the sweep that raises their actions (009 T23; FR-009-29,
FR-009-30; AC-009-08; plan A14).

A schedule repeats daily, weekly on chosen ISO weekdays (1 Monday to 7 Sunday), or monthly on a
day (a short month uses its last day), from its start date to its optional end date, in its
location's time zone. Each due date's action is raised `lead_days` before it. The sweep claims a
due date by adding its `schedule_runs` row (primary key schedule and due date) before raising, so
the action is raised once however often or concurrently the sweeper runs. A due date already past
in the location is never raised: a first run or a long outage does not flood anyone with late
work, as with due reminders (006 plan A13).
"""

from __future__ import annotations

import calendar
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from psycopg import AsyncCursor

from getaudits_actions.platform import Platform
from getaudits_actions.raising import Actor, Draft, Place, raise_action
from getaudits_actions.schemas import Assignee

#: How far ahead the calendar and the "next due" look.
MAX_SPAN_DAYS = 400
WEEKDAY_NAMES = {1: "Mon", 2: "Tue", 3: "Wed", 4: "Thu", 5: "Fri", 6: "Sat", 7: "Sun"}
SCHEDULER = "Action schedule"


@dataclass(frozen=True)
class Pattern:
    frequency: str  # daily, weekly or monthly
    weekdays: tuple[int, ...]
    month_day: int | None
    start_date: date
    end_date: date | None

    @classmethod
    def of(cls, row: dict[str, Any]) -> Pattern:
        return cls(
            frequency=row["frequency"],
            weekdays=tuple(sorted(row["weekdays"] or [])),
            month_day=row["month_day"],
            start_date=row["start_date"],
            end_date=row["end_date"],
        )

    def matches(self, day: date) -> bool:
        if day < self.start_date or (self.end_date is not None and day > self.end_date):
            return False
        if self.frequency == "daily":
            return True
        if self.frequency == "weekly":
            return day.isoweekday() in self.weekdays
        last = calendar.monthrange(day.year, day.month)[1]
        return day.day == min(self.month_day or 1, last)

    def due_dates(self, first: date, last: date) -> Iterator[date]:
        """Due dates from `first` to `last`, both included, in order."""
        day = max(first, self.start_date)
        end = last if self.end_date is None else min(last, self.end_date)
        while day <= end:
            if self.matches(day):
                yield day
            day += timedelta(days=1)

    def next_due(self, today: date) -> date | None:
        return next(self.due_dates(today, today + timedelta(days=MAX_SPAN_DAYS)), None)

    def describe(self) -> str:
        """The pattern in words, for lists: "Daily", "Weekly on Mon, Thu", "Monthly on day 31"."""
        if self.frequency == "daily":
            return "Daily"
        if self.frequency == "weekly":
            return "Weekly on " + ", ".join(WEEKDAY_NAMES[d] for d in self.weekdays)
        return f"Monthly on day {self.month_day}"


def zone(name: str) -> ZoneInfo:
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo("UTC")


def today_in(time_zone: str, now: datetime) -> date:
    return now.astimezone(zone(time_zone)).date()


def due_at(day: date, time_zone: str) -> datetime:
    """An action due on a date is due by the end of that day at the location."""
    return datetime.combine(day, time(23, 59), tzinfo=zone(time_zone))


async def tenants_with_schedules(cur: AsyncCursor, now: datetime) -> list[str]:
    """Tenant ids with an active schedule that may be due (migration 0010), in id order."""
    await cur.execute("SELECT actions.tenants_with_schedules(%s) AS tenant", (now,))
    return [row["tenant"] for row in await cur.fetchall()]


async def _claim(cur: AsyncCursor, row: dict[str, Any], day: date) -> bool:
    """Adds the due date's run row; False when another run already has it."""
    await cur.execute(
        "INSERT INTO actions.schedule_runs (tenant_id, schedule_id, due_date)"
        " VALUES (%s, %s, %s) ON CONFLICT DO NOTHING RETURNING due_date",
        (row["tenant_id"], row["id"], day),
    )
    return await cur.fetchone() is not None


async def _mark(cur: AsyncCursor, row: dict[str, Any], day: date, **values: Any) -> None:
    await cur.execute(
        "UPDATE actions.schedule_runs SET action_id = %s, skipped = %s"
        " WHERE schedule_id = %s AND due_date = %s",
        (values.get("action_id"), values.get("skipped"), row["id"], day),
    )


async def raise_due(
    cur: AsyncCursor, platform: Platform, row: dict[str, Any], now: datetime
) -> int:
    """Raises the schedule's actions due from today to `lead_days` ahead; the number raised."""
    today = today_in(row["time_zone"], now)
    pattern = Pattern.of(row)
    raised = 0
    for day in pattern.due_dates(today, today + timedelta(days=row["lead_days"])):
        if not await _claim(cur, row, day):
            continue
        await cur.execute(
            "SELECT * FROM actions.configurations WHERE id = %s",
            (row["configuration_id"],),
        )
        configuration = await cur.fetchone()
        if configuration is None or configuration["status"] != 1:
            await _mark(cur, row, day, skipped="configuration_archived")
            continue
        assignees = [Assignee(user_id=a["user_id"], name=a["name"]) for a in row["assignees"]]
        result = await raise_action(
            cur,
            platform,
            tenant_id=row["tenant_id"],
            now=now,
            configuration=configuration,
            place=Place(
                company_id=row["company_id"],
                company_name=row["company_name"],
                location_id=row["location_id"],
                location_name=row["location_name"],
                time_zone=row["time_zone"],
            ),
            audit=None,
            draft=Draft(
                source="schedule",
                title=row["title"],
                description=row["description"],
                priority_id=row["priority_id"],
                due_at=due_at(day, row["time_zone"]),
                # None routes by the assignee rules, like any action (FR-009-30).
                assignees=assignees or None,
                schedule_id=row["id"],
                scheduled_for=day,
            ),
            actor=Actor(user_id=None, name=SCHEDULER),
            strict=False,
        )
        await _mark(cur, row, day, action_id=result.row["id"] if result.row else None)
        raised += 1 if result.row else 0
    return raised


def make_sweep(platform: Platform):
    """The sweep for one tenant: every active schedule, each locked while it is swept."""

    async def sweep(cur: AsyncCursor, now: datetime) -> int:
        await cur.execute(
            "SELECT * FROM actions.action_schedules WHERE status = 1"
            " ORDER BY id FOR UPDATE SKIP LOCKED"
        )
        total = 0
        for row in await cur.fetchall():
            total += await raise_due(cur, platform, row, now)
        return total

    return sweep
