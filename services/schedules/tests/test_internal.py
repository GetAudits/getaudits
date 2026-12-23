"""Schedules internal function for analytics (007 T5; FR-007-37; plan A5; AC-007-06)."""

import asyncio
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from getaudits_schedules.internal_app import create_schedules_internal_app

from .conftest import NOW
from .test_schedules_api import LONDON, ME, OTHER_USER, SAFETY, STOCK, _mark, create, occurrences

LATER = datetime(2027, 2, 1, 12, 0, tzinfo=UTC)
CLOCK = {"now": NOW}


@pytest.fixture(scope="module")
def internal(migrated_db):
    app = create_schedules_internal_app(
        database_url=migrated_db.app_url, open_timeout=5, clock=lambda: CLOCK["now"]
    )
    loop = {"loop_factory": asyncio.SelectorEventLoop}
    with TestClient(app, backend_options=loop, raise_server_exceptions=False) as client:
        yield client


def invoke(internal, tenant, op, **args):
    return internal.post("/invoke", json={"op": op, "tenant_id": tenant, "args": args}).json()


def daily(api, tenant, db_rows):
    res = create(api, tenant, locations=[LONDON], rule={"kind": "daily", "start": "2027-01-07"})
    assert res.status_code == 201, res.text
    return occurrences(db_rows, tenant, res.json()["id"])


def test_ac_007_06_counts_planned_on_time_late_missed_skipped(api, tenant, db_rows, internal):
    rows = daily(api, tenant, db_rows)[:10]
    for row in rows[:6]:
        _mark(
            db_rows,
            tenant,
            row["id"],
            status=3,
            completed_at=row["starts_at"] + timedelta(minutes=5),
        )
    _mark(
        db_rows,
        tenant,
        rows[6]["id"],
        status=3,
        completed_at=rows[6]["ends_at"] + timedelta(hours=1),
    )
    _mark(db_rows, tenant, rows[7]["id"], status=4, skip_reason="Closed")
    CLOCK["now"] = LATER
    try:
        out = invoke(
            internal, tenant, "occurrence_counts", **{"from": "2027-01-07", "to": "2027-01-16"}
        )
    finally:
        CLOCK["now"] = NOW
    assert out["ok"], out
    assert out["result"]["rows"] == [
        {
            "groupId": None,
            "groupName": None,
            "bucket": None,
            "planned": 10,
            "completedOnTime": 6,
            "completedLate": 1,
            "missed": 2,
            "skipped": 1,
        }
    ]


def test_counts_group_by_location_and_bucket_by_week(api, tenant, db_rows, internal):
    daily(api, tenant, db_rows)
    out = invoke(
        internal,
        tenant,
        "occurrence_counts",
        **{"from": "2027-01-07", "to": "2027-01-17", "group_by": "location", "bucket": "week"},
    )["result"]["rows"]
    # Thursday 7 to Sunday 10 is the week of Monday 4 January; 11 to 17 the next.
    assert [(r["groupId"], r["bucket"], r["planned"]) for r in out] == [
        (LONDON, "2027-01-04", 4),
        (LONDON, "2027-01-11", 7),
    ]
    assert out[0]["groupName"]
    none = invoke(
        internal,
        tenant,
        "occurrence_counts",
        **{"from": "2027-01-07", "to": "2027-01-17", "location_ids": ["a" * 32]},
    )["result"]["rows"]
    assert none == []


def test_counts_keep_to_the_callers_scope(api, tenant, db_rows, internal):
    """007 T10 (FR-007-03): analytics passes the grant's capsules; any capsule that covers an
    occurrence counts it, and an empty scope counts nothing."""
    row = daily(api, tenant, db_rows)[0]
    period = {"from": "2027-01-07", "to": "2027-01-16"}

    def planned(scope):
        out = invoke(internal, tenant, "occurrence_counts", **period, scope=scope)
        assert out["ok"], out
        return sum(r["planned"] for r in out["result"]["rows"])

    assert planned([{}]) == 10
    assert planned([{"location_ids": [row["location_id"].strip()]}]) == 10
    assert planned([{"entity_ids": ["a" * 32]}]) == 0
    assert planned([{"entity_ids": ["a" * 32]}, {"checklist_ids": [row["checklist_id"]]}]) == 10
    assert planned([{"checklist_ids": ["b" * 32]}]) == 0
    assert planned([]) == 0
    bad = invoke(internal, tenant, "occurrence_counts", **period, scope=[{"policy_id": "x"}])
    assert bad["error"]["code"] == "invalid_request"


