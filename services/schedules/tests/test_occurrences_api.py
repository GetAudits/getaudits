"""Occurrence API (004 T7; FR-004-13, 19 to 25; AC-004-03, 07; plan A2, A8).

The clock is fixed at conftest NOW (Wednesday 6 January 2027 12:00 UTC). Derived statuses (due
soon, missed) are worked out from that time, so the tests move occurrences to known windows.
"""

from datetime import timedelta

import pytest
from getaudits_schedules.access import CREATE, OTHERS, VIEW
from getaudits_schedules.status import derive

from .conftest import NOW
from .test_schedules_api import (
    B_SITE,
    BASE,
    CO_A,
    CO_B,
    KOLKATA,
    LONDON,
    ME,
    OTHER_USER,
    _mark,
    body,
    create,
    occurrences,
)

STATUSES = ["in_progress", "to_do", "due_soon", "missed", "completed", "skipped"]


@pytest.mark.parametrize(
    ("stored", "starts", "ends", "late", "expected"),
    [
        (1, NOW + timedelta(days=2), NOW + timedelta(days=2, hours=1), 0, "to_do"),
        (1, NOW + timedelta(hours=3), NOW + timedelta(hours=4), 0, "due_soon"),
        (1, NOW - timedelta(minutes=5), NOW + timedelta(hours=1), 0, "due_soon"),
        (1, NOW - timedelta(hours=2), NOW - timedelta(hours=1), 0, "missed"),
        (1, NOW - timedelta(hours=2), NOW - timedelta(hours=1), 120, "due_soon"),
        (1, NOW - timedelta(hours=4), NOW - timedelta(hours=3), 120, "missed"),
        (2, NOW - timedelta(hours=4), NOW - timedelta(hours=3), 0, "in_progress"),
        (3, NOW - timedelta(hours=4), NOW - timedelta(hours=3), 0, "completed"),
        (4, NOW - timedelta(hours=4), NOW - timedelta(hours=3), 0, "skipped"),
    ],
)
def test_derive_status(stored, starts, ends, late, expected):
    """FR-004-13: due soon within the lead time or while open; missed after the late period."""
    assert derive(stored, starts, ends, due_soon_minutes=1440, late_minutes=late, now=NOW) == (
        expected
    )


def listed(api, headers, **params):
    res = api.client.get(f"{BASE}/occurrences", params=params, headers=headers)
    assert res.status_code == 200, res.text
    return res.json()


def weekly(api, tenant, **over):
    res = create(api, tenant, **over)
    assert res.status_code == 201, res.text
    return res.json()


def test_default_range_is_next_14_days_with_counts(api, tenant):
    """FR-004-19 to 21: Mondays 11 and 18 January at two locations."""
    weekly(api, tenant)
    out = listed(api, api.as_user(tenant))
    assert out["total"] == 4
    assert set(out["counts"]) == set(STATUSES)
    assert out["counts"]["to_do"] == 4
    first = out["items"][0]
    assert first["title"] == "Weekly - Fire Safety - Mon 09:00"
    assert first["frequency"] == "weekly"
    assert first["locationName"] == "Kolkata site"
    assert first["startsAt"] == "2027-01-11T03:30:00Z"
    assert first["assignees"] == [{"id": ME, "name": f"Person {ME[:4]}"}]
    assert first["mode"] == "any"
    assert first["status"] == "to_do"
    wide = listed(api, api.as_user(tenant), **{"from": "2027-01-01", "to": "2027-02-28"})
    assert wide["total"] == 14  # 7 Mondays from 11 January to 22 February, 2 locations


