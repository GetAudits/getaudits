"""Action schedules: their pattern, API and sweeper (009 T23; FR-009-29, FR-009-30; AC-009-08;
plan A14)."""

import asyncio
import uuid
from datetime import date, datetime
from zoneinfo import ZoneInfo

import psycopg
import pytest
from fastapi.testclient import TestClient
from getaudits_actions.access import (
    ALL_ACTIONS,
    ALL_SETTINGS,
    SCHEDULE_ARCHIVE,
    SCHEDULE_CREATE,
    SCHEDULE_EDIT,
    SCHEDULE_VIEW,
)
from getaudits_actions.schedules_app import create_schedules_app
from getaudits_actions.scheduling import Pattern, due_at
from getaudits_shared.ids import new_id
from psycopg import sql

from .conftest import NOW, PLATFORM
from .helpers import configuration

SCHEDULES = "/api/actions/action-schedules"
LOOP = {"loop_factory": asyncio.SelectorEventLoop}
LONDON = ZoneInfo("Europe/London")
# NOW is Wednesday 6 January 2027; the next Mondays are 11 and 18 January.
MONDAY = date(2027, 1, 11)
NEXT_MONDAY = date(2027, 1, 18)


def at(day: date, hour: int = 9) -> datetime:
    return datetime(day.year, day.month, day.day, hour, tzinfo=LONDON)


def sweep(migrated_db, now: datetime) -> dict:
    app = create_schedules_app(
        PLATFORM, database_url=migrated_db.app_url, clock=lambda: now, open_timeout=5
    )
    with TestClient(app, backend_options=LOOP) as client:
        res = client.post("/events", json={"source": "aws.scheduler"})
    assert res.status_code == 200, res.text
    assert res.json()["failed"] == 0
    return res.json()


def setup(api, platform, **user):
    tenant = uuid.uuid4().hex
    headers = api.as_user(tenant, **user)
    config = configuration(api, headers)
    place = platform.add_place(tenant)
    person = platform.add_person(tenant, "Cara Cole")
    return tenant, headers, config, place, person


def body(config, place, person=None, **over) -> dict:
    return {
        "title": "Weekly fire door check",
        "description": "Walk the fire doors and log any that do not close.",
        "configurationId": config["id"],
        "locationId": place["location_id"],
        "assigneeIds": [person] if person else [],
        "priorityId": "high",
        "frequency": "weekly",
        "weekdays": [1],
        "startDate": "2027-01-06",
        **over,
    }


def create(api, headers, payload) -> dict:
    res = api.client.post(SCHEDULES, json=payload, headers=headers)
    assert res.status_code == 201, res.text
    return res.json()


def scheduled(db_rows, tenant, schedule_id) -> list[dict]:
    return db_rows(
        tenant,
        "SELECT source, title, scheduled_for, due_at, priority_key FROM actions.actions"
        " WHERE schedule_id = %s ORDER BY scheduled_for",
        (schedule_id,),
    )


# The pattern.


def pattern(frequency, *, weekdays=(), month_day=None, start=date(2027, 1, 1), end=None):
    return Pattern(frequency, tuple(weekdays), month_day, start, end)


def test_daily_runs_every_day_from_start_to_end():
    p = pattern("daily", start=date(2027, 1, 5), end=date(2027, 1, 7))
    assert list(p.due_dates(date(2027, 1, 1), date(2027, 1, 31))) == [
        date(2027, 1, 5),
        date(2027, 1, 6),
        date(2027, 1, 7),
    ]
    assert p.describe() == "Daily"
    assert p.next_due(date(2027, 1, 8)) is None


def test_weekly_runs_on_the_chosen_iso_weekdays():
    p = pattern("weekly", weekdays=(1, 4))
    assert list(p.due_dates(date(2027, 1, 1), date(2027, 1, 14))) == [
        date(2027, 1, 4),
        date(2027, 1, 7),
        date(2027, 1, 11),
        date(2027, 1, 14),
    ]
    assert p.describe() == "Weekly on Mon, Thu"


def test_monthly_uses_the_last_day_of_a_short_month():
    p = pattern("monthly", month_day=31)
    assert list(p.due_dates(date(2027, 1, 1), date(2027, 4, 30))) == [
        date(2027, 1, 31),
        date(2027, 2, 28),
        date(2027, 3, 31),
        date(2027, 4, 30),
    ]
    assert p.describe() == "Monthly on day 31"


