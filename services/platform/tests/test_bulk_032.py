"""Change many at once (feature 032 T1, T2; FR-032-02 to 09; AC-032-01 to 09)."""

import time

import pytest
from getaudits_shared.ids import new_id

API = "/api/platform"


@pytest.fixture
def two(seed_factory):
    return list(seed_factory().values())


@pytest.fixture
def tenant(two):
    return two[0]


@pytest.fixture
def owner(api, tenant):
    return api.as_user(tenant, "owner")


@pytest.fixture
def run(api, owner):
    """Call a route and give the body, after checking the status."""

    def call(method, path, body=None, *, want=200, h=None):
        r = api.client.request(method, f"{API}{path}", headers=h or owner, json=body)
        assert r.status_code == want, r.text
        return r.json()

    return call


@pytest.fixture
def items(run):
    def read(change, h=None):
        rows = run("GET", f"/bulk/{change['id']}/items?size=100", h=h)["items"]
        return {r["id"]: r for r in rows}

    return read


def _roles(run):
    return {r["name"]: r["id"] for r in run("GET", "/roles?size=100")["items"]}


def _user(run, tenant, kind):
    return run("GET", f"/users/{tenant['users'][kind]['id']}")


def _ids(tenant, *kinds):
    return [tenant["users"][k]["id"] for k in kinds]


def _seats(migrated_db, tenant, tier, seats):
    with migrated_db.admin() as conn:
        conn.execute(
            "INSERT INTO platform.licence_seats (tenant_id, licence_type, seats)"
            " VALUES (%s, %s, %s)"
            " ON CONFLICT (tenant_id, licence_type) DO UPDATE SET seats = excluded.seats",
            (tenant["tenant_id"], tier, seats),
        )


def _age(migrated_db, change, column, hours):
    with migrated_db.admin() as conn:
        conn.execute(
            f"UPDATE platform.bulk_changes SET {column} = {column} - make_interval(hours => %s)"  # noqa: S608  (a column named in this file)
            " WHERE id = %s",
            (hours, change["id"]),
        )


def test_many_locations_are_checked_applied_and_logged(run, items, tenant):
    one, two_ = tenant["locations"]
    change = run(
        "POST",
        "/bulk/locations/check",
        {"ids": [one, two_], "change": {"addTags": ["cold"], "timeZone": "Asia/Kolkata"}},
        want=201,
    )
    assert change["counts"] == {"ready": 2}
    assert change["summary"] == "Tags, Time zone"
    assert run("GET", f"/locations/{two_}")["timeZone"] == "Europe/London"  # nothing saved yet
    fields = {f["field"]: f for f in items(change)[two_]["fields"]}
    assert fields["timeZone"] == {
        "field": "timeZone",
        "before": "Europe/London",
        "after": "Asia/Kolkata",
    }
    assert fields["tags"]["after"] == "demo, cold"
    assert [f["field"] for f in items(change)[one]["fields"]] == ["tags"]

    done = run("POST", f"/bulk/{change['id']}/apply")
    assert done["counts"] == {"changed": 2} and done["canUndo"] is True
    after = run("GET", f"/locations/{two_}")
    assert (after["timeZone"], after["tags"]) == ("Asia/Kolkata", ["demo", "cold"])


def test_everything_a_search_matches_and_what_already_has_the_value(run, tenant):
    change = run(
        "POST",
        "/bulk/locations/check",
        {"match": {"search": "Site"}, "change": {"timeZone": "Asia/Kolkata"}},
        want=201,
    )
    assert change["counts"] == {"ready": 1, "same": 1}


def test_a_record_out_of_reach_is_not_found_and_says_nothing(
    run, items, api, tenant, two, schedules_user
):
    one, other = tenant["locations"]
    mine = schedules_user(
        tenant,
        ["location:portal:view", "location:portal:edit"],
        location_ids=[one],
        feature="feat:locations",
    )
    h = api.headers(mine["sub"], tenant["tenant_id"])
    foreign = two[1]["locations"][0]
    change = run(
        "POST",
        "/bulk/locations/check",
        {"ids": [one, other, foreign], "change": {"addTags": ["cold"]}},
        want=201,
        h=h,
    )
    assert change["counts"] == {"ready": 1, "refused": 2}
    seen = items(change, h)
    for hidden in (other, foreign):
        assert seen[hidden]["name"] == seen[hidden]["reason"] == "Not found"
        assert seen[hidden]["fields"] == []


def test_who_may_not_edit_cannot_check(run, api, tenant):
    h = api.as_user(tenant, "auditor")
    body = {"ids": tenant["locations"], "change": {"addTags": ["cold"]}}
    run("POST", "/bulk/locations/check", body, want=403, h=h)
    body = {"ids": _ids(tenant, "multi"), "change": {"addTags": ["cold"]}}
    run("POST", "/bulk/users/check", body, want=403, h=h)
    run("GET", "/bulk", want=403, h=h)


