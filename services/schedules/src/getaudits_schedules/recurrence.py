"""Recurrence rules and title suggestions (004 plan A3; FR-004-05; BR-004-05, 06).

A rule gives dates only; the window on each date comes from `getaudits_shared.timeutil.
local_window` in each location's time zone (plan A4). Weekdays are 0 (Monday) to 6 (Sunday).
"""

import calendar
from collections.abc import Iterator
from datetime import date, time, timedelta
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator
from pydantic.alias_generators import to_camel

Kind = Literal["once", "daily", "weekly", "monthly", "yearly"]
End = Literal["never", "until", "count"]
TITLE_MAX = 200
DAY_NAMES = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
MONTH_NAMES = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
ORDINALS = {1: "1st", 2: "2nd", 3: "3rd", 4: "4th", -1: "Last"}
UNITS = {"daily": "days", "weekly": "weeks", "monthly": "months", "yearly": "years"}


class Rule(BaseModel):
    """How often a schedule repeats, from its start date."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")

    kind: Kind
    interval: int = Field(default=1, ge=1, le=99)
    start: date
    weekdays: list[int] = Field(default_factory=list, max_length=7)
    month_day: int | None = Field(default=None, ge=1, le=31)
    nth: int | None = None
    weekday: int | None = Field(default=None, ge=0, le=6)
    month: int | None = Field(default=None, ge=1, le=12)
    end: End = "never"
    until: date | None = None
    count: int | None = Field(default=None, ge=1, le=999)

    @model_validator(mode="after")
    def _check(self) -> "Rule":
        if any(d < 0 or d > 6 for d in self.weekdays):
            raise ValueError("weekdays run from 0 (Monday) to 6 (Sunday)")
        if self.kind == "weekly" and not self.weekdays:
            raise ValueError("a weekly rule needs at least one weekday")
        if self.kind == "monthly":
            by_day = self.month_day is not None
            by_nth = self.nth is not None or self.weekday is not None
            if by_day == by_nth:
                raise ValueError("a monthly rule needs a day of the month or an nth weekday")
            if by_nth and (self.nth not in ORDINALS or self.weekday is None):
                raise ValueError("an nth weekday needs nth 1 to 4 or -1 and a weekday")
        if self.kind == "yearly" and (self.month is None) != (self.month_day is None):
            raise ValueError("a yearly rule needs both month and day, or neither")
        if self.end == "until" and (self.until is None or self.until < self.start):
            raise ValueError("the end date must be on or after the start date")
        if self.end == "count" and self.count is None:
            raise ValueError("give how many dates the schedule makes")
        return self


def _clamped(year: int, month: int, day: int) -> date:
    return date(year, month, min(day, calendar.monthrange(year, month)[1]))


def _nth_weekday(year: int, month: int, nth: int, weekday: int) -> date:
    last = calendar.monthrange(year, month)[1]
    if nth == -1:
        day = date(year, month, last)
        return day - timedelta(days=(day.weekday() - weekday) % 7)
    first = date(year, month, 1)
    return first + timedelta(days=(weekday - first.weekday()) % 7 + 7 * (nth - 1))


def _add_months(start: date, months: int) -> tuple[int, int]:
    index = start.year * 12 + start.month - 1 + months
    return index // 12, index % 12 + 1


def _candidates(rule: Rule) -> Iterator[date]:
    """Every date of the rule from its start, in order, without an end."""
    start, step = rule.start, rule.interval
    if rule.kind == "once":
        yield start
        return
    if rule.kind == "daily":
        day = start
        while True:
            yield day
            day += timedelta(days=step)
    if rule.kind == "weekly":
        monday = start - timedelta(days=start.weekday())
        days = sorted(set(rule.weekdays))
        while True:
            for weekday in days:
                day = monday + timedelta(days=weekday)
                if day >= start:
                    yield day
            monday += timedelta(weeks=step)
    months = 0
    while True:
        if rule.kind == "monthly":
            year, month = _add_months(start, months)
            if rule.month_day is not None:
                day = _clamped(year, month, rule.month_day)
            else:
                assert rule.nth is not None and rule.weekday is not None  # noqa: S101  (validated)
                day = _nth_weekday(year, month, rule.nth, rule.weekday)
            months += step
        else:  # yearly
            year = start.year + months
            day = _clamped(year, rule.month or start.month, rule.month_day or start.day)
            months += step
        if day >= start:
            yield day


def dates(rule: Rule, first: date, last: date) -> list[date]:
    """The rule's dates between first and last, inclusive. An end after n dates counts from the
    rule's start, not from `first` (BR-004-05)."""
    out: list[date] = []
    if first > last:
        return out
    stop = min(last, rule.until) if rule.end == "until" and rule.until else last
    for made, day in enumerate(_candidates(rule), start=1):
        if day > stop:
            break
        if rule.end == "count" and rule.count is not None and made > rule.count:
            break
        if day >= first:
            out.append(day)
    return out


def _frequency(rule: Rule) -> str:
    if rule.kind == "once":
        return "Once"
    if rule.interval > 1:
        return f"Every {rule.interval} {UNITS[rule.kind]}"
    return rule.kind.capitalize()


def _day(rule: Rule) -> str:
    start = rule.start
    if rule.kind == "once":
        return (
            f"{DAY_NAMES[start.weekday()]} {start.day} {MONTH_NAMES[start.month - 1]} {start.year}"
        )
    if rule.kind == "weekly":
        return ", ".join(DAY_NAMES[d] for d in sorted(set(rule.weekdays)))
    if rule.kind == "monthly":
        if rule.month_day is not None:
            return f"Day {rule.month_day}"
        assert rule.nth is not None and rule.weekday is not None  # noqa: S101  (validated)
        return f"{ORDINALS[rule.nth]} {DAY_NAMES[rule.weekday]}"
    if rule.kind == "yearly":
        month = rule.month or start.month
        return f"{rule.month_day or start.day} {MONTH_NAMES[month - 1]}"
    return ""


def suggest_title(rule: Rule, start_time: time, checklist_names: list[str]) -> str:
    """ "Frequency - Checklist - Day Time", for example "Weekly - Fire Safety - Mon 09:00"."""
    when = " ".join(p for p in (_day(rule), start_time.strftime("%H:%M")) if p)
    parts = [_frequency(rule)]
    if checklist_names:
        extra = len(checklist_names) - 1
        parts.append(checklist_names[0] + (f" +{extra}" if extra else ""))
    parts.append(when)
    title = " - ".join(parts)
    if len(title) <= TITLE_MAX:
        return title
    # Shorten the checklist name, never the frequency or the time.
    head, tail = parts[0], parts[-1]
    room = TITLE_MAX - len(head) - len(tail) - 6
    return f"{head} - {parts[1][: max(room - 3, 0)]}... - {tail}"
