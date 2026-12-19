"""Occurrence actions (004 T8; FR-004-14 to 17; BR-004-04; AC-004-04, 06; plan A8, A10).

The clock is fixed at conftest NOW (Wednesday 6 January 2027 12:00 UTC).
"""

from datetime import timedelta

from getaudits_schedules.access import ALL_ACTIONS, EDIT, LOCK, OTHERS, REASSIGN, SKIP, VIEW

from .conftest import NOW
from .test_schedules_api import (
    BASE,
    LONDON,
    ME,
    OTHER_USER,
    SAFETY,
    STOCK,
    _mark,
    create,
    occurrences,
)

THIRD = "3" * 32


def daily(api, tenant, **over):
    over.setdefault("rule", {"kind": "daily", "start": "2027-01-07"})
    res = create(api, tenant, locations=[LONDON], **over)
    assert res.status_code == 201, res.text
    return res.json()


def act(api, headers, occurrence_id, action, json=None):
    return api.client.post(
        f"{BASE}/occurrences/{occurrence_id}/{action}", json=json, headers=headers
    )


def get(api, headers, occurrence_id):
    res = api.client.get(f"{BASE}/occurrences/{occurrence_id}", headers=headers)
    assert res.status_code == 200, res.text
    return res.json()


def without(*actions):
    return [a for a in ALL_ACTIONS if a not in actions]


def test_skip_needs_the_capability_and_a_reason(api, tenant, db_rows):
    """AC-004-04, FR-004-16."""
    occ = occurrences(db_rows, tenant, daily(api, tenant)["id"])[0]
    no_skip = api.as_user(tenant, actions=without(SKIP))
    refused = act(api, no_skip, occ["id"], "skip", {"reason": "Closed for works"})
    assert refused.status_code == 403
    assert get(api, api.as_user(tenant), occ["id"])["status"] != "skipped"
    headers = api.as_user(tenant)
    short = act(api, headers, occ["id"], "skip", {"reason": " ab "})
    assert short.status_code == 422
    done = act(api, headers, occ["id"], "skip", {"reason": "Closed for works"})
    assert done.status_code == 200, done.text
    out = done.json()
    assert out["status"] == "skipped"
    assert out["skipReason"] == "Closed for works"
    assert out["skippedByName"] == "Ada Lovelace"
    again = act(api, headers, occ["id"], "skip", {"reason": "Closed for works"})
    assert again.status_code == 409
    assert again.json()["error"]["code"] == "not_skippable"


def test_missed_can_be_skipped_but_started_cannot(api, tenant, db_rows):
    rows = occurrences(db_rows, tenant, daily(api, tenant)["id"])
    _mark(
        db_rows,
        tenant,
        rows[0]["id"],
        starts_at=NOW - timedelta(hours=3),
        ends_at=NOW - timedelta(hours=2),
    )
    _mark(db_rows, tenant, rows[1]["id"], status=2)
    headers = api.as_user(tenant)
    assert (
        act(api, headers, rows[0]["id"], "skip", {"reason": "Missed, site shut"}).status_code == 200
    )
    started = act(api, headers, rows[1]["id"], "skip", {"reason": "Too late now"})
    assert started.status_code == 409


def test_lock_and_unlock(api, tenant, db_rows):
    """FR-004-17."""
    occ = occurrences(db_rows, tenant, daily(api, tenant)["id"])[0]
    assert (
        act(api, api.as_user(tenant, actions=without(LOCK)), occ["id"], "lock").status_code == 403
    )
    headers = api.as_user(tenant)
    locked = act(api, headers, occ["id"], "lock")
    assert locked.status_code == 200, locked.text
    assert locked.json()["locked"] is True
    assert act(api, headers, occ["id"], "unlock").json()["locked"] is False
    log = db_rows(
        tenant,
        "SELECT action FROM schedules.activity_log WHERE entity_id = %s ORDER BY at, id",
        (occ["id"],),
    )
    assert sorted(r["action"] for r in log) == ["lock", "unlock"]