def test_an_action_is_due_by_the_end_of_its_day_at_the_location():
    assert due_at(date(2027, 7, 1), "Europe/London") == datetime(2027, 7, 1, 23, 59, tzinfo=LONDON)


# The sweeper (AC-009-08).


def test_weekly_monday_raises_one_action_per_monday_however_often_it_runs(
    api, platform, migrated_db, db_rows
):
    """AC-009-08: weekly on Monday, swept on two Mondays (and twice each), gives exactly two
    task actions with the right due dates."""
    tenant, headers, config, place, person = setup(api, platform)
    schedule = create(api, headers, body(config, place, person))
    assert schedule["pattern"] == "Weekly on Mon"
    assert schedule["nextDue"] == MONDAY.isoformat()

    sweep(migrated_db, NOW)
    assert scheduled(db_rows, tenant, schedule["id"]) == [], "nothing due before Monday"
    sweep(migrated_db, at(MONDAY))
    sweep(migrated_db, at(MONDAY, 10))
    sweep(migrated_db, at(NEXT_MONDAY))
    sweep(migrated_db, at(NEXT_MONDAY, 15))

    rows = scheduled(db_rows, tenant, schedule["id"])
    assert [r["scheduled_for"] for r in rows] == [MONDAY, NEXT_MONDAY]
    assert all(r["source"] == "schedule" for r in rows)
    assert all(r["title"] == "Weekly fire door check" for r in rows)
    assert all(r["priority_key"] == "high" for r in rows)
    assert [r["due_at"] for r in rows] == [
        due_at(MONDAY, "Europe/London"),
        due_at(NEXT_MONDAY, "Europe/London"),
    ]
    assignees = db_rows(
        tenant,
        "SELECT DISTINCT b.user_id FROM actions.action_assignees b"
        " JOIN actions.actions a ON a.tenant_id = b.tenant_id AND a.id = b.action_id"
        " WHERE a.schedule_id = %s",
        (schedule["id"],),
    )
    assert [r["user_id"] for r in assignees] == [person]

    got = api.client.get(f"{SCHEDULES}/{schedule['id']}", headers=headers).json()
    assert got["raisedCount"] == 2
    assert got["lastRaisedFor"] == NEXT_MONDAY.isoformat()


def test_lead_days_raise_the_action_before_its_due_date(api, platform, migrated_db, db_rows):
    tenant, headers, config, place, person = setup(api, platform)
    schedule = create(api, headers, body(config, place, person, leadDays=3))
    sweep(migrated_db, at(date(2027, 1, 8)))  # Friday: Monday is 3 days ahead
    rows = scheduled(db_rows, tenant, schedule["id"])
    assert [r["scheduled_for"] for r in rows] == [MONDAY]


def test_a_missed_due_date_is_not_raised_late(api, platform, migrated_db, db_rows):
    tenant, headers, config, place, person = setup(api, platform)
    schedule = create(api, headers, body(config, place, person))
    sweep(migrated_db, at(date(2027, 1, 12)))  # the Tuesday after the first Monday
    assert scheduled(db_rows, tenant, schedule["id"]) == []


def test_archived_schedules_raise_nothing_and_restore_resumes(api, platform, migrated_db, db_rows):
    tenant, headers, config, place, person = setup(api, platform)
    schedule = create(api, headers, body(config, place, person))
    res = api.client.post(f"{SCHEDULES}/{schedule['id']}/archive", headers=headers)
    assert res.status_code == 200, res.text
    assert res.json()["status"] == "archived"
    sweep(migrated_db, at(MONDAY))
    assert scheduled(db_rows, tenant, schedule["id"]) == []
    res = api.client.post(f"{SCHEDULES}/{schedule['id']}/restore", headers=headers)
    assert res.json()["status"] == "active"
    sweep(migrated_db, at(NEXT_MONDAY))
    assert [r["scheduled_for"] for r in scheduled(db_rows, tenant, schedule["id"])] == [NEXT_MONDAY]
    changes = db_rows(
        tenant,
        "SELECT action FROM actions.activity_log WHERE entity_type = 'action_schedule'"
        " AND entity_id = %s ORDER BY at, action",
        (schedule["id"],),
    )
    assert sorted(r["action"] for r in changes) == ["archive", "create", "restore"]


