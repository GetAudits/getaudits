from datetime import UTC, datetime, timedelta, timezone

import pytest
from getaudits_shared.timeutil import ensure_utc, to_zone, utc_now, validate_timezone


def test_utc_now_is_aware_utc():
    assert utc_now().utcoffset() == timedelta(0)


def test_naive_datetime_rejected():
    with pytest.raises(ValueError, match="naive"):
        ensure_utc(datetime(2026, 1, 1, 9, 0))


def test_ensure_utc_converts():
    value = datetime(2026, 1, 1, 14, 30, tzinfo=timezone(timedelta(hours=5, minutes=30)))
    assert ensure_utc(value) == datetime(2026, 1, 1, 9, 0, tzinfo=UTC)


def test_to_zone_kolkata():
    shown = to_zone(datetime(2026, 1, 1, 9, 0, tzinfo=UTC), "Asia/Kolkata")
    assert (shown.hour, shown.minute) == (14, 30)


def test_to_zone_london_follows_dst():
    winter = to_zone(datetime(2026, 1, 15, 9, 0, tzinfo=UTC), "Europe/London")
    summer = to_zone(datetime(2026, 7, 15, 9, 0, tzinfo=UTC), "Europe/London")
    assert winter.hour == 9
    assert summer.hour == 10


@pytest.mark.parametrize("bad", ["", "Mars/Base", "../etc/passwd", "/UTC", "UTC\\x", "Asia/"])
def test_validate_timezone_rejects(bad):
    with pytest.raises(ValueError, match="unknown time zone"):
        validate_timezone(bad)


def test_validate_timezone_accepts():
    assert validate_timezone("Asia/Kolkata") == "Asia/Kolkata"