def test_missed_and_due_soon_are_worked_out(api, tenant, db_rows):
    """AC-004-03: a window that ended an hour ago and never started is Missed."""
    created = weekly(api, tenant, locations=[LONDON])
    rows = occurrences(db_rows, tenant, created["id"])
    _mark(
        db_rows,
        tenant,
        rows[0]["id"],
        starts_at=NOW - timedelta(hours=2),
        ends_at=NOW - timedelta(hours=1),
    )
    _mark(
        db_rows,
        tenant,
        rows[1]["id"],
        starts_at=NOW + timedelta(hours=3),
        ends_at=NOW + timedelta(hours=4),
    )
    out = listed(api, api.as_user(tenant), **{"from": "2027-01-01", "to": "2027-01-31"})
    by_id = {o["id"]: o["status"] for o in out["items"]}
    assert by_id[rows[0]["id"]] == "missed"
    assert by_id[rows[1]["id"]] == "due_soon"
    assert out["counts"]["missed"] == 1
    assert out["counts"]["due_soon"] == 1
    only = listed(
        api, api.as_user(tenant), status="missed", **{"from": "2027-01-01", "to": "2027-01-31"}
    )
    assert [o["id"] for o in only["items"]] == [rows[0]["id"]]
    assert only["counts"]["to_do"] == out["counts"]["to_do"], "counts ignore the status filter"


def test_late_period_keeps_an_occurrence_startable(api, tenant, db_rows):
    created = weekly(api, tenant, locations=[LONDON], lateMinutes=120)
    rows = occurrences(db_rows, tenant, created["id"])
    _mark(
        db_rows,
        tenant,
        rows[0]["id"],
        starts_at=NOW - timedelta(hours=2),
        ends_at=NOW - timedelta(hours=1),
    )
    out = listed(api, api.as_user(tenant), **{"from": "2027-01-01", "to": "2027-01-31"})
    assert {o["id"]: o["status"] for o in out["items"]}[rows[0]["id"]] == "due_soon"


def test_stored_statuses_and_started_filter(api, tenant, db_rows):
    created = weekly(api, tenant, locations=[LONDON])
    rows = occurrences(db_rows, tenant, created["id"])
    _mark(
        db_rows,
        tenant,
        rows[0]["id"],
        status=2,
        started_by=ME,
        started_by_name="Ada",
        started_at=NOW,
    )
    _mark(db_rows, tenant, rows[1]["id"], status=4, skip_reason="Site closed for works")
    headers = api.as_user(tenant)
    span = {"from": "2027-01-01", "to": "2027-01-31"}
    out = listed(api, headers, **span)
    statuses = {o["id"]: o["status"] for o in out["items"]}
    assert statuses[rows[0]["id"]] == "in_progress"
    assert statuses[rows[1]["id"]] == "skipped"
    started = listed(api, headers, started="yes", **span)
    assert [o["id"] for o in started["items"]] == [rows[0]["id"]]
    assert started["items"][0]["startedByName"] == "Ada"
    assert listed(api, headers, startedBy=ME, **span)["total"] == 1
    reason = listed(api, headers, reason="works", **span)
    assert [o["id"] for o in reason["items"]] == [rows[1]["id"]]
    assert reason["items"][0]["skipReason"] == "Site closed for works"


