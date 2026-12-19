"""Schedule API (004 T6; FR-004-01 to 12; BR-004-01, 03; AC-004-01, 05, 09; plan A6 to A9).

The API tests run at a fixed clock (conftest NOW, Wednesday 6 January 2027 12:00 UTC), so the
90-day horizon ends on 6 April 2027.
"""

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from getaudits_schedules.access import CREATE, EDIT, OTHERS, VIEW

BASE = "/api/schedules"
ME = "1" * 32
OTHER_USER = "2" * 32
CO_A, CO_B = "a1" * 16, "b1" * 16
LONDON, KOLKATA, B_SITE = "11" * 16, "22" * 16, "33" * 16
SAFETY, STOCK = "c1" * 16, "c2" * 16
DEPT = "d1" * 16
LOCATIONS = {
    LONDON: {"id": LONDON, "name": "London site", "timeZone": "Europe/London", "companyId": CO_A},
    KOLKATA: {"id": KOLKATA, "name": "Kolkata site", "timeZone": "Asia/Kolkata", "companyId": CO_A},
    B_SITE: {"id": B_SITE, "name": "Other site", "timeZone": "UTC", "companyId": CO_B},
}
CHECKLISTS = {
    SAFETY: {"id": SAFETY, "name": "Fire Safety", "departmentIds": [], "tagIds": []},
    STOCK: {"id": STOCK, "name": "Stock", "departmentIds": [DEPT], "tagIds": []},
}


def body(**over) -> dict:
    locations = over.pop("locations", [LONDON, KOLKATA])
    checklists = over.pop("checklists", [SAFETY])
    assignees = over.pop("assignees", [ME])
    out = {
        "companyId": CO_A,
        "companyName": "Company A",
        "category": "Safety",
        "description": "",
        "locationPicks": {"tagIds": [], "locationIds": locations},
        "checklistPicks": {"departmentIds": [], "checklistIds": checklists},
        "assigneePicks": {"userIds": assignees, "tagIds": []},
        "assigneeMode": "any",
        "responsibleOnly": False,
        "rule": {"kind": "weekly", "weekdays": [0], "start": "2027-01-04"},
        "startTime": "09:00",
        "durationMinutes": 120,
        "resolved": {
            "locations": [dict(LOCATIONS[i]) for i in locations],
            "checklists": [dict(CHECKLISTS[i]) for i in checklists],
            "assignees": [{"id": a, "name": f"Person {a[:4]}"} for a in assignees],
        },
    }
    out.update(over)
    return out


def occurrences(db_rows, tenant, schedule_id) -> list[dict]:
    return db_rows(
        tenant,
        "SELECT * FROM schedules.occurrences WHERE schedule_id = %s"
        " ORDER BY starts_at, location_id, assignee_key",
        (schedule_id,),
    )


def create(api, tenant, headers=None, **over):
    return api.client.post(
        f"{BASE}/schedules", json=body(**over), headers=headers or api.as_user(tenant)
    )


def test_weekly_schedule_makes_monday_occurrences_per_location(api, tenant, db_rows):
    """AC-004-01, BR-004-01, FR-004-06, FR-004-09."""
    res = create(api, tenant)
    assert res.status_code == 201, res.text
    out = res.json()
    assert out["title"] == "Weekly - Fire Safety - Mon 09:00"
    assert out["titleEdited"] is False
    assert out["status"] == "active"
    assert out["horizonUntil"] == "2027-04-06"
    assert out["createdByName"] == "Ada Lovelace"
    rows = occurrences(db_rows, tenant, out["id"])
    london = [r for r in rows if r["location_id"] == LONDON]
    kolkata = [r for r in rows if r["location_id"] == KOLKATA]
    assert len(london) == len(kolkata) == 13
    assert london[0]["starts_at"] == datetime(2027, 1, 11, 9, 0, tzinfo=UTC)
    assert london[0]["ends_at"] == datetime(2027, 1, 11, 11, 0, tzinfo=UTC)
    # After the clocks go forward on 28 March, 09:00 in London is 08:00 UTC.
    assert london[-1]["starts_at"] == datetime(2027, 4, 5, 8, 0, tzinfo=UTC)
    assert kolkata[0]["starts_at"] == datetime(2027, 1, 11, 3, 30, tzinfo=UTC)
    assert all(r["starts_at"].weekday() == 0 or r["location_id"] == KOLKATA for r in rows)
    assert {r["assignee_key"] for r in rows} == {""}
    assert rows[0]["assignee_ids"] == [ME]
    assert rows[0]["checklist_name"] == "Fire Safety"
    assert rows[0]["time_zone"] in {"Europe/London", "Asia/Kolkata"}
    log = db_rows(
        tenant, "SELECT action FROM schedules.activity_log WHERE entity_id = %s", (out["id"],)
    )
    assert [r["action"] for r in log] == ["create"]


