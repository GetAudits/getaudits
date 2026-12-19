"""Recurrence, local windows and title suggestions (004 T5; FR-004-05, 06; BR-004-02, 05, 06;
AC-004-02; plan A3, A4)."""

from datetime import UTC, date, datetime, time

import pytest
from getaudits_schedules.recurrence import Rule, dates, suggest_title
from getaudits_shared.timeutil import local_window
from pydantic import ValidationError

D = date


def rule(**fields) -> Rule:
    return Rule.model_validate(fields)


@pytest.mark.parametrize(
    ("fields", "window", "expected"),
    [
        # once: only the start date
        (
            {"kind": "once", "start": D(2027, 1, 6)},
            (D(2027, 1, 1), D(2027, 1, 31)),
            [D(2027, 1, 6)],
        ),
        ({"kind": "once", "start": D(2027, 3, 6)}, (D(2027, 1, 1), D(2027, 1, 31)), []),
        # daily, every day and every third day
        (
            {"kind": "daily", "start": D(2027, 1, 4)},
            (D(2027, 1, 1), D(2027, 1, 8)),
            [D(2027, 1, d) for d in (4, 5, 6, 7, 8)],
        ),
        (
            {"kind": "daily", "interval": 3, "start": D(2027, 1, 1)},
            (D(2027, 1, 1), D(2027, 1, 10)),
            [D(2027, 1, d) for d in (1, 4, 7, 10)],
        ),
        # weekly on Monday and Wednesday every other week, counted from the start's week
        (
            {"kind": "weekly", "interval": 2, "weekdays": [0, 2], "start": D(2027, 1, 6)},
            (D(2027, 1, 1), D(2027, 1, 24)),
            [D(2027, 1, 6), D(2027, 1, 18), D(2027, 1, 20)],
        ),
        # monthly on the 31st: short months use their last day
        (
            {"kind": "monthly", "monthDay": 31, "start": D(2027, 1, 31)},
            (D(2027, 1, 1), D(2027, 4, 30)),
            [D(2027, 1, 31), D(2027, 2, 28), D(2027, 3, 31), D(2027, 4, 30)],
        ),
        # a day before the start in the first month is skipped
        (
            {"kind": "monthly", "monthDay": 10, "start": D(2027, 1, 15)},
            (D(2027, 1, 1), D(2027, 3, 31)),
            [D(2027, 2, 10), D(2027, 3, 10)],
        ),
        # monthly on the last Friday
        (
            {"kind": "monthly", "nth": -1, "weekday": 4, "start": D(2027, 1, 1)},
            (D(2027, 1, 1), D(2027, 3, 31)),
            [D(2027, 1, 29), D(2027, 2, 26), D(2027, 3, 26)],
        ),
        # every other month on the second Tuesday
        (
            {"kind": "monthly", "interval": 2, "nth": 2, "weekday": 1, "start": D(2027, 1, 1)},
            (D(2027, 1, 1), D(2027, 4, 30)),
            [D(2027, 1, 12), D(2027, 3, 9)],
        ),
        # yearly on 29 February: other years use 28 February
        (
            {"kind": "yearly", "start": D(2028, 2, 29)},
            (D(2028, 1, 1), D(2031, 12, 31)),
            [D(2028, 2, 29), D(2029, 2, 28), D(2030, 2, 28), D(2031, 2, 28)],
        ),
        (
            {"kind": "yearly", "interval": 2, "month": 6, "monthDay": 1, "start": D(2027, 1, 1)},
            (D(2027, 1, 1), D(2031, 12, 31)),
            [D(2027, 6, 1), D(2029, 6, 1), D(2031, 6, 1)],
        ),
        # end on a date
        (
            {"kind": "daily", "start": D(2027, 1, 1), "end": "until", "until": D(2027, 1, 3)},
            (D(2027, 1, 1), D(2027, 1, 10)),
            [D(2027, 1, 1), D(2027, 1, 2), D(2027, 1, 3)],
        ),
        # end after n dates (BR-004-05)
        (
            {
                "kind": "weekly",
                "weekdays": [0, 3],
                "start": D(2027, 1, 4),
                "end": "count",
                "count": 3,
            },
            (D(2027, 1, 1), D(2027, 2, 28)),
            [D(2027, 1, 4), D(2027, 1, 7), D(2027, 1, 11)],
        ),
        # the count runs from the start, not from the window
        (
            {
                "kind": "weekly",
                "weekdays": [0, 3],
                "start": D(2027, 1, 4),
                "end": "count",
                "count": 3,
            },
            (D(2027, 1, 8), D(2027, 2, 28)),
            [D(2027, 1, 11)],
        ),
        # an empty or reversed window
        ({"kind": "daily", "start": D(2027, 1, 1)}, (D(2027, 1, 5), D(2027, 1, 4)), []),
    ],
)
def test_dates(fields, window, expected):
    assert dates(rule(**fields), *window) == expected