def test_reassign(api, tenant, db_rows):
    """FR-004-15, plan A8."""
    created = daily(api, tenant)
    occ = occurrences(db_rows, tenant, created["id"])[0]
    people = {"assignees": [{"id": OTHER_USER, "name": "Grace Hopper"}]}
    assert (
        act(
            api, api.as_user(tenant, actions=without(REASSIGN)), occ["id"], "reassign", people
        ).status_code
        == 403
    )
    own_only = api.as_user(tenant, actions=without(OTHERS))
    refused = act(api, own_only, occ["id"], "reassign", people)
    assert refused.status_code == 403
    assert refused.json()["error"]["code"] == "others_not_allowed"
    headers = api.as_user(tenant)
    done = act(api, headers, occ["id"], "reassign", people)
    assert done.status_code == 200, done.text
    assert done.json()["assignees"] == [{"id": OTHER_USER, "name": "Grace Hopper"}]
    assert done.json()["edited"] is True
    empty = act(api, headers, occ["id"], "reassign", {"assignees": []})
    assert empty.status_code == 422
    # The series edit keeps the reassigned occurrence (plan A9).
    res = api.client.put(f"{BASE}/schedules/{created['id']}", json=_series_body(), headers=headers)
    assert res.status_code == 200, res.text
    assert get(api, headers, occ["id"])["assignees"][0]["id"] == OTHER_USER


def _series_body():
    from .test_schedules_api import body

    return body(
        locations=[LONDON], rule={"kind": "daily", "start": "2027-01-07"}, startTime="10:00"
    )


def test_each_mode_reassign_takes_one_person(api, tenant, db_rows):
    created = daily(api, tenant, assigneeMode="each", assignees=[ME, OTHER_USER])
    rows = occurrences(db_rows, tenant, created["id"])
    mine = next(r for r in rows if r["assignee_key"] == ME)
    headers = api.as_user(tenant)
    two = act(
        api,
        headers,
        mine["id"],
        "reassign",
        {"assignees": [{"id": THIRD, "name": "C"}, {"id": ME, "name": "A"}]},
    )
    assert two.status_code == 422
    assert two.json()["error"]["code"] == "one_assignee"
    taken = act(
        api, headers, mine["id"], "reassign", {"assignees": [{"id": OTHER_USER, "name": "G"}]}
    )
    assert taken.status_code == 409
    assert taken.json()["error"]["code"] == "slot_taken"
    ok = act(api, headers, mine["id"], "reassign", {"assignees": [{"id": THIRD, "name": "C"}]})
    assert ok.status_code == 200, ok.text


def test_edit_this_event(api, tenant, db_rows):
    """FR-004-14."""
    created = daily(api, tenant, checklists=[SAFETY, STOCK])
    occ = next(
        r for r in occurrences(db_rows, tenant, created["id"]) if r["checklist_id"] == SAFETY
    )
    headers = api.as_user(tenant)
    change = {"date": "2027-01-09", "startTime": "14:30", "durationMinutes": 60}
    assert (
        api.client.put(
            f"{BASE}/occurrences/{occ['id']}",
            json=change,
            headers=api.as_user(tenant, actions=without(EDIT)),
        ).status_code
        == 403
    )
    res = api.client.put(f"{BASE}/occurrences/{occ['id']}", json=change, headers=headers)
    assert res.status_code == 200, res.text
    out = res.json()
    assert out["startsAt"] == "2027-01-09T14:30:00Z"
    assert out["endsAt"] == "2027-01-09T15:30:00Z"
    assert out["edited"] is True
    past = api.client.put(
        f"{BASE}/occurrences/{occ['id']}",
        json={"date": "2027-01-05", "startTime": "09:00", "durationMinutes": 60},
        headers=headers,
    )
    assert past.status_code == 422
    assert past.json()["error"]["code"] == "window_in_past"
    unknown = api.client.put(
        f"{BASE}/occurrences/{occ['id']}",
        json={**change, "checklistId": "e" * 32},
        headers=headers,
    )
    assert unknown.status_code == 422
    assert unknown.json()["error"]["code"] == "unknown_checklist"
    clash = api.client.put(
        f"{BASE}/occurrences/{occ['id']}", json={**change, "checklistId": STOCK}, headers=headers
    )
    assert clash.status_code == 409
    assert clash.json()["error"]["code"] == "slot_taken"
    _mark(db_rows, tenant, occ["id"], status=3)
    done = api.client.put(f"{BASE}/occurrences/{occ['id']}", json=change, headers=headers)
    assert done.status_code == 409
    assert done.json()["error"]["code"] == "not_editable"