def test_each_mode_makes_one_occurrence_per_assignee(api, tenant, db_rows):
    res = create(api, tenant, assignees=[ME, OTHER_USER], assigneeMode="each", locations=[LONDON])
    assert res.status_code == 201, res.text
    rows = occurrences(db_rows, tenant, res.json()["id"])
    assert len(rows) == 26
    assert {r["assignee_key"] for r in rows} == {ME, OTHER_USER}
    assert all(r["assignee_ids"] == [r["assignee_key"]] for r in rows)


def test_responsible_only_limits_assignees_per_location(api, tenant, db_rows):
    """FR-004-04: a location with nobody responsible gets no occurrences."""
    b = body(assignees=[ME, OTHER_USER], responsibleOnly=True)
    b["resolved"]["assigneesByLocation"] = {LONDON: [OTHER_USER], KOLKATA: []}
    res = api.client.post(f"{BASE}/schedules", json=b, headers=api.as_user(tenant))
    assert res.status_code == 201, res.text
    rows = occurrences(db_rows, tenant, res.json()["id"])
    assert {r["location_id"] for r in rows} == {LONDON}
    assert all(r["assignee_ids"] == [OTHER_USER] for r in rows)


def test_preview_counts_without_saving(api, tenant, db_rows):
    """FR-004-08."""
    res = api.client.post(
        f"{BASE}/schedules/preview",
        json=body(checklists=[SAFETY, STOCK]),
        headers=api.as_user(tenant),
    )
    assert res.status_code == 200, res.text
    out = res.json()
    assert out["total"] == 52
    assert out["suggestedTitle"] == "Weekly - Fire Safety +1 - Mon 09:00"
    counts = {(c["locationId"], c["checklistId"]): c["count"] for c in out["counts"]}
    assert counts == {
        (LONDON, SAFETY): 13,
        (LONDON, STOCK): 13,
        (KOLKATA, SAFETY): 13,
        (KOLKATA, STOCK): 13,
    }
    assert out["first"][0]["startsAt"] == "2027-01-11T03:30:00Z"
    assert db_rows(tenant, "SELECT count(*) AS n FROM schedules.schedules")[0]["n"] == 0


@pytest.mark.parametrize(
    "rule",
    [
        {"kind": "once", "start": "2027-01-01"},
        # today's window ended at 11:00 UTC, before the clock's 12:00
        {"kind": "once", "start": "2027-01-06"},
        {"kind": "daily", "start": "2027-01-01", "end": "until", "until": "2027-01-05"},
    ],
)
def test_a_schedule_that_makes_nothing_is_refused(api, tenant, rule):
    res = create(api, tenant, rule=rule, locations=[LONDON])
    assert res.status_code == 422
    assert res.json()["error"]["code"] == "no_occurrences"


def test_title_given_by_the_user_is_kept(api, tenant):
    res = create(api, tenant, title="Monday opening")
    assert res.json()["title"] == "Monday opening"
    assert res.json()["titleEdited"] is True


def test_location_outside_the_company_scope_is_refused(api, tenant):
    """AC-004-09: a user limited to one company cannot add another company's location."""
    headers = api.as_user(tenant, entity_ids=[CO_A])
    res = create(api, tenant, headers=headers, locations=[LONDON, B_SITE])
    assert res.status_code == 403
    assert res.json()["error"]["code"] == "out_of_scope"
    assert create(api, tenant, headers=headers, locations=[LONDON]).status_code == 201


def test_location_must_be_in_the_schedules_company(api, tenant):
    res = create(api, tenant, locations=[LONDON, B_SITE])
    assert res.status_code == 422
    assert res.json()["error"]["code"] == "location_other_company"


def test_location_scope_is_checked(api, tenant):
    headers = api.as_user(tenant, location_ids=[LONDON])
    assert create(api, tenant, headers=headers).status_code == 403
    assert create(api, tenant, headers=headers, locations=[LONDON]).status_code == 201