def test_filters_and_search(api, tenant):
    weekly(api, tenant, title="Morning walk")
    weekly(
        api,
        tenant,
        title="Daily stock",
        category="Stock",
        locations=[LONDON],
        rule={"kind": "daily", "start": "2027-01-07"},
        startTime="15:00",
    )
    headers = api.as_user(tenant)
    span = {"from": "2027-01-07", "to": "2027-01-13"}
    assert listed(api, headers, **span)["total"] == 2 + 7
    assert listed(api, headers, frequency="daily", **span)["total"] == 7
    assert listed(api, headers, category="stock", **span)["total"] == 7
    assert listed(api, headers, title="morning", **span)["total"] == 2
    assert listed(api, headers, locationId=KOLKATA, **span)["total"] == 1
    assert listed(api, headers, search="kolkata", **span)["total"] == 1
    assert listed(api, headers, search="fire safety", **span)["total"] == 9
    assert listed(api, headers, assigneeId=ME, **span)["total"] == 9
    assert listed(api, headers, assigneeId=OTHER_USER, **span)["total"] == 0
    assert listed(api, headers, createdBy=ME, **span)["total"] == 9
    assert listed(api, headers, companyId=CO_B, **span)["total"] == 0
    # Timeframe: local start time from and to.
    assert listed(api, headers, startFrom="14:00", startTo="16:00", **span)["total"] == 7
    page = listed(api, headers, size=10, sort="title", direction="desc", **span)
    assert page["items"][0]["title"] == "Morning walk"
    bad = api.client.get(f"{BASE}/occurrences", params={"size": 7}, headers=headers)
    assert bad.status_code == 422
    wrong = api.client.get(
        f"{BASE}/occurrences", params={"from": "2027-02-01", "to": "2027-01-01"}, headers=headers
    )
    assert wrong.status_code == 422
    assert wrong.json()["error"]["code"] == "invalid_range"


def test_own_only_without_others(api, tenant):
    """AC-004-07, FR-004-25."""
    weekly(api, tenant, title="Mine")
    weekly(api, tenant, title="Theirs", assignees=[OTHER_USER])
    span = {"from": "2027-01-07", "to": "2027-01-13"}
    everyone = listed(api, api.as_user(tenant), **span)
    assert {o["title"] for o in everyone["items"]} == {"Mine", "Theirs"}
    auditor = api.as_user(tenant, actions=[VIEW])
    mine = listed(api, auditor, **span)
    assert {o["title"] for o in mine["items"]} == {"Mine"}
    assert sum(mine["counts"].values()) == 2
    nothing = api.client.get(
        f"{BASE}/occurrences", headers=api.as_user(tenant, actions=[CREATE, OTHERS])
    )
    assert nothing.status_code == 403


def test_scope_limits_locations_and_companies(api, tenant):
    weekly(api, tenant)
    b = body(locations=[B_SITE], companyId=CO_B, companyName="Company B", title="B walk")
    assert (
        api.client.post(f"{BASE}/schedules", json=b, headers=api.as_user(tenant)).status_code == 201
    )
    span = {"from": "2027-01-07", "to": "2027-01-13"}
    assert listed(api, api.as_user(tenant), **span)["total"] == 3
    london_only = api.as_user(tenant, location_ids=[LONDON])
    assert [o["locationName"] for o in listed(api, london_only, **span)["items"]] == ["London site"]
    company_b = api.as_user(tenant, entity_ids=[CO_B])
    assert [o["title"] for o in listed(api, company_b, **span)["items"]] == ["B walk"]
    assert listed(api, api.as_user(tenant, entity_ids=[CO_A]), companyId=CO_A, **span)["total"] == 2


def test_archived_schedule_occurrences_are_hidden(api, tenant):
    created = weekly(api, tenant)
    headers = api.as_user(tenant)
    api.client.post(f"{BASE}/schedules/{created['id']}/archive", headers=headers)
    assert listed(api, headers)["total"] == 0


def test_calendar(api, tenant):
    weekly(api, tenant, locations=[LONDON])
    headers = api.as_user(tenant)
    res = api.client.get(
        f"{BASE}/occurrences/calendar",
        params={"from": "2027-01-01", "to": "2027-01-31"},
        headers=headers,
    )
    assert res.status_code == 200, res.text
    items = res.json()["items"]
    assert [i["startsAt"][:10] for i in items] == [
        "2027-01-11",
        "2027-01-18",
        "2027-01-25",
    ]
    assert set(items[0]) >= {"id", "title", "locationName", "checklistName", "status", "endsAt"}
    too_long = api.client.get(
        f"{BASE}/occurrences/calendar",
        params={"from": "2027-01-01", "to": "2027-03-15"},
        headers=headers,
    )
    assert too_long.status_code == 422
    assert too_long.json()["error"]["code"] == "range_too_long"


