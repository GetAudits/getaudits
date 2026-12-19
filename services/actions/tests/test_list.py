"""The actions list, its overview counts, filter options and CSV export (006 T10; FR-006-16, 30;
AC-006-11; plan A23)."""

import csv
import io
from datetime import timedelta

from getaudits_actions.access import CREATE, EDIT, VIEW

from .helpers import NOW
from .test_lifecycle import ACTIONS, post, raised, resolve, worker


def page(api, headers, **params) -> dict:
    r = api.client.get(ACTIONS, params=params, headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


def numbers(api, headers, **params) -> list[str]:
    return sorted(a["number"] for a in page(api, headers, size=100, **params)["items"])


def three(api, tenant, platform):
    """ACT-000001 open (Bea), ACT-000002 submitted (Cal), ACT-000003 overdue open (Dee)."""
    a, _, bea = raised(api, tenant, platform)
    b, _, cal = raised(api, tenant, platform, assignee_name="Cal Cook")
    h = worker(api, tenant, cal)
    resolve(api, b, h)
    assert post(api, f"{b['id']}/submit", h).status_code == 200
    c, _, dee = raised(api, tenant, platform, assignee_name="Dee Dunn")
    return a, b, c, bea, cal, dee


def overdue(db_rows, tenant, action):
    db_rows(
        tenant,
        "UPDATE actions.actions SET due_at = %s WHERE id = %s RETURNING id",
        (NOW - timedelta(hours=2), action["id"]),
    )


def test_filters_search_and_overview_counts_match_the_rows(api, tenant, platform, db_rows):
    a, b, c, bea, _, _ = three(api, tenant, platform)
    overdue(db_rows, tenant, c)
    admin = api.as_user(tenant)
    assert numbers(api, admin) == [a["number"], b["number"], c["number"]]
    assert numbers(api, admin, status="submitted") == [b["number"]]
    assert numbers(api, admin, status="overdue") == [c["number"]]
    assert numbers(api, admin, search="cal cook") == [b["number"]]
    assert numbers(api, admin, search=a["number"]) == [a["number"]]
    assert numbers(api, admin, assigneeId=bea) == [a["number"]]
    assert numbers(api, admin, locationId=c["locationId"]) == [c["number"]]
    r = api.client.get(f"{ACTIONS}/overview", headers=admin)
    assert r.status_code == 200, r.text
    counts = r.json()
    assert counts == {
        "all": 3,
        "open": 2,
        "inProgress": 0,
        "submitted": 1,
        "rejected": 0,
        "closed": 0,
        "overdue": 1,
    }
    for status, key in (("open", "open"), ("submitted", "submitted"), ("overdue", "overdue")):
        assert page(api, admin, status=status)["total"] == counts[key]


def test_assignment_toggle_repeat_toggle_and_archived(api, tenant, platform, db_rows):
    a, b, _, bea, _, _ = three(api, tenant, platform)
    me = worker(api, tenant, bea, (VIEW, EDIT, CREATE, "action:portal:others"))
    assert numbers(api, me, assignment="mine") == [a["number"]]
    raiser = api.as_user(tenant)
    assert len(numbers(api, raiser, assignment="raised")) == 3
    db_rows(
        tenant,
        "UPDATE actions.actions SET repeat_of = %s WHERE id = %s RETURNING id",
        (a["id"], b["id"]),
    )
    assert numbers(api, raiser, repeat="repeats") == [b["number"]]
    assert post(api, f"{a['id']}/archive", raiser).status_code == 200
    assert a["number"] not in numbers(api, raiser)
    assert numbers(api, raiser, archived="true") == [a["number"]]


def test_people_without_others_see_only_their_own(api, tenant, platform):
    a, _, _, bea, _, _ = three(api, tenant, platform)
    assert numbers(api, worker(api, tenant, bea)) == [a["number"]]


def test_sorting_and_paging(api, tenant, platform):
    three(api, tenant, platform)
    admin = api.as_user(tenant)
    first = page(api, admin, size=2, sort="number", direction="asc")
    assert [x["number"] for x in first["items"]] == ["ACT-000001", "ACT-000002"]
    assert (first["total"], first["totalPages"]) == (3, 2)
    assert api.client.get(ACTIONS, params={"size": 101}, headers=admin).status_code == 422


def test_filter_options_come_from_visible_actions(api, tenant, platform):
    three(api, tenant, platform)
    r = api.client.get(f"{ACTIONS}/filters", headers=api.as_user(tenant))
    assert r.status_code == 200, r.text
    options = r.json()
    assert len(options["locations"]) == 3
    assert {p["name"] for p in options["assignees"]} == {"Bea Brown", "Cal Cook", "Dee Dunn"}
    assert options["priorities"] == ["Medium"]
    assert options["actionTypes"] == ["Corrective"]


def test_export_holds_the_filtered_rows_and_chosen_columns_in_local_time(api, tenant, platform):
    """AC-006-11."""
    a, b, _, _, _, _ = three(api, tenant, platform)
    admin = api.as_user(tenant)
    r = api.client.get(
        f"{ACTIONS}/export",
        params={"status": "open", "columns": "number,title,locationName,dueAt,assignees"},
        headers=admin,
    )
    assert r.status_code == 200, r.text
    assert r.headers["content-type"].startswith("text/csv")
    text = r.content.decode("utf-8")
    assert text.startswith("\ufeff")
    rows = list(csv.reader(io.StringIO(text.lstrip("\ufeff"))))
    assert rows[0] == ["Action number", "Title", "Location", "Due", "Assignees"]
    assert sorted(r[0] for r in rows[1:]) == sorted([a["number"], "ACT-000003"])
    assert b["number"] not in [r[0] for r in rows[1:]]
    due = next(r[3] for r in rows[1:] if r[0] == a["number"])
    assert due.endswith("(Europe/London)")
    bad = api.client.get(f"{ACTIONS}/export", params={"columns": "nope"}, headers=admin)
    assert bad.status_code == 422