def test_checklists_must_be_reachable(api, tenant):
    """Plan A7: a limited checklist selection travels in the grant."""
    by_id = api.as_user(tenant, checklist_ids=[SAFETY])
    res = create(api, tenant, headers=by_id, checklists=[STOCK])
    assert res.status_code == 403
    assert res.json()["error"]["code"] == "out_of_scope"
    by_department = api.as_user(tenant, departments=[DEPT])
    assert create(api, tenant, headers=by_department, checklists=[STOCK]).status_code == 201


def test_create_needs_the_create_action(api, tenant):
    res = create(api, tenant, headers=api.as_user(tenant, actions=[VIEW]))
    assert res.status_code == 403
    assert res.json()["error"]["code"] == "forbidden"


def test_assigning_others_needs_the_others_capability(api, tenant):
    """Plan A8."""
    own = api.as_user(tenant, actions=[VIEW, CREATE, EDIT])
    res = create(api, tenant, headers=own, assignees=[ME, OTHER_USER])
    assert res.status_code == 403
    assert res.json()["error"]["code"] == "others_not_allowed"
    assert create(api, tenant, headers=own, assignees=[ME]).status_code == 201


def test_unknown_time_zone_is_refused(api, tenant):
    b = body(locations=[LONDON])
    b["resolved"]["locations"][0]["timeZone"] = "Mars/Base"
    res = api.client.post(f"{BASE}/schedules", json=b, headers=api.as_user(tenant))
    assert res.status_code == 422
    assert res.json()["error"]["code"] == "invalid_time_zone"


@pytest.mark.parametrize(
    "change",
    [
        {"rule": {"kind": "weekly", "start": "2027-01-04"}},
        {"durationMinutes": 5},
        {"startTime": "25:00"},
        {"assigneeMode": "some"},
    ],
)
def test_invalid_bodies_are_refused(api, tenant, change):
    assert create(api, tenant, **change).status_code == 422


def test_resolved_lists_must_match_the_picks(api, tenant):
    b = body(locations=[LONDON])
    b["resolved"]["locations"] = []
    res = api.client.post(f"{BASE}/schedules", json=b, headers=api.as_user(tenant))
    assert res.status_code == 422
    assert res.json()["error"]["code"] == "nothing_to_schedule"


def test_get_and_not_found(api, tenant):
    res = create(api, tenant)
    assert res.status_code == 201, res.text
    created = res.json()
    got = api.client.get(f"{BASE}/schedules/{created['id']}", headers=api.as_user(tenant))
    assert got.status_code == 200
    assert got.json()["resolved"]["locations"][0]["name"] == "London site"
    assert got.json()["occurrenceCount"] == 26
    other_tenant = api.as_user("f" * 32)
    assert (
        api.client.get(f"{BASE}/schedules/{created['id']}", headers=other_tenant).status_code == 404
    )
    assert api.client.get(f"{BASE}/schedules/nope", headers=api.as_user(tenant)).status_code == 404


def test_list_filters_scope_and_own_only(api, tenant):
    mine = create(api, tenant, title="Morning walk").json()
    theirs = create(api, tenant, title="Evening walk", assignees=[OTHER_USER]).json()
    b_company = body(locations=[B_SITE], companyId=CO_B, companyName="Company B", title="B walk")
    other_co = api.client.post(f"{BASE}/schedules", json=b_company, headers=api.as_user(tenant))
    assert other_co.status_code == 201, other_co.text

    def titles(headers, **params):
        res = api.client.get(f"{BASE}/schedules", params=params, headers=headers)
        assert res.status_code == 200, res.text
        return [s["title"] for s in res.json()["items"]]

    everyone = api.as_user(tenant)
    assert titles(everyone) == ["B walk", "Evening walk", "Morning walk"]
    assert titles(everyone, search="even") == ["Evening walk"]
    assert titles(everyone, companyId=CO_B) == ["B walk"]
    assert titles(api.as_user(tenant, entity_ids=[CO_A])) == ["Evening walk", "Morning walk"]
    own_only = api.as_user(tenant, actions=[VIEW])
    assert titles(own_only) == ["B walk", "Morning walk"]
    api.client.post(f"{BASE}/schedules/{mine['id']}/archive", headers=everyone)
    assert titles(everyone) == ["B walk", "Evening walk"]
    assert titles(everyone, status="archived") == ["Morning walk"]
    assert theirs["id"]


def _mark(db_rows, tenant, occurrence_id, **values):
    sets = ", ".join(f"{k} = %s" for k in values)
    db_rows(
        tenant,
        f"UPDATE schedules.occurrences SET {sets} WHERE id = %s",  # noqa: S608  (test helper, fixed keys)
        (*values.values(), occurrence_id),
    )


