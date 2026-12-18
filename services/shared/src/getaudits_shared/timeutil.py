"""Times are stored in UTC and shown in the location's IANA time zone (constitution Article 7)."""

from datetime import UTC, datetime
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
