"""The one filter bar of every analytics page (007 T9; FR-007-01, 02, 04).

Filters travel in the page address as query parameters, so a filtered page can be bookmarked:

- `from`, `to`: audit dates (the date the audit belongs to in its location's time zone, as 005
  stores it), whole days; default the last 30 days ending today: the UTC date, or a later date
  (at most UTC+14) when the tenant already has audits dated after it, so an audit done after
  local midnight east of UTC is not left out; at most 366 days;
- `company`, `checklist`, `location`, `locationTag`: ids, repeated for several (any of them);
- `field`: `<custom field id>:<value>`, repeated; values of one field match any of them, and
  different fields must all match;
- `failedOnly`: `true` for audits with at least one failed answer (the recording's "Auto Fail");
- `personSeen`: ids of people seen, repeated for several (009 FR-009-26).
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Annotated

from fastapi import Depends, Request
from getaudits_shared.errors import ApiError

from getaudits_analytics.access import AnalyticsContext, Context

DEFAULT_DAYS = 30
MAX_DAYS = 366
MAX_IDS = 200
MAX_VALUE = 500
_ID = re.compile(r"^[0-9a-f]{32}$")
_TRUE = {"true": True, "1": True, "false": False, "0": False}


@dataclass(frozen=True)
class FieldFilter:
    field_id: str
    values: tuple[str, ...]


@dataclass(frozen=True)
class Filters:
    date_from: date
    date_to: date
    company_ids: tuple[str, ...] = ()
    checklist_ids: tuple[str, ...] = ()
    location_ids: tuple[str, ...] = ()
    location_tag_ids: tuple[str, ...] = ()
    fields: tuple[FieldFilter, ...] = ()
    failed_only: bool = False
    person_seen_ids: tuple[str, ...] = ()


def _refuse(message: str) -> ApiError:
    return ApiError(422, "invalid_filter", message)


def _ids(values: Sequence[str], name: str) -> tuple[str, ...]:
    out: list[str] = []
    for value in values:
        one = value.strip().lower()
        if not _ID.match(one):
            raise _refuse(f"{name} must be 32 character ids.")
        if one not in out:
            out.append(one)
    if len(out) > MAX_IDS:
        raise _refuse(f"At most {MAX_IDS} values for {name}.")
    return tuple(out)


def _date(value: str | None, name: str) -> date | None:
    if value is None or value == "":
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise _refuse(f"{name} must be a date (YYYY-MM-DD).") from None


def _fields(values: Sequence[str]) -> tuple[FieldFilter, ...]:
    by_field: dict[str, list[str]] = {}
    for raw in values:
        field_id, sep, value = raw.partition(":")
        field_id, value = field_id.strip().lower(), value.strip()
        if not sep or not _ID.match(field_id) or not value or len(value) > MAX_VALUE:
            raise _refuse("field must be <custom field id>:<value>.")
        chosen = by_field.setdefault(field_id, [])
        if value.lower() not in (v.lower() for v in chosen):
            chosen.append(value)
    if sum(len(v) for v in by_field.values()) > MAX_IDS:
        raise _refuse(f"At most {MAX_IDS} custom field values.")
    return tuple(FieldFilter(fid, tuple(vals)) for fid, vals in by_field.items())


def parse_filters(query: Mapping[str, Sequence[str]], today: date) -> Filters:
    """The filters from the query, or 422 `invalid_filter` naming what is wrong."""

    def one(name: str) -> str | None:
        values = query.get(name) or []
        if len(values) > 1:
            raise _refuse(f"{name} can be given once.")
        return values[0] if values else None

    date_to = _date(one("to"), "to") or today
    date_from = _date(one("from"), "from") or date_to - timedelta(days=DEFAULT_DAYS - 1)
    if date_from > date_to:
        raise _refuse("from must be on or before to.")
    if (date_to - date_from).days + 1 > MAX_DAYS:
        raise _refuse(f"A period is at most {MAX_DAYS} days.")
    failed = one("failedOnly")
    if failed is not None and failed.lower() not in _TRUE:
        raise _refuse("failedOnly must be true or false.")
    return Filters(
        date_from=date_from,
        date_to=date_to,
        company_ids=_ids(query.get("company") or [], "company"),
        checklist_ids=_ids(query.get("checklist") or [], "checklist"),
        location_ids=_ids(query.get("location") or [], "location"),
        location_tag_ids=_ids(query.get("locationTag") or [], "locationTag"),
        fields=_fields(query.get("field") or []),
        failed_only=_TRUE.get((failed or "false").lower(), False),
        person_seen_ids=_ids(query.get("personSeen") or [], "personSeen"),
    )


# The furthest time zone ahead of UTC (Pacific/Kiritimati).
LATEST_OFFSET = timedelta(hours=14)


def latest_local_date(now: datetime) -> date:
    """The latest calendar date any location can be on at `now`."""
    return (now.astimezone(UTC) + LATEST_OFFSET).date()


async def today_for(ctx: AnalyticsContext) -> date:
    """Today for the default range: the UTC date, or a later date some audit already has.

    A location east of UTC can be past midnight while UTC is not, so an audit done there
    belongs to tomorrow's UTC date. Ending the range on that date only when such an audit
    exists keeps every other user's range ending on their own today.
    """
    utc_today = ctx.now.astimezone(UTC).date()
    latest = latest_local_date(ctx.now)
    if latest == utc_today:
        return utc_today
    await ctx.cur.execute(
        "SELECT max(audit_date) AS d FROM analytics.audit_facts"
        " WHERE audit_date > %s AND audit_date <= %s",
        (utc_today, latest),
    )
    row = await ctx.cur.fetchone()
    return (row and row["d"]) or utc_today


async def filters_of(request: Request, ctx: Context) -> Filters:
    """FastAPI dependency: the request's filters; the Context is the route's own."""
    query = {key: request.query_params.getlist(key) for key in request.query_params}
    return parse_filters(query, await today_for(ctx))


FilterQuery = Annotated[Filters, Depends(filters_of)]
