"""Times are stored in UTC and shown in the location's IANA time zone (constitution Article 7)."""

from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def utc_now() -> datetime:
    return datetime.now(UTC)


def ensure_utc(value: datetime) -> datetime:
    """Return value in UTC. A naive datetime is rejected, never guessed."""
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("naive datetime is not allowed; pass a timezone-aware value")
    return value.astimezone(UTC)


def validate_timezone(name: str) -> str:
    if not isinstance(name, str) or not name or name.startswith(("/", ".")) or "\\" in name:
        raise ValueError(f"unknown time zone: {name!r}")
    try:
        ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError, OSError) as exc:
        raise ValueError(f"unknown time zone: {name!r}") from exc
    return name


def to_zone(value: datetime, tz_name: str) -> datetime:
    return ensure_utc(value).astimezone(ZoneInfo(validate_timezone(tz_name)))


def local_window(day: date, start: time, minutes: int, tz_name: str) -> tuple[datetime, datetime]:
    """A window that starts at a wall clock time in a time zone, as UTC start and end (004 A4,
    BR-004-02). A start that does not exist on a clock change day moves forward to the first
    valid time; one that happens twice uses the first. The end is `minutes` of real time later.
    """
    zone = ZoneInfo(validate_timezone(tz_name))
    wanted = datetime.combine(day, start)
    local = wanted.replace(tzinfo=zone, fold=0)
    begin = local.astimezone(UTC)
    if begin.astimezone(zone).replace(tzinfo=None) != wanted:
        # In a gap: the first instant whose local time is at or after the wanted time lies
        # between the two readings of the offset. Search it to the second.
        low = wanted.replace(tzinfo=zone, fold=1).astimezone(UTC)
        high = begin
        if low > high:
            low, high = high, low
        while (high - low) > timedelta(seconds=1):
            mid = low + (high - low) / 2
            if mid.astimezone(zone).replace(tzinfo=None) >= wanted:
                high = mid
            else:
                low = mid
        begin = high.replace(microsecond=0)
    return begin, begin + timedelta(minutes=minutes)