def test_counts_refuse_bad_arguments_and_stay_in_the_tenant(api, tenant, db_rows, internal):
    daily(api, tenant, db_rows)
    bad = [
        {"from": "2027-01-17", "to": "2027-01-07"},
        {"from": "2027-01-01", "to": "2028-06-01"},
        {"from": "2027-01-01", "to": "2027-01-02", "group_by": "auditor"},
        {"from": "2027-01-01", "to": "2027-01-02", "bucket": "year"},
        {"from": "nope", "to": "2027-01-02"},
    ]
    for args in bad:
        assert invoke(internal, tenant, "occurrence_counts", **args)["error"]["code"] == (
            "invalid_request"
        ), args
    other = invoke(
        internal, "e" * 32, "occurrence_counts", **{"from": "2027-01-07", "to": "2027-01-16"}
    )
    assert other["result"]["rows"] == []


def test_upcoming_lists_the_users_next_occurrences(api, tenant, db_rows, internal):
    daily(api, tenant, db_rows)
    out = invoke(internal, tenant, "upcoming", user_id=ME, days=3)["result"]["items"]
    assert [o["startsAt"][:10] for o in out] == ["2027-01-07", "2027-01-08", "2027-01-09"]
    assert out[0]["status"] in ("to_do", "due_soon")
    assert {"id", "scheduleId", "locationName", "checklistName", "timeZone", "endsAt"} <= set(
        out[0]
    )
    capped = invoke(internal, tenant, "upcoming", user_id=ME, days=3, limit=2)["result"]
    # The total counts every match, not only the ones the limit returns (015, review of #535).
    assert len(capped["items"]) == 2 and capped["total"] == 3
    assert invoke(internal, tenant, "upcoming", user_id=OTHER_USER, days=3)["result"] == {
        "items": [],
        "total": 0,
    }
    assert invoke(internal, "e" * 32, "upcoming", user_id=ME, days=3)["result"]["items"] == []
    assert invoke(internal, tenant, "upcoming", user_id=ME, days=15)["error"]["code"] == (
        "invalid_request"
    )


def test_unscheduled_and_unassigned_for_configuration_health(api, tenant, db_rows, internal):
    """009 T12 (FR-009-17): a checklist no active schedule plans, and a schedule with nobody."""
    res = create(api, tenant, locations=[LONDON], checklists=[SAFETY])
    assert res.status_code == 201, res.text
    schedule = res.json()
    out = invoke(internal, tenant, "unscheduled", checklist_ids=[STOCK, SAFETY])
    assert out["result"] == {"checklistIds": [STOCK]}
    assert invoke(internal, tenant, "unassigned")["result"] == {"schedules": []}
    db_rows(
        tenant,
        "UPDATE schedules.schedules SET assignee_ids = '{}' WHERE id = %s",
        (schedule["id"],),
    )
    assert invoke(internal, tenant, "unassigned")["result"] == {
        "schedules": [{"id": schedule["id"], "title": schedule["title"]}]
    }
    # An archived schedule plans nothing.
    db_rows(tenant, "UPDATE schedules.schedules SET status = 2 WHERE id = %s", (schedule["id"],))
    out = invoke(internal, tenant, "unscheduled", checklist_ids=[SAFETY])
    assert out["result"] == {"checklistIds": [SAFETY]}
    assert invoke(internal, tenant, "unassigned")["result"] == {"schedules": []}
    # Another tenant sees none of it.
    other = invoke(internal, "e" * 32, "unscheduled", checklist_ids=[SAFETY])
    assert other["result"] == {"checklistIds": [SAFETY]}
    assert invoke(internal, tenant, "unscheduled", checklist_ids=["nope"])["ok"] is False