def test_seats_are_counted_over_the_whole_change(run, items, tenant, migrated_db):
    _seats(migrated_db, tenant, "FULL", 4)  # the Owner and the administrator hold two
    people = _ids(tenant, "auditor", "multi", "scoped")
    change = run(
        "POST",
        "/bulk/users/check",
        {"ids": people, "change": {"roleId": _roles(run)["Admin"]}},
        want=201,
    )
    assert change["counts"] == {"ready": 2, "refused": 1}
    third = items(change)[people[2]]
    assert third["reason"] == "No Full licence seats are available"
    assert run("POST", f"/bulk/{change['id']}/apply")["counts"] == {"changed": 2, "refused": 1}
    first = _user(run, tenant, "auditor")
    assert (first["roleName"], first["licenceType"]) == ("Admin", "FULL")
    assert _user(run, tenant, "scoped")["licenceType"] == "LITE"


def test_the_owner_keeps_their_role_and_no_line_loops(run, items, tenant):
    roles, (boss, a, b) = _roles(run), _ids(tenant, "owner", "admin", "auditor")
    change = run(
        "POST",
        "/bulk/users/check",
        {"ids": [boss, a], "change": {"roleId": roles["Auditor"]}},
        want=201,
    )
    assert items(change)[boss]["reason"] == "The Owner's role and licence cannot be changed"
    assert items(change)[a]["state"] == "ready"
    run("PUT", f"/users/{a}", {"reportsToUserId": boss})
    change = run(
        "POST",
        "/bulk/users/check",
        {"ids": [boss, a, b], "change": {"reportsToUserId": a}},
        want=201,
    )
    seen = items(change)
    assert seen[boss]["reason"] == "This would make a reporting loop"
    assert seen[a]["reason"] == "Reports to must be another user"
    assert seen[b]["fields"] == [
        {"field": "reportsTo", "before": "None", "after": _user(run, tenant, "admin")["name"]}
    ]


def test_what_is_wrong_for_everyone_is_refused_at_once(run, tenant):
    ids = tenant["locations"]
    for change in (
        {"addTags": ["no-such-tag"]},
        {"hierarchyNodeId": new_id()},
        {"timeZone": "Mars/Base"},
        {"timeZone": None},
        {"addTags": ["cold"], "removeTags": ["cold"]},
        {},
        {"addTags": []},
    ):
        run("POST", "/bulk/locations/check", {"ids": ids, "change": change}, want=422)
    good = {"addTags": ["cold"]}
    run("POST", "/bulk/locations/check", {"change": good}, want=422)
    run("POST", "/bulk/locations/check", {"ids": ids, "match": {}, "change": good}, want=422)


def test_an_edit_since_the_check_is_left_alone(run, items, tenant):
    a, b = _ids(tenant, "auditor", "scoped")
    change = run(
        "POST", "/bulk/users/check", {"ids": [a, b], "change": {"addTags": ["night"]}}, want=201
    )
    run("PUT", f"/users/{a}", {"tags": ["north"]})
    assert run("POST", f"/bulk/{change['id']}/apply")["counts"] == {"changed": 1, "skipped": 1}
    assert items(change)[a]["reason"] == "Someone has changed this since"
    assert _user(run, tenant, "auditor")["tags"] == ["north"]
    assert _user(run, tenant, "scoped")["tags"] == ["night"]


def test_applying_twice_saves_once(run, tenant, migrated_db):
    a = _ids(tenant, "auditor")[0]
    change = run(
        "POST", "/bulk/users/check", {"ids": [a], "change": {"addTags": ["night"]}}, want=201
    )
    first = run("POST", f"/bulk/{change['id']}/apply")
    assert run("POST", f"/bulk/{change['id']}/apply") == first
    with migrated_db.admin() as conn:
        rows = conn.execute(
            "SELECT after ->> 'bulkChangeId' FROM platform.activity_log"
            " WHERE entity_type = 'user' AND entity_id = %s AND action = 'update'",
            (a,),
        ).fetchall()
    assert rows == [(change["id"],)]