def test_edit_series_moves_only_unedited_future_to_dos(api, tenant, db_rows):
    """AC-004-05, BR-004-03, plan A9."""
    created = create(
        api, tenant, locations=[LONDON], rule={"kind": "daily", "start": "2027-01-07"}
    ).json()
    rows = occurrences(db_rows, tenant, created["id"])
    edited, started, plain = rows[2], rows[3], rows[4]
    moved_to = edited["starts_at"] + timedelta(hours=5)
    _mark(
        db_rows,
        tenant,
        edited["id"],
        edited=True,
        starts_at=moved_to,
        ends_at=moved_to + timedelta(hours=2),
    )
    _mark(db_rows, tenant, started["id"], status=2)
    b = body(locations=[LONDON], rule={"kind": "daily", "start": "2027-01-07"}, startTime="10:00")
    res = api.client.put(f"{BASE}/schedules/{created['id']}", json=b, headers=api.as_user(tenant))
    assert res.status_code == 200, res.text
    after = {r["id"]: r for r in occurrences(db_rows, tenant, created["id"])}
    assert after[edited["id"]]["starts_at"] == moved_to
    assert after[started["id"]]["starts_at"] == started["starts_at"]
    assert plain["id"] not in after
    by_day = {}
    for r in after.values():
        by_day.setdefault(r["slot_date"], []).append(r)
    assert all(len(v) == 1 for v in by_day.values()), "one occurrence per day, edited kept"
    replaced = [r for r in after.values() if r["id"] not in {edited["id"], started["id"]}]
    london = ZoneInfo("Europe/London")  # 10:00 local is 09:00 UTC from 28 March
    assert {r["starts_at"].astimezone(london).hour for r in replaced} == {10}
    log = db_rows(
        tenant,
        "SELECT action FROM schedules.activity_log WHERE entity_id = %s ORDER BY at",
        (created["id"],),
    )
    assert [r["action"] for r in log] == ["create", "edit"]


def test_edit_needs_the_edit_action(api, tenant):
    created = create(api, tenant).json()
    res = api.client.put(
        f"{BASE}/schedules/{created['id']}",
        json=body(),
        headers=api.as_user(tenant, actions=[VIEW, CREATE, OTHERS]),
    )
    assert res.status_code == 403


def test_archive_hides_future_to_dos_and_restore_brings_them_back(api, tenant, db_rows):
    """FR-004-10."""
    created = create(api, tenant, locations=[LONDON]).json()
    rows = occurrences(db_rows, tenant, created["id"])
    _mark(db_rows, tenant, rows[0]["id"], status=2)
    headers = api.as_user(tenant)
    res = api.client.post(f"{BASE}/schedules/{created['id']}/archive", headers=headers)
    assert res.status_code == 200, res.text
    assert res.json()["status"] == "archived"
    after = {r["id"]: r for r in occurrences(db_rows, tenant, created["id"])}
    assert after[rows[0]["id"]]["archived"] is False
    assert all(r["archived"] for r in after.values() if r["id"] != rows[0]["id"])
    again = api.client.post(f"{BASE}/schedules/{created['id']}/archive", headers=headers)
    assert again.status_code == 409
    assert again.json()["error"]["code"] == "already_archived"
    restored = api.client.post(f"{BASE}/schedules/{created['id']}/restore", headers=headers)
    assert restored.status_code == 200
    assert restored.json()["status"] == "active"
    assert not any(r["archived"] for r in occurrences(db_rows, tenant, created["id"]))
    assert (
        api.client.post(
            f"{BASE}/schedules/{created['id']}/archive",
            headers=api.as_user(tenant, actions=[VIEW, EDIT, OTHERS]),
        ).status_code
        == 403
    )


def test_activity_lists_changes_newest_first(api, tenant):
    created = create(api, tenant).json()
    headers = api.as_user(tenant)
    api.client.post(f"{BASE}/schedules/{created['id']}/archive", headers=headers)
    res = api.client.get(f"{BASE}/schedules/{created['id']}/activity", headers=headers)
    assert res.status_code == 200, res.text
    items = res.json()["items"]
    assert [i["action"] for i in items] == ["archive", "create"]
    assert items[0]["userId"] == ME
    assert items[0]["userName"] == "Ada Lovelace"
    assert res.json()["total"] == 2
