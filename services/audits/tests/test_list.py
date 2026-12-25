"""The audits list: filters, search, sort, paging, archived and own only (005 T8; FR-005-22 to
26; AC-005-09)."""

from getaudits_audits.access import CREATE, EDIT, VIEW

from .helpers import COMPANY, DEPARTMENT, LOCATION, OTHER, OTHER_COMPANY, checklist
from .test_audits_api import URL, started
from .test_lifecycle import answer_all, post


def listed(api, tenant, headers=None, **params) -> dict:
    r = api.client.get(f"{URL}/audits", params=params, headers=headers or api.as_user(tenant))
    assert r.status_code == 200, r.text
    return r.json()


def world(api, tenant, in_tenant) -> dict:
    fire = checklist(in_tenant, tenant, name="Fire safety")
    food = checklist(in_tenant, tenant, name="Food hygiene", departments=["9" * 32], tags=[])
    other_site = {"id": "41" * 16, "code": "LOC-2", "name": "Harbour", "timeZone": "UTC"}
    a = answer_all(api, tenant, started(api, tenant, fire, auditDate="2027-01-02"), fire)
    post(api, tenant, a, "submit")
    b = started(
        api,
        tenant,
        food,
        auditDate="2027-01-05",
        companyId=OTHER_COMPANY,
        companyName="Company Two",
        location=other_site,
        auditorId=OTHER,
        auditorName="Grace Hopper",
    )
    c = started(api, tenant, fire, auditDate="2026-12-20")
    post(api, tenant, c, "archive", {"reason": "Duplicate"})
    return {"a": a["id"], "b": b["id"], "c": c["id"]}


def ids(page) -> list[str]:
    return [i["id"] for i in page["items"]]


def test_list_shows_the_columns_and_hides_archived(api, tenant, in_tenant):
    w = world(api, tenant, in_tenant)
    page = listed(api, tenant)
    assert set(ids(page)) == {w["a"], w["b"]}
    assert (page["total"], page["page"], page["size"]) == (2, 1, 25)
    row = next(i for i in page["items"] if i["id"] == w["a"])
    assert row == {
        "id": w["a"],
        "reportNo": row["reportNo"],
        "companyId": COMPANY,
        "companyName": "Company One",
        "checklistId": row["checklistId"],
        "checklistName": "Fire safety",
        "versionNumber": 1,
        "departmentIds": [DEPARTMENT],
        "locationId": LOCATION,
        "locationName": "Main street",
        "timeZone": "Europe/London",
        "auditDate": "2027-01-02",
        "updatedAt": row["updatedAt"],
        "auditorId": "1" * 32,
        "auditorName": "Ada Lovelace",
        "status": "submitted",
        "archived": False,
        "score": 1,
        "maxScore": 1,
        "percentage": 100,
        "rating": "good",
        "failedCount": 0,
        "marks": "pp",
        "approvalStatus": "none",
        "personSeenId": None,
        "personSeenName": None,
        "groupRef": None,
        "groupName": None,
    }
    assert ids(listed(api, tenant, archived="true")) == [w["c"]]


def test_filters(api, tenant, in_tenant):
    w = world(api, tenant, in_tenant)
    assert ids(listed(api, tenant, dateFrom="2027-01-03")) == [w["b"]]
    assert ids(listed(api, tenant, dateTo="2027-01-03")) == [w["a"]]
    assert ids(listed(api, tenant, companyId=OTHER_COMPANY)) == [w["b"]]
    assert ids(listed(api, tenant, locationId=LOCATION)) == [w["a"]]
    assert ids(listed(api, tenant, departmentId=DEPARTMENT)) == [w["a"]]
    assert ids(listed(api, tenant, auditorId=OTHER)) == [w["b"]]
    assert ids(listed(api, tenant, status="submitted")) == [w["a"]]
    assert ids(listed(api, tenant, status="in_progress")) == [w["b"]]
    assert ids(listed(api, tenant, scoreMin=50)) == [w["a"]]
    assert ids(listed(api, tenant, scoreMax=50)) == [w["b"]]  # running score 0 so far
    assert ids(listed(api, tenant, versionNumber=2)) == []
    a = listed(api, tenant, status="submitted")["items"][0]
    assert ids(listed(api, tenant, checklistId=a["checklistId"])) == [w["a"]]
    r = api.client.get(
        f"{URL}/audits",
        params={"dateFrom": "2027-01-05", "dateTo": "2027-01-01"},
        headers=api.as_user(tenant),
    )
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "invalid_range"


