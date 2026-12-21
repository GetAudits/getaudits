"""Management view: managers, contracts and benchmarking (009 T11; FR-009-14 to 16; plan A9).

Default period: 8 December 2026 to 6 January 2027. The data set and the figures worked out by
hand:

Audits (submitted)       location  auditor  score  answered  failed
  A1                     North     Ann      80     4 (1 N/A) 1
  A2                     North     Ben      60     2         2
  A3                     South     Cal      90     2         0
  A5                     West      Cal      40     2         1
  A4 (before the period) West      Ann      50     -         -

Actions   location  assignee           status   due      closed   repeat  audit
  X1      North     Ann                open     1 Jan    -        yes     A1
  X2      North     Cal                closed   10 Jan   3 Jan    no      -
  X3      South     fixit.example      closed   2 Jan    4 Jan    no      -
  X4      South     fixit.example,     open     3 Jan    -        no      -
                    acme-contractors.example
  X5      North     Ben                closed   none     3 Jan    yes     A2

Managers: Meg (team Ann and Ben, region North region) and Max (team Cal, no region node).
North and South are in North region; West has none.
"""

from datetime import UTC, datetime

import pytest
from getaudits_shared.ids import new_id

NOW = datetime(2027, 1, 6, 12, 0, tzinfo=UTC)
COMPANY, K1 = "c" * 32, "1" * 32
NORTH, SOUTH, WEST = "b" * 32, "d" * 32, "e" * 32
SITES = {NORTH: "North", SOUTH: "South", WEST: "West"}
ANN, BEN, CAL = "a" * 32, "f" * 32, "9" * 32
MEG, MAX = "7" * 32, "8" * 32
REGION = {"id": "6" * 32, "name": "North region"}
FULL = ("analytics:portal:view", "analytics:portal:archive")


def audit(db_rows, tenant, location, day, percentage, auditor, answers=()):
    audit_id = new_id()
    db_rows(
        tenant,
        "INSERT INTO analytics.audit_facts (tenant_id, audit_id, status, report_no, company_id,"
        " company_name, location_id, location_name, checklist_id, checklist_name, audit_date,"
        " time_zone, auditor_id, auditor_name, submitted_at, percentage, failed_count,"
        " changed_at) VALUES (%s, %s, 'submitted', 'AUD-1', %s, 'Acme', %s, %s, %s,"
        " 'Kitchen check', %s, 'Asia/Kolkata', %s, 'Someone', %s, %s, %s, %s)",
        (
            tenant,
            audit_id,
            COMPANY,
            location,
            SITES[location],
            K1,
            day,
            auditor,
            NOW,
            percentage,
            sum(1 for a in answers if a == "fail"),
            NOW,
        ),
    )
    for n, answer in enumerate(answers):
        db_rows(
            tenant,
            "INSERT INTO analytics.answer_facts (tenant_id, audit_id, question_id, checklist_id,"
            " question_type, failed, not_applicable) VALUES (%s, %s, %s, %s, 'choice', %s, %s)",
            (tenant, audit_id, f"q{n}", K1, answer == "fail", answer == "na"),
        )
    return audit_id


def action(
    db_rows,
    tenant,
    location,
    status,
    due,
    *,
    assignees=(),
    domains=(),
    raised="2027-01-01T06:00:00Z",
    closed=None,
    repeat=False,
    audit_id=None,
):
    db_rows(
        tenant,
        "INSERT INTO analytics.action_facts (tenant_id, action_id, number, title, status,"
        " due_at, time_zone, company_id, company_name, location_id, location_name, audit_id,"
        " assignee_ids, assignee_names, raised_at, closed_at, repeat, changed_at,"
        " third_party_domains) VALUES (%s, %s, 'ACT-1', 'Fix it', %s, %s, 'Asia/Kolkata', %s,"
        " 'Acme', %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
        (
            tenant,
            new_id(),
            status,
            due,
            COMPANY,
            location,
            SITES[location],
            audit_id,
            list(assignees),
            ["Someone" for _ in assignees],
            raised,
            closed,
            repeat,
            NOW,
            list(domains),
        ),
    )