def test_summary_by_location_checklist_and_assignee(api, tenant, db_rows):
    """FR-004-23."""
    created = weekly(api, tenant)
    rows = occurrences(db_rows, tenant, created["id"])
    london = [r for r in rows if r["location_id"] == LONDON]
    _mark(db_rows, tenant, london[0]["id"], status=3, completed_at=NOW)
    headers = api.as_user(tenant)
    span = {"from": "2027-01-01", "to": "2027-01-31"}
    res = api.client.get(
        f"{BASE}/occurrences/summary", params={"groupBy": "location", **span}, headers=headers
    )
    assert res.status_code == 200, res.text
    groups = {g["name"]: g for g in res.json()["groups"]}
    assert groups["London site"]["total"] == 3
    assert groups["London site"]["counts"]["completed"] == 1
    assert groups["Kolkata site"]["counts"]["to_do"] == 3
    by_checklist = api.client.get(
        f"{BASE}/occurrences/summary", params={"groupBy": "checklist", **span}, headers=headers
    ).json()["groups"]
    assert [(g["name"], g["total"]) for g in by_checklist] == [("Fire Safety", 6)]
    by_person = api.client.get(
        f"{BASE}/occurrences/summary", params={"groupBy": "assignee", **span}, headers=headers
    ).json()["groups"]
    assert [(g["id"], g["name"], g["total"]) for g in by_person] == [(ME, f"Person {ME[:4]}", 6)]


def test_get_occurrence(api, tenant, db_rows):
    created = weekly(api, tenant, locations=[LONDON])
    occ = occurrences(db_rows, tenant, created["id"])[0]
    headers = api.as_user(tenant)
    res = api.client.get(f"{BASE}/occurrences/{occ['id']}", headers=headers)
    assert res.status_code == 200, res.text
    out = res.json()
    assert out["scheduleId"] == created["id"]
    assert out["schedule"]["title"] == created["title"]
    assert out["schedule"]["status"] == "active"
    assert out["timeZone"] == "Europe/London"
    other = api.client.get(f"{BASE}/occurrences/{occ['id']}", headers=api.as_user("f" * 32))
    assert other.status_code == 404
    assert api.client.get(f"{BASE}/occurrences/bad", headers=headers).status_code == 404
    auditor = api.as_user(tenant, actions=[VIEW], user_id=OTHER_USER)
    hidden = api.client.get(f"{BASE}/occurrences/{occ['id']}", headers=auditor)
    assert hidden.status_code == 403
    assert hidden.json()["error"]["code"] == "out_of_scope"


def test_filter_options_come_from_visible_occurrences(api, tenant):
    """FR-004-20: choices for the filters, without the platform permissions a viewer may lack."""
    weekly(api, tenant, title="Mine", category="Safety")
    weekly(
        api, tenant, title="Theirs", category="Stock", locations=[LONDON], assignees=[OTHER_USER]
    )
    res = api.client.get(f"{BASE}/occurrences/filters", headers=api.as_user(tenant))
    assert res.status_code == 200, res.text
    out = res.json()
    assert [c["name"] for c in out["companies"]] == ["Company A"]
    assert [loc["name"] for loc in out["locations"]] == ["Kolkata site", "London site"]
    assert [c["name"] for c in out["checklists"]] == ["Fire Safety"]
    assert {p["id"] for p in out["assignees"]} == {ME, OTHER_USER}
    assert out["categories"] == ["Safety", "Stock"]
    assert [p["id"] for p in out["createdBy"]] == [ME]
    auditor = api.as_user(tenant, actions=[VIEW], user_id=OTHER_USER)
    theirs = api.client.get(f"{BASE}/occurrences/filters", headers=auditor).json()
    assert [loc["name"] for loc in theirs["locations"]] == ["London site"]
    assert theirs["categories"] == ["Stock"]