def test_an_archived_configuration_skips_the_due_date(api, platform, migrated_db, db_rows):
    tenant, headers, config, place, person = setup(api, platform)
    schedule = create(api, headers, body(config, place, person))
    db_rows(
        tenant,
        "UPDATE actions.configurations SET status = 2 WHERE id = %s RETURNING id",
        (config["id"],),
    )
    sweep(migrated_db, at(MONDAY))
    assert scheduled(db_rows, tenant, schedule["id"]) == []
    runs = db_rows(
        tenant,
        "SELECT due_date, action_id, skipped FROM actions.schedule_runs WHERE schedule_id = %s",
        (schedule["id"],),
    )
    assert runs == [{"due_date": MONDAY, "action_id": None, "skipped": "configuration_archived"}]


# The API.


def test_create_read_list_and_edit(api, platform, db_rows):
    tenant, headers, config, place, person = setup(api, platform)
    made = create(api, headers, body(config, place, person))
    assert made["locationName"] == place["location_name"]
    assert made["companyName"] == place["company_name"]
    assert made["timeZone"] == "Europe/London"
    assert made["assignees"] == [{"id": person, "name": "Cara Cole"}]
    assert made["configurationName"] == config["name"]
    assert made["priorityLabel"] == "High"
    assert made["status"] == "active"
    assert made["raisedCount"] == 0

    changed = api.client.put(
        f"{SCHEDULES}/{made['id']}",
        json=body(config, place, None, frequency="monthly", monthDay=15, weekdays=[1, 3]),
        headers=headers,
    )
    assert changed.status_code == 200, changed.text
    out = changed.json()
    assert out["pattern"] == "Monthly on day 15"
    assert out["weekdays"] == []
    assert out["assignees"] == []
    assert out["nextDue"] == "2027-01-15"

    listed = api.client.get(SCHEDULES, params={"frequency": "monthly"}, headers=headers).json()
    assert [s["id"] for s in listed["items"]] == [made["id"]]
    assert (
        api.client.get(SCHEDULES, params={"frequency": "daily"}, headers=headers).json()["items"]
        == []
    )
    found = api.client.get(SCHEDULES, params={"search": "fire door"}, headers=headers)
    assert found.status_code == 200, found.text
    found = found.json()
    assert found["total"] == 1
    log = db_rows(
        tenant,
        "SELECT before, after FROM actions.activity_log WHERE entity_id = %s AND action = 'update'",
        (made["id"],),
    )
    assert len(log) == 1 and log[0]["after"]["pattern"] == "Monthly on day 15"


@pytest.mark.parametrize(
    ("over", "code", "field"),
    [
        ({"frequency": "weekly", "weekdays": []}, None, None),
        ({"frequency": "monthly"}, None, None),
        ({"endDate": "2027-01-01"}, None, None),
        ({"leadDays": 31}, None, None),
        ({"weekdays": [8]}, None, None),
        ({"priorityId": "urgent"}, "unknown_priority", "priorityId"),
        ({"configurationId": "a" * 32}, "unknown_configuration", "configurationId"),
        ({"locationId": "b" * 32}, "unknown_location", "locationId"),
        ({"assigneeIds": ["c" * 32]}, "unknown_assignee", "assigneeIds"),
    ],
)
def test_invalid_schedules_are_refused(api, platform, over, code, field):
    _, headers, config, place, person = setup(api, platform)
    res = api.client.post(SCHEDULES, json=body(config, place, person, **over), headers=headers)
    assert res.status_code == 422, res.text
    if code:
        assert res.json()["error"]["code"] == code
        assert res.json()["error"]["details"]["field"] == field


def test_an_archived_schedule_must_be_restored_before_editing(api, platform):
    _, headers, config, place, person = setup(api, platform)
    made = create(api, headers, body(config, place, person))
    api.client.post(f"{SCHEDULES}/{made['id']}/archive", headers=headers)
    res = api.client.put(f"{SCHEDULES}/{made['id']}", json=body(config, place), headers=headers)
    assert res.status_code == 409
    archived = api.client.get(SCHEDULES, params={"status": "archived"}, headers=headers).json()
    assert [s["id"] for s in archived["items"]] == [made["id"]]