def test_auditor_acts_only_on_own_occurrences(api, tenant, db_rows):
    theirs = occurrences(db_rows, tenant, daily(api, tenant, assignees=[OTHER_USER])["id"])[0]
    auditor = api.as_user(tenant, actions=[VIEW, SKIP])
    res = act(api, auditor, theirs["id"], "skip", {"reason": "Not mine to skip"})
    assert res.status_code == 403
    assert res.json()["error"]["code"] == "out_of_scope"


def test_split_this_and_following(api, tenant, db_rows):
    """AC-004-06, plan A10."""
    from .test_schedules_api import body

    created = daily(api, tenant)
    rows = occurrences(db_rows, tenant, created["id"])
    fifth = rows[4]
    assert str(fifth["slot_date"]) == "2027-01-11"
    headers = api.as_user(tenant)
    change = body(
        locations=[LONDON],
        rule={"kind": "daily", "start": "2027-01-07"},
        startTime="15:00",
        title="Afternoon walk",
    )
    res = api.client.post(f"{BASE}/occurrences/{fifth['id']}/split", json=change, headers=headers)
    assert res.status_code == 201, res.text
    new = res.json()
    assert new["rule"]["start"] == "2027-01-11"
    assert new["title"] == "Afternoon walk"
    old = api.client.get(f"{BASE}/schedules/{created['id']}", headers=headers).json()
    assert old["rule"]["end"] == "until"
    assert old["rule"]["until"] == "2027-01-10"
    kept = occurrences(db_rows, tenant, created["id"])
    assert [r["id"] for r in kept] == [r["id"] for r in rows[:4]]
    moved = occurrences(db_rows, tenant, new["id"])
    assert str(moved[0]["slot_date"]) == "2027-01-11"
    assert moved[0]["starts_at"].hour == 15
    first = api.client.post(
        f"{BASE}/occurrences/{rows[0]['id']}/split", json=change, headers=headers
    )
    assert first.status_code == 422
    assert first.json()["error"]["code"] == "use_edit_series"


def test_occurrence_activity(api, tenant, db_rows):
    occ = occurrences(db_rows, tenant, daily(api, tenant)["id"])[0]
    headers = api.as_user(tenant)
    act(api, headers, occ["id"], "lock")
    act(api, headers, occ["id"], "skip", {"reason": "Closed for works"})
    res = api.client.get(f"{BASE}/occurrences/{occ['id']}/activity", headers=headers)
    assert res.status_code == 200, res.text
    assert [a["action"] for a in res.json()["items"]] == ["skip", "lock"]
    assert res.json()["items"][0]["after"]["skipReason"] == "Closed for works"
    assert res.json()["items"][0]["userName"] == "Ada Lovelace"


def test_summary_names_people_added_by_reassigning(api, tenant, db_rows):
    """FR-004-23: an assignee who is not among the schedule's people keeps their name."""
    occ = occurrences(db_rows, tenant, daily(api, tenant)["id"])[0]
    headers = api.as_user(tenant)
    moved = act(
        api, headers, occ["id"], "reassign", {"assignees": [{"id": THIRD, "name": "Cy Third"}]}
    )
    assert moved.status_code == 200, moved.text
    res = api.client.get(
        f"{BASE}/occurrences/summary",
        params={"groupBy": "assignee", "from": "2027-01-07", "to": "2027-01-07"},
        headers=headers,
    )
    assert res.status_code == 200, res.text
    assert {g["id"]: g["name"] for g in res.json()["groups"]}[THIRD] == "Cy Third"