@pytest.fixture
def data(db_rows, tenant, services):
    _, platform = services

    def answer(op, tenant_id, args):
        if tenant_id != tenant:
            return {"managers": [], "locations": [], "next": None}
        if op == "team":
            return {
                "managers": [
                    {"id": MAX, "name": "Max", "region": None, "teamIds": [CAL]},
                    {"id": MEG, "name": "Meg", "region": REGION, "teamIds": [ANN, BEN]},
                ]
            }
        regions = {NORTH: REGION, SOUTH: REGION, WEST: None}
        return {
            "locations": [{"id": i, "region": regions[i]} for i in args["ids"] if i in regions],
            "next": None,
        }

    platform.answer = answer
    a1 = audit(
        db_rows, tenant, NORTH, "2027-01-05", 80, ANN, ["pass", "pass", "pass", "fail", "na"]
    )
    a2 = audit(db_rows, tenant, NORTH, "2027-01-04", 60, BEN, ["fail", "fail"])
    audit(db_rows, tenant, SOUTH, "2027-01-03", 90, CAL, ["pass", "pass"])
    audit(db_rows, tenant, WEST, "2027-01-02", 40, CAL, ["pass", "fail"])
    audit(db_rows, tenant, WEST, "2026-11-01", 50, ANN, ["fail"])
    action(
        db_rows,
        tenant,
        NORTH,
        "open",
        "2027-01-01T06:00:00Z",
        assignees=[ANN],
        repeat=True,
        audit_id=a1,
    )
    action(
        db_rows,
        tenant,
        NORTH,
        "closed",
        "2027-01-10T06:00:00Z",
        assignees=[CAL],
        closed="2027-01-03T06:00:00Z",
    )
    action(
        db_rows,
        tenant,
        SOUTH,
        "closed",
        "2027-01-02T06:00:00Z",
        domains=["fixit.example"],
        closed="2027-01-04T06:00:00Z",
    )
    action(
        db_rows,
        tenant,
        SOUTH,
        "open",
        "2027-01-03T06:00:00Z",
        domains=["fixit.example", "acme-contractors.example"],
    )
    action(
        db_rows,
        tenant,
        NORTH,
        "closed",
        None,
        assignees=[BEN],
        raised="2027-01-02T06:00:00Z",
        closed="2027-01-03T06:00:00Z",
        repeat=True,
        audit_id=a2,
    )
    return platform


def get(api, tenant, path, headers=None, **params):
    headers = headers or api.as_user(tenant, FULL)
    return api.client.get(f"/api/analytics/management{path}", headers=headers, params=params)


def test_managers_with_team_figures(api, tenant, data):
    res = get(api, tenant, "/managers")
    assert res.status_code == 200, res.text
    assert res.json()["items"] == [
        {
            "managerId": MAX,
            "managerName": "Max",
            "region": None,
            "teamSize": 1,
            "audits": 2,  # A3 and A5
            "averageScore": 65.0,  # (90 + 40) / 2
            "overdueActions": 0,  # X2 is closed
            "repeatFailures": 0,
        },
        {
            "managerId": MEG,
            "managerName": "Meg",
            "region": REGION,
            "teamSize": 2,
            "audits": 2,  # A1 and A2; A4 is before the period
            "averageScore": 70.0,  # (80 + 60) / 2
            "overdueActions": 1,  # X1, due 1 Jan and open
            "repeatFailures": 2,  # X1 from A1 (Ann) and X5 from A2 (Ben)
        },
    ]


def test_a_manager_drills_down_to_locations(api, tenant, data):
    res = get(api, tenant, f"/managers/{MEG}/locations")
    assert res.status_code == 200, res.text
    assert res.json() == {
        "managerId": MEG,
        "managerName": "Meg",
        "items": [
            {
                "locationId": NORTH,
                "locationName": "North",
                "audits": 2,
                "averageScore": 70.0,
                "overdueActions": 1,
                "repeatFailures": 2,
            }
        ],
    }
    assert get(api, tenant, f"/managers/{ANN}/locations").status_code == 404


def test_contracts_by_third_party_organisation(api, tenant, data):
    res = get(api, tenant, "/contracts")
    assert res.status_code == 200, res.text
    assert res.json()["items"] == [
        {
            "organisation": "acme-contractors.example",
            "assigned": 1,
            "closedOnTime": 0,
            "overdue": 1,  # X4, due 3 Jan
            "averageDaysToClose": None,
        },
        {
            "organisation": "fixit.example",
            "assigned": 2,  # X3 and X4
            "closedOnTime": 0,  # X3 closed 4 Jan, due 2 Jan
            "overdue": 1,
            "averageDaysToClose": 3.0,  # X3: 1 Jan to 4 Jan
        },
    ]