def test_schedules_follow_the_location_scope(api, platform):
    tenant, headers, config, place, person = setup(api, platform)
    other = platform.add_place(tenant)
    made = create(api, headers, body(config, place, person))
    narrow = api.as_user(tenant, location_ids=[other["location_id"]], user_id="2" * 32)
    assert api.client.get(SCHEDULES, headers=narrow).json()["items"] == []
    assert api.client.get(f"{SCHEDULES}/{made['id']}", headers=narrow).status_code == 404
    res = api.client.post(SCHEDULES, json=body(config, place, person), headers=narrow)
    assert res.status_code == 403, res.text
    assert (
        api.client.post(SCHEDULES, json=body(config, other, person), headers=narrow).status_code
        == 201
    )


def test_view_only_users_cannot_change_schedules(api, platform):
    tenant, headers, config, place, person = setup(api, platform)
    made = create(api, headers, body(config, place, person))
    viewer = api.as_user(
        tenant,
        [*ALL_ACTIONS, *ALL_SETTINGS, SCHEDULE_VIEW],
        user_id="3" * 32,
    )
    assert api.client.get(f"{SCHEDULES}/{made['id']}", headers=viewer).status_code == 200
    assert api.client.post(SCHEDULES, json=body(config, place), headers=viewer).status_code == 403
    assert api.client.post(f"{SCHEDULES}/{made['id']}/archive", headers=viewer).status_code == 403
    nobody = api.as_user(tenant, ALL_ACTIONS, user_id="4" * 32)
    assert api.client.get(SCHEDULES, headers=nobody).status_code == 403


def test_writers_without_view_get_back_what_they_wrote(api, platform, db_rows):
    """Create, change and archive answer under their own scope (CodeAnt on #420)."""
    tenant, _headers, config, place, person = setup(api, platform)
    writer = api.as_user(
        tenant,
        [*ALL_ACTIONS, *ALL_SETTINGS, SCHEDULE_CREATE, SCHEDULE_EDIT, SCHEDULE_ARCHIVE],
        user_id="5" * 32,
    )
    res = api.client.post(SCHEDULES, json=body(config, place, person), headers=writer)
    assert res.status_code == 201, res.text
    made = res.json()
    res = api.client.put(
        f"{SCHEDULES}/{made['id']}",
        json=body(config, place, person, description="Check the hinges too"),
        headers=writer,
    )
    assert res.status_code == 200, res.text
    res = api.client.post(f"{SCHEDULES}/{made['id']}/archive", headers=writer)
    assert res.status_code == 200, res.text
    assert res.json()["status"] == "archived"
    log = db_rows(
        tenant,
        "SELECT before, after FROM actions.activity_log WHERE entity_id = %s AND action = 'update'",
        (made["id"],),
    )
    assert len(log) == 1 and log[0]["after"]["description"] == "Check the hinges too"


def test_calendar_shows_raised_and_coming_due_dates(api, platform, migrated_db):
    _, headers, config, place, person = setup(api, platform)
    made = create(api, headers, body(config, place, person))
    sweep(migrated_db, at(MONDAY))
    # The API clock is NOW (6 January): 11 January has its action, the rest are to come.
    res = api.client.get(
        f"{SCHEDULES}/calendar", params={"from": "2027-01-01", "to": "2027-01-31"}, headers=headers
    )
    assert res.status_code == 200, res.text
    items = res.json()["items"]
    assert [i["dueDate"] for i in items] == [
        "2027-01-11",
        "2027-01-18",
        "2027-01-25",
    ]
    assert items[0]["actionNumber"] and items[0]["actionStatus"] == "open"
    assert items[0]["scheduleId"] == made["id"]
    assert items[1]["actionId"] is None
    too_long = api.client.get(
        f"{SCHEDULES}/calendar", params={"from": "2027-01-01", "to": "2027-04-01"}, headers=headers
    )
    assert too_long.status_code == 422
    assert too_long.json()["error"]["code"] == "invalid_period"


