"""The analytics filter bar as query parameters (007 T9; FR-007-01, 02, 04)."""

from datetime import date

import pytest
from getaudits_analytics.filters import FieldFilter, parse_filters
from getaudits_shared.errors import ApiError

TODAY = date(2027, 1, 31)
A, B = "a" * 32, "b" * 32


def code(query: dict) -> str:
    with pytest.raises(ApiError) as caught:
        parse_filters(query, TODAY)
    assert caught.value.status == 422
    return caught.value.code


def test_default_is_the_last_30_days_ending_today():
    f = parse_filters({}, TODAY)
    assert (f.date_from, f.date_to) == (date(2027, 1, 2), TODAY)
    assert f.company_ids == f.location_tag_ids == f.fields == ()
    assert f.failed_only is False


def test_every_filter_is_read():
    f = parse_filters(
        {
            "from": ["2026-12-01"],
            "to": ["2026-12-31"],
            "company": [A],
            "checklist": [B, B.upper()],
            "location": [A, B],
            "locationTag": [B],
            "field": [f"{A}:5 stars", f"{A}:5 STARS", f"{A}:4 stars", f"{B}:Yes"],
            "failedOnly": ["true"],
        },
        TODAY,
    )
    assert (f.date_from, f.date_to) == (date(2026, 12, 1), date(2026, 12, 31))
    assert f.company_ids == (A,)
    # Repeats and case differences count once.
    assert f.checklist_ids == (B,)
    assert f.location_ids == (A, B)
    assert f.location_tag_ids == (B,)
    assert f.fields == (FieldFilter(A, ("5 stars", "4 stars")), FieldFilter(B, ("Yes",)))
    assert f.failed_only is True


def test_a_period_ends_after_it_starts_and_spans_at_most_366_days():
    assert code({"from": ["2027-02-01"], "to": ["2027-01-01"]}) == "invalid_filter"
    assert code({"from": ["2025-01-01"], "to": ["2026-01-02"]}) == "invalid_filter"
    f = parse_filters({"from": ["2026-01-31"], "to": ["2027-01-31"]}, TODAY)
    assert (f.date_to - f.date_from).days == 365


@pytest.mark.parametrize(
    "query",
    [
        {"from": ["31-01-2027"]},
        {"to": ["2027-01-31", "2027-01-30"]},
        {"company": ["not-an-id"]},
        {"field": ["no-separator"]},
        {"field": [f"{A}:"]},
        {"field": [f"{A}:" + "x" * 501]},
        {"failedOnly": ["maybe"]},
        {"location": [f"{n:032x}" for n in range(201)]},
    ],
)
def test_bad_values_are_refused(query):
    assert code(query) == "invalid_filter"


def test_today_is_the_latest_date_any_location_has_reached():
    """An audit's date is its location's local date (005), so "today" for the default range is
    the date in the zone furthest ahead (UTC+14): at 18:45 UTC on 20 December a site in Kolkata
    is already on 21 December, and its audits must not drop out of the default view."""
    from datetime import UTC, datetime

    from getaudits_analytics.filters import latest_local_date

    assert latest_local_date(datetime(2026, 12, 20, 18, 45, tzinfo=UTC)) == date(2026, 12, 21)
    assert latest_local_date(datetime(2026, 12, 20, 9, 59, tzinfo=UTC)) == date(2026, 12, 20)
    assert latest_local_date(datetime(2026, 12, 20, 10, 0, tzinfo=UTC)) == date(2026, 12, 21)