def test_search_sort_and_paging(api, tenant, in_tenant):
    w = world(api, tenant, in_tenant)
    assert ids(listed(api, tenant, search="harbour")) == [w["b"]]
    assert ids(listed(api, tenant, search="grace")) == [w["b"]]
    assert ids(listed(api, tenant, search="hygiene")) == [w["b"]]
    report = listed(api, tenant, search="fire")["items"][0]["reportNo"]
    assert ids(listed(api, tenant, search=report.lower())) == [w["a"]]
    assert ids(listed(api, tenant, sort="auditDate", direction="asc")) == [w["a"], w["b"]]
    assert ids(listed(api, tenant, sort="auditorName", direction="desc")) == [w["b"], w["a"]]
    first = listed(api, tenant, size=10, sort="auditDate", direction="desc")
    assert ids(first) == [w["b"], w["a"]]
    r = api.client.get(f"{URL}/audits", params={"size": 7}, headers=api.as_user(tenant))
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "invalid_size"


def test_without_others_only_own_audits_are_listed(api, tenant, in_tenant):
    """AC-005-09."""
    w = world(api, tenant, in_tenant)
    mine = api.as_user(tenant, [VIEW, CREATE, EDIT])
    assert ids(listed(api, tenant, headers=mine)) == [w["a"]]
    grace = api.as_user(tenant, [VIEW], user_id=OTHER, name="Grace")
    assert ids(listed(api, tenant, headers=grace)) == [w["b"]]
    company_only = api.as_user(tenant, entity_ids=[OTHER_COMPANY])
    assert ids(listed(api, tenant, headers=company_only)) == [w["b"]]
    r = api.client.get(f"{URL}/audits", headers=api.as_user(tenant, [CREATE]))
    assert r.status_code == 403


def test_filter_options_come_from_what_the_caller_can_see(api, tenant, in_tenant):
    """FR-005-23: names for the filters without the platform's company or user permissions."""
    world(api, tenant, in_tenant)
    r = api.client.get(f"{URL}/audits/filters", headers=api.as_user(tenant))
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["companies"] == [
        {"id": COMPANY, "name": "Company One"},
        {"id": OTHER_COMPANY, "name": "Company Two"},
    ]
    assert [c["name"] for c in out["checklists"]] == ["Fire safety", "Food hygiene"]
    assert all(c["versions"] == [1] for c in out["checklists"])
    assert [loc["name"] for loc in out["locations"]] == ["Harbour", "Main street"]
    assert [a["name"] for a in out["auditors"]] == ["Ada Lovelace", "Grace Hopper"]
    assert sorted(out["departmentIds"]) == sorted([DEPARTMENT, "9" * 32])
    own = api.client.get(f"{URL}/audits/filters", headers=api.as_user(tenant, [VIEW])).json()
    assert [a["name"] for a in own["auditors"]] == ["Ada Lovelace"]
    assert (
        api.client.get(f"{URL}/audits/filters", headers=api.as_user(tenant, [CREATE])).status_code
        == 403
    )


def test_marks_follow_each_audits_own_answers_and_stay_in_the_tenant(
    api, tenant, in_tenant, migrated_db
):
    """023 FR-023-05: one letter per visible question; an unreadable version gives none."""
    w = world(api, tenant, in_tenant)
    assert {i["id"]: i["marks"] for i in listed(api, tenant)["items"]} == {
        w["a"]: "pp",
        w["b"]: "oo",
    }
    assert listed(api, tenant, headers=api.as_user("f" * 32))["items"] == []

    with migrated_db.admin() as conn:
        conn.execute(
            "UPDATE audits.checklist_versions SET content = %s::jsonb WHERE version_id ="
            " (SELECT version_id FROM audits.audits WHERE id = %s)",
            ('{"pages": 1}', w["b"]),
        )
    found = {i["id"]: i["marks"] for i in listed(api, tenant)["items"]}
    assert found[w["a"]] == "pp"
    assert found[w["b"]] is None