def test_summary_counts(api, platform, migrated_db):
    _, headers, config, place, person = setup(api, platform)
    create(api, headers, body(config, place, person))
    create(api, headers, body(config, place, person, frequency="daily", title="Daily walk"))
    gone = create(api, headers, body(config, place, person, frequency="monthly", monthDay=2))
    api.client.post(f"{SCHEDULES}/{gone['id']}/archive", headers=headers)
    sweep(migrated_db, at(date(2027, 1, 6), 13))  # the daily one is due today
    res = api.client.get(f"{SCHEDULES}/summary", headers=headers)
    assert res.status_code == 200, res.text
    assert res.json() == {
        "active": 2,
        "archived": 1,
        "daily": 1,
        "weekly": 1,
        "monthly": 0,
        # From 6 to 12 January: seven daily and one Monday.
        "dueNext7Days": 8,
        "raisedLast30Days": 1,
        "openFromSchedules": 1,
        "overdueFromSchedules": 0,
    }


def test_actions_list_filters_by_schedule_source(api, platform, migrated_db):
    _, headers, config, place, person = setup(api, platform)
    create(api, headers, body(config, place, person))
    sweep(migrated_db, at(MONDAY))
    res = api.client.get("/api/actions/actions", params={"source": "schedule"}, headers=headers)
    assert res.status_code == 200, res.text
    items = res.json()["items"]
    assert len(items) == 1
    assert items[0]["source"] == "schedule"
    assert items[0]["scheduledFor"] == MONDAY.isoformat()


# The schema.


def test_schedule_tables_are_tenant_isolated(migrated_db):
    a, b = new_id(), new_id()
    with migrated_db.admin() as conn:
        for table in ("action_schedules", "schedule_runs"):
            row = conn.execute(
                "SELECT relrowsecurity, relforcerowsecurity FROM pg_class c"
                " JOIN pg_namespace n ON n.oid = c.relnamespace"
                " WHERE n.nspname = 'actions' AND c.relname = %s",
                (table,),
            ).fetchone()
            assert row == (True, True), table
    with migrated_db.app() as conn, conn.transaction():
        conn.execute(sql.SQL("SET LOCAL app.tenant_id = {}").format(sql.Literal(b)))
        for table in ("action_schedules", "schedule_runs"):
            count = conn.execute(
                sql.SQL("SELECT count(*) FROM actions.{} WHERE tenant_id = %s").format(
                    sql.Identifier(table)
                ),
                (a,),
            ).fetchone()
            assert count == (0,)
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute(
                "INSERT INTO actions.schedule_runs (tenant_id, schedule_id, due_date)"
                " VALUES (%s, %s, %s)",
                (a, new_id(), date(2027, 1, 1)),
            )
    with migrated_db.app() as conn, conn.transaction():
        conn.execute(sql.SQL("SET LOCAL app.tenant_id = {}").format(sql.Literal(a)))
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute("DELETE FROM actions.action_schedules")


def test_other_tenants_schedules_are_never_swept(api, platform, migrated_db, db_rows):
    tenant, headers, config, place, person = setup(api, platform)
    schedule = create(api, headers, body(config, place, person))
    other = uuid.uuid4().hex
    sweep(migrated_db, at(MONDAY))
    assert db_rows(other, "SELECT id FROM actions.actions") == []
    assert len(scheduled(db_rows, tenant, schedule["id"])) == 1


def test_the_job_role_reads_only_schedule_columns_it_needs(migrated_db):
    with migrated_db.admin() as conn:
        conn.execute("BEGIN")
        conn.execute("SET LOCAL ROLE actions_job")
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute("SELECT title FROM actions.action_schedules")
        conn.execute("ROLLBACK")


def test_editors_list_active_configurations_with_their_priorities(api, platform):
    tenant, headers, config, *_ = setup(api, platform)
    res = api.client.get(f"{SCHEDULES}/configurations", headers=headers)
    assert res.status_code == 200, res.text
    mine = next(c for c in res.json() if c["id"] == config["id"])
    assert mine["actionType"] == "Corrective"
    assert [(p["id"], p["isDefault"]) for p in mine["priorities"]] == [
        ("high", False),
        ("medium", True),
        ("low", False),
    ]
    viewer = api.as_user(tenant, [SCHEDULE_VIEW], user_id="5" * 32)
    assert api.client.get(f"{SCHEDULES}/configurations", headers=viewer).status_code == 403