@pytest.mark.parametrize(
    "fields",
    [
        {"kind": "hourly", "start": D(2027, 1, 1)},
        {"kind": "daily", "interval": 0, "start": D(2027, 1, 1)},
        {"kind": "daily", "interval": 100, "start": D(2027, 1, 1)},
        {"kind": "weekly", "start": D(2027, 1, 1)},
        {"kind": "weekly", "weekdays": [7], "start": D(2027, 1, 1)},
        {"kind": "monthly", "start": D(2027, 1, 1)},
        {"kind": "monthly", "monthDay": 5, "nth": 1, "weekday": 0, "start": D(2027, 1, 1)},
        {"kind": "monthly", "nth": 5, "weekday": 0, "start": D(2027, 1, 1)},
        {"kind": "monthly", "nth": 1, "start": D(2027, 1, 1)},
        {"kind": "monthly", "monthDay": 32, "start": D(2027, 1, 1)},
        {"kind": "yearly", "month": 13, "monthDay": 1, "start": D(2027, 1, 1)},
        {"kind": "daily", "start": D(2027, 1, 5), "end": "until", "until": D(2027, 1, 4)},
        {"kind": "daily", "start": D(2027, 1, 5), "end": "until"},
        {"kind": "daily", "start": D(2027, 1, 5), "end": "count", "count": 0},
        {"kind": "daily", "start": D(2027, 1, 5), "end": "count"},
    ],
)
def test_invalid_rules_are_refused(fields):
    with pytest.raises(ValidationError):
        rule(**fields)


def utc(*parts: int) -> datetime:
    return datetime(*parts, tzinfo=UTC)


@pytest.mark.parametrize(
    ("day", "start", "zone", "starts"),
    [
        # Europe/London: ordinary days either side of the March change
        (D(2027, 3, 27), time(1, 30), "Europe/London", utc(2027, 3, 27, 1, 30)),
        (D(2027, 3, 29), time(1, 30), "Europe/London", utc(2027, 3, 29, 0, 30)),
        # 01:30 does not exist on 28 March 2027: the first valid time is 02:00 BST (AC-004-02)
        (D(2027, 3, 28), time(1, 30), "Europe/London", utc(2027, 3, 28, 1, 0)),
        # 01:30 happens twice on 31 October 2027: the first one counts (BST)
        (D(2027, 10, 31), time(1, 30), "Europe/London", utc(2027, 10, 31, 0, 30)),
        # America/New_York: 02:30 does not exist on 14 March 2027, so 03:00 EDT
        (D(2027, 3, 14), time(2, 30), "America/New_York", utc(2027, 3, 14, 7, 0)),
        (D(2027, 11, 7), time(1, 30), "America/New_York", utc(2027, 11, 7, 5, 30)),
        # Asia/Kolkata has no daylight saving
        (D(2027, 3, 28), time(9, 0), "Asia/Kolkata", utc(2027, 3, 28, 3, 30)),
        # Australia/Sydney, southern hemisphere: gap in October, repeat in April
        (D(2027, 10, 3), time(2, 30), "Australia/Sydney", utc(2027, 10, 2, 16, 0)),
        (D(2027, 4, 4), time(2, 30), "Australia/Sydney", utc(2027, 4, 3, 15, 30)),
        (D(2027, 1, 4), time(9, 0), "UTC", utc(2027, 1, 4, 9, 0)),
    ],
)
def test_local_window_follows_the_wall_clock(day, start, zone, starts):
    begin, end = local_window(day, start, 90, zone)
    assert begin == starts
    assert begin.tzinfo is UTC
    assert (end - begin).total_seconds() == 90 * 60


def test_window_may_end_the_next_day():
    begin, end = local_window(D(2027, 1, 4), time(22, 0), 6 * 60, "Europe/London")
    assert begin == utc(2027, 1, 4, 22, 0)
    assert end == utc(2027, 1, 5, 4, 0)


def test_local_window_refuses_an_unknown_zone():
    with pytest.raises(ValueError, match="unknown time zone"):
        local_window(D(2027, 1, 4), time(9, 0), 60, "Mars/Base")


@pytest.mark.parametrize(
    ("fields", "names", "expected"),
    [
        (
            {"kind": "weekly", "weekdays": [0], "start": D(2027, 1, 4)},
            ["Fire Safety"],
            "Weekly - Fire Safety - Mon 09:00",
        ),
        (
            {"kind": "weekly", "weekdays": [0, 2], "interval": 2, "start": D(2027, 1, 4)},
            ["Fire Safety"],
            "Every 2 weeks - Fire Safety - Mon, Wed 09:00",
        ),
        (
            {"kind": "daily", "start": D(2027, 1, 4)},
            ["Opening", "Closing"],
            "Daily - Opening +1 - 09:00",
        ),
        (
            {"kind": "monthly", "nth": -1, "weekday": 4, "start": D(2027, 1, 4)},
            ["Stock"],
            "Monthly - Stock - Last Fri 09:00",
        ),
        (
            {"kind": "monthly", "monthDay": 15, "start": D(2027, 1, 4)},
            ["Stock"],
            "Monthly - Stock - Day 15 09:00",
        ),
        (
            {"kind": "yearly", "start": D(2027, 6, 1)},
            ["Fire drill"],
            "Yearly - Fire drill - 1 Jun 09:00",
        ),
        (
            {"kind": "once", "start": D(2027, 1, 4)},
            ["Audit"],
            "Once - Audit - Mon 4 Jan 2027 09:00",
        ),
        ({"kind": "daily", "start": D(2027, 1, 4)}, [], "Daily - 09:00"),
    ],
)
def test_title_suggestion(fields, names, expected):
    """BR-004-06: "Frequency - Checklist - Day Time"."""
    assert suggest_title(rule(**fields), time(9, 0), names) == expected


def test_title_suggestion_fits_the_title_limit():
    title = suggest_title(rule(kind="daily", start=D(2027, 1, 4)), time(9, 0), ["x" * 300])
    assert len(title) <= 200