def test_undo_puts_values_back_except_where_changed_again(run, items, tenant):
    roles, (a, b) = _roles(run), _ids(tenant, "auditor", "scoped")
    site = tenant["locations"][0]
    asked = {"roleId": roles["Admin"], "addLocations": [site], "reportsToUserId": None}
    change = run("POST", "/bulk/users/check", {"ids": [a, b], "change": asked}, want=201)
    run("POST", f"/bulk/{change['id']}/apply")
    assert _user(run, tenant, "auditor")["responsibleLocationIds"] == [site]
    run("PUT", f"/users/{b}", {"responsibleLocationIds": []})
    done = run("POST", f"/bulk/{change['id']}/undo")
    assert done["counts"] == {"undone": 1, "kept": 1}
    assert done["canUndo"] is False and done["undoneAt"]
    back = _user(run, tenant, "auditor")
    assert (back["roleName"], back["licenceType"], back["responsibleLocationIds"]) == (
        "Auditor",
        "LITE",
        [],
    )
    assert _user(run, tenant, "scoped")["roleName"] == "Admin"
    assert items(change)[b]["reason"] == "Someone has changed this since"
    assert run("POST", f"/bulk/{change['id']}/undo")["counts"] == done["counts"]


def test_a_check_lasts_an_hour_and_undo_a_day(run, tenant, migrated_db):
    a = _ids(tenant, "auditor")[0]
    body = {"ids": [a], "change": {"addTags": ["night"]}}
    old = run("POST", "/bulk/users/check", body, want=201)
    _age(migrated_db, old, "created_at", 2)
    assert run("POST", f"/bulk/{old['id']}/apply", want=409)["error"]["code"] == "check_expired"
    assert run("POST", f"/bulk/{old['id']}/undo", want=409)["error"]["code"] == "not_applied"
    change = run("POST", "/bulk/users/check", body, want=201)
    run("POST", f"/bulk/{change['id']}/apply")
    _age(migrated_db, change, "applied_at", 25)
    assert run("GET", f"/bulk/{change['id']}")["canUndo"] is False
    assert run("POST", f"/bulk/{change['id']}/undo", want=409)["error"]["code"] == "undo_expired"


def test_past_changes_are_the_persons_own_and_all_of_them_for_an_owner(run, api, tenant, two):
    admin, a = api.as_user(tenant, "admin"), _ids(tenant, "auditor")[0]
    body = {"ids": [a], "change": {"addTags": ["night"]}}
    owners = run("POST", "/bulk/users/check", body, want=201)
    run("POST", f"/bulk/{owners['id']}/apply")
    body["change"] = {"addTags": ["cold"]}
    theirs = run("POST", "/bulk/users/check", body, want=201, h=admin)
    assert run("GET", "/bulk", h=admin)["total"] == 0  # checked, not applied
    run("POST", f"/bulk/{theirs['id']}/apply", want=403)  # not even an Owner applies another's
    run("POST", f"/bulk/{theirs['id']}/apply", h=admin)
    assert [c["id"] for c in run("GET", "/bulk", h=admin)["items"]] == [theirs["id"]]
    assert [c["id"] for c in run("GET", "/bulk")["items"]] == [theirs["id"], owners["id"]]
    for path in ("", "/items"):
        run("GET", f"/bulk/{owners['id']}{path}", want=404, h=admin)
    run("POST", f"/bulk/{owners['id']}/undo", want=404, h=admin)
    assert run("POST", f"/bulk/{theirs['id']}/undo")["counts"] == {"undone": 1}

    foreign = api.as_user(two[1], "owner")
    run("GET", f"/bulk/{owners['id']}", want=404, h=foreign)
    run("POST", f"/bulk/{owners['id']}/undo", want=404, h=foreign)
    assert run("GET", "/bulk", h=foreign)["total"] == 0


def test_five_hundred_records_fit_and_more_are_refused(run, tenant, migrated_db):
    with migrated_db.admin() as conn, conn.transaction():
        conn.execute(
            "INSERT INTO platform.locations"
            " (id, tenant_id, company_id, name, code, tags, time_zone)"
            " SELECT md5(%s || n), %s, %s, 'Bulk ' || n, %s || n, '{}', 'Europe/London'"
            " FROM generate_series(1, 501) n",
            (tenant["tenant_id"], tenant["tenant_id"], tenant["companies"][0], new_id()[:8]),
        )
    change = {"addTags": ["cold"], "timeZone": "Asia/Kolkata"}
    body = {"match": {"name": "Bulk"}, "change": change}
    error = run("POST", "/bulk/locations/check", body, want=422)["error"]
    assert error["code"] == "too_many" and "501" in error["message"]
    page = [run("GET", f"/locations?name=Bulk&size=100&page={p}")["items"] for p in range(1, 6)]
    body = {"ids": [r["id"] for rows in page for r in rows], "change": change}
    times = []
    for path in ("/bulk/locations/check", None, None):
        start = time.perf_counter()
        if path:
            made = run("POST", path, body, want=201)
        else:
            step = "undo" if len(times) == 2 else "apply"
            made = run("POST", f"/bulk/{made['id']}/{step}")
        times.append(time.perf_counter() - start)
    print("500 records, seconds to check, apply, undo:", [round(t, 2) for t in times])
    assert made["counts"] == {"undone": 500}
    assert max(times) < 10
