"""Saved views and CSV export of the audits list (006 T4; FR-006-29; plan A23)."""

import csv
import io

from getaudits_audits.access import ALL_ACTIONS, VIEW
from getaudits_shared.ids import new_id

from .test_events_006 import submitted_audit

VIEWS = "/api/audits/views"
EXPORT = "/api/audits/audits/export"


def make_view(api, headers, **over):
    body = {
        "list": "audits",
        "name": f"View {new_id()[:6]}",
        "query": {"status": "submitted", "columns": ["reportNo", "score"]},
        "shared": False,
    } | over
    return api.client.post(VIEWS, json=body, headers=headers)


def test_views_are_private_unless_shared_and_only_the_owner_changes_them(api, tenant):
    me = api.as_user(tenant)
    other = api.as_user(tenant, user_id=new_id(), name="Grace Hopper")
    mine = make_view(api, me, name="Mine")
    assert mine.status_code == 201, mine.text
    shared = make_view(api, me, name="Team", shared=True)
    assert shared.status_code == 201
    assert make_view(api, me, name="Mine").json()["error"]["code"] == "name_taken"
    seen = api.client.get(VIEWS, params={"list": "audits"}, headers=other).json()
    names = [v["name"] for v in seen]
    assert "Team" in names and "Mine" not in names
    team = next(v for v in seen if v["name"] == "Team")
    assert team["mine"] is False and team["ownerName"] == "Ada Lovelace"
    view_id = mine.json()["id"]
    refused = api.client.put(
        f"{VIEWS}/{view_id}",
        json={"name": "Taken", "query": {}, "shared": True},
        headers=other,
    )
    assert refused.status_code in (403, 404)
    changed = api.client.put(
        f"{VIEWS}/{view_id}",
        json={"name": "Mine renamed", "query": {"status": "in_progress"}, "shared": False},
        headers=me,
    )
    assert changed.status_code == 200, changed.text
    assert changed.json()["query"] == {"status": "in_progress"}
    assert api.client.post(f"{VIEWS}/{view_id}/archive", headers=me).status_code == 200
    left = [v["name"] for v in api.client.get(VIEWS, params={"list": "audits"}, headers=me).json()]
    assert "Mine renamed" not in left


def test_view_checks(api, tenant):
    me = api.as_user(tenant)
    assert make_view(api, me, list="nope").status_code == 422
    assert make_view(api, me, name="").status_code == 422
    assert make_view(api, me, query={"x": "y" * 5000}).status_code == 422
    no_view = api.as_user(tenant, actions=[a for a in ALL_ACTIONS if a != VIEW])
    assert make_view(api, no_view).status_code == 403


def test_another_tenant_never_sees_a_shared_view(api, tenant):
    make_view(api, api.as_user(tenant), name="Shared here", shared=True)
    elsewhere = api.client.get(VIEWS, params={"list": "audits"}, headers=api.as_user(new_id()))
    assert [v["name"] for v in elsewhere.json()] == []


def test_export_holds_the_filtered_rows_and_chosen_columns(api, tenant, in_tenant):
    submitted_audit(api, tenant, in_tenant)
    res = api.client.get(
        EXPORT,
        params={
            "columns": "reportNo,locationName,percentage,rating,updatedAt",
            "status": "submitted",
        },
        headers=api.as_user(tenant),
    )
    assert res.status_code == 200, res.text
    assert res.headers["content-type"].startswith("text/csv")
    assert "attachment" in res.headers["content-disposition"]
    text = res.content.decode("utf-8")
    assert text.startswith("\ufeff")
    rows = list(csv.reader(io.StringIO(text.removeprefix("\ufeff"))))
    assert rows[0] == ["Report number", "Location", "Percentage", "Rating", "Updated"]
    body = [r for r in rows[1:] if r[2] == "66.7"]
    assert body, rows
    assert body[0][3] == "Poor"
    # Times are shown in the location's own zone, with the zone named.
    assert body[0][4].endswith(")") and "(" in body[0][4]


def test_export_checks_columns_access_and_size(api, tenant, in_tenant, monkeypatch):
    me = api.as_user(tenant)
    assert api.client.get(EXPORT, params={"columns": "nope"}, headers=me).status_code == 422
    no_view = api.as_user(tenant, actions=[a for a in ALL_ACTIONS if a != VIEW])
    refused = api.client.get(EXPORT, params={"columns": "reportNo"}, headers=no_view)
    assert refused.status_code == 403
    submitted_audit(api, tenant, in_tenant)
    from getaudits_audits.routes import lifecycle

    monkeypatch.setattr(lifecycle, "EXPORT_LIMIT", 0)
    big = api.client.get(EXPORT, params={"columns": "reportNo"}, headers=me)
    assert big.status_code == 422
    assert big.json()["error"]["code"] == "too_many_rows"