def test_benchmarking_against_tenant_and_region(api, tenant, data):
    res = get(api, tenant, "/benchmarking")
    assert res.status_code == 200, res.text
    body = res.json()
    # Tenant: scores (80 + 60 + 90 + 40) / 4; failed 4 of 10 answered; on time 2 of 3 closed.
    assert body["tenant"] == {"averageScore": 67.5, "failureRate": 40.0, "onTimeClosure": 66.67}
    assert body["total"] == 3
    north, south, west = body["items"]
    assert north == {
        "locationId": NORTH,
        "locationName": "North",
        "region": REGION,
        "audits": 2,
        # 70; 3 failed of 6 answered (the N/A is left out); X2 and X5 closed on time.
        "figures": {"averageScore": 70.0, "failureRate": 50.0, "onTimeClosure": 100.0},
        "tenantDifference": {"averageScore": 2.5, "failureRate": 10.0, "onTimeClosure": 33.33},
        # North region is North and South: (80 + 60 + 90) / 3, 3 of 8, 2 of 3.
        "regionFigures": {"averageScore": 76.67, "failureRate": 37.5, "onTimeClosure": 66.67},
        "regionDifference": {"averageScore": -6.67, "failureRate": 12.5, "onTimeClosure": 33.33},
    }
    assert south["figures"] == {"averageScore": 90.0, "failureRate": 0.0, "onTimeClosure": 0.0}
    assert west["region"] is None and west["regionFigures"] is None
    assert west["regionDifference"] is None
    # West has no closed action: no on time figure, so no difference either.
    assert west["figures"] == {"averageScore": 40.0, "failureRate": 50.0, "onTimeClosure": None}
    assert west["tenantDifference"]["onTimeClosure"] is None


def test_scope_and_filters_apply(api, tenant, data):
    north_only = api.as_user(tenant, FULL, location_ids=[NORTH])
    res = get(api, tenant, "/benchmarking", headers=north_only)
    assert [r["locationId"] for r in res.json()["items"]] == [NORTH]
    res = get(api, tenant, "/benchmarking", location=SOUTH)
    assert [r["locationId"] for r in res.json()["items"]] == [SOUTH]
    meg = next(
        m
        for m in get(api, tenant, "/managers", headers=north_only).json()["items"]
        if m["managerId"] == MEG
    )
    assert meg["audits"] == 2
    res = get(api, tenant, "/managers", **{"from": "2026-11-01", "to": "2026-11-30"})
    meg = next(m for m in res.json()["items"] if m["managerId"] == MEG)
    assert meg["audits"] == 1 and meg["averageScore"] == 50.0  # A4 only


def test_action_figures_need_actions_access(api, tenant, data):
    no_actions = api.as_user(tenant, FULL, sees=("schedules",))
    rows = get(api, tenant, "/managers", headers=no_actions).json()["items"]
    assert {r["overdueActions"] for r in rows} == {None}
    assert {r["repeatFailures"] for r in rows} == {None}
    bench = get(api, tenant, "/benchmarking", headers=no_actions).json()
    assert bench["tenant"]["onTimeClosure"] is None
    assert get(api, tenant, "/contracts", headers=no_actions).status_code == 403


def test_full_analytics_access_is_needed(api, tenant, data):
    viewer = api.as_user(tenant)
    for path in ("/managers", f"/managers/{MEG}/locations", "/contracts", "/benchmarking"):
        assert get(api, tenant, path, headers=viewer).status_code == 403


def test_other_tenants_see_nothing(api, tenant, data):
    other = new_id()
    headers = api.as_user(other, FULL)
    assert get(api, other, "/managers", headers=headers).json()["items"] == []
    assert get(api, other, "/contracts", headers=headers).json()["items"] == []
    bench = get(api, other, "/benchmarking", headers=headers).json()
    assert bench["items"] == []
    assert bench["tenant"] == {"averageScore": None, "failureRate": None, "onTimeClosure": None}


def test_platform_down_is_503(api, tenant, data):
    data.down = True
    res = get(api, tenant, "/managers")
    assert res.status_code == 503
    assert res.json()["error"]["code"] == "platform_unavailable"


def test_benchmarking_figures_cover_every_location_when_rows_are_capped(
    api, tenant, data, monkeypatch
):
    """CodeAnt on #412: tenant figures were summed from at most 5,000 unordered locations."""
    import getaudits_analytics.routes.management as management

    monkeypatch.setattr(management, "MAX_LOCATIONS", 2)
    body = get(api, tenant, "/benchmarking").json()
    assert body["total"] == 3
    assert [r["locationName"] for r in body["items"]] == ["North", "South"]
    assert body["tenant"] == {"averageScore": 67.5, "failureRate": 40.0, "onTimeClosure": 66.67}
