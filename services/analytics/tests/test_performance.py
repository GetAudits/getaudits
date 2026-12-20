"""Performance and performance analysis (007 T12; FR-007-13, 14).

Default period: 8 December 2026 to 6 January 2027 (30 days); the previous period of the same
length is 8 November to 7 December 2026. Figures are worked out next to each assertion.
"""

from datetime import UTC, datetime

from getaudits_shared.ids import new_id

NOW = datetime(2027, 1, 6, 12, 0, tzinfo=UTC)
COMPANY = "c" * 32
SITE_1, SITE_2, SITE_3 = "b" * 32, "d" * 32, "e" * 32
NAMES = {SITE_1: "North", SITE_2: "South", SITE_3: "West"}
K1 = "1" * 32
ANN, BEN = "a" * 32, "f" * 32


def audit(
    db_rows,
    tenant,
    location,
    day,
    percentage,
    *,
    failed=0,
    auditor=ANN,
    started=None,
    submitted=NOW,
    occurrence=None,
):
    db_rows(
        tenant,
        "INSERT INTO analytics.audit_facts (tenant_id, audit_id, status, report_no, company_id,"
        " company_name, location_id, location_name, checklist_id, checklist_name, audit_date,"
        " time_zone, auditor_id, auditor_name, started_at, submitted_at, occurrence_id,"
        " occurrence_starts_at, percentage, failed_count, changed_at) VALUES (%s, %s,"
        " 'submitted', 'AUD-1', %s, 'Acme', %s, %s, %s, 'Kitchen check', %s, 'Asia/Kolkata',"
        " %s, %s, %s, %s, %s, %s, %s, %s, %s)",
        (
            tenant,
            new_id(),
            COMPANY,
            location,
            NAMES[location],
            K1,
            day,
            auditor,
            "Ann" if auditor == ANN else "Ben",
            started,
            submitted,
            new_id() if occurrence else None,
            occurrence,
            percentage,
            failed,
            NOW,
        ),
    )


def get(api, tenant, path, **kwargs):
    headers = kwargs.pop("headers", None) or api.as_user(tenant)
    return api.client.get(f"/api/analytics{path}", headers=headers, **kwargs)


def test_performance_compares_with_the_previous_period(api, db_rows, tenant, services):
    audit(db_rows, tenant, SITE_1, "2027-01-05", 100)
    audit(db_rows, tenant, SITE_1, "2026-12-10", 60, failed=2)
    audit(db_rows, tenant, SITE_1, "2026-12-07", 70, failed=1)  # last day of the previous period
    audit(db_rows, tenant, SITE_2, "2026-11-08", 50)  # first day of the previous period
    audit(db_rows, tenant, SITE_2, "2026-11-07", 10)  # before both periods: ignored
    audit(db_rows, tenant, SITE_3, "2026-12-08", 80)
    res = get(api, tenant, "/performance")
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["groupBy"] == "location"
    assert body["period"] == {"dateFrom": "2026-12-08", "dateTo": "2027-01-06"}
    assert body["previousPeriod"] == {"dateFrom": "2026-11-08", "dateTo": "2026-12-07"}
    north, south, west = body["items"]
    assert north == {
        "id": SITE_1,
        "name": "North",
        "current": {"completed": 2, "averageScore": 80.0, "failedAnswers": 2},
        "previous": {"completed": 1, "averageScore": 70.0, "failedAnswers": 1},
        "completedChange": 1,
        "averageChange": 10.0,
        "failedChange": 1,
        "direction": "up",
    }
    # South had audits only before; there is no average to compare.
    assert south["current"] == {"completed": 0, "averageScore": None, "failedAnswers": 0}
    assert (south["completedChange"], south["averageChange"], south["direction"]) == (
        -1,
        None,
        None,
    )
    assert (west["previous"]["completed"], west["direction"]) == (0, None)


def test_performance_direction_and_grouping(api, db_rows, tenant, services):
    audit(db_rows, tenant, SITE_1, "2027-01-05", 60)
    audit(db_rows, tenant, SITE_1, "2026-12-01", 90)
    audit(db_rows, tenant, SITE_2, "2027-01-05", 75)
    audit(db_rows, tenant, SITE_2, "2026-12-01", 75)
    items = get(api, tenant, "/performance").json()["items"]
    assert [(i["name"], i["averageChange"], i["direction"]) for i in items] == [
        ("North", -30.0, "down"),
        ("South", 0.0, "same"),
    ]
    by_company = get(api, tenant, "/performance", params={"groupBy": "company"}).json()["items"]
    assert [
        (i["name"], i["current"]["completed"], i["previous"]["completed"]) for i in by_company
    ] == [("Acme", 2, 2)]
    assert get(api, tenant, "/performance", params={"groupBy": "auditor"}).status_code == 422


def test_performance_analysis_by_auditor(api, db_rows, tenant, services):
    # Ann: 30 and 60 minutes, failed 1 and 3, scores 100 and 60. The first was submitted on its
    # scheduled day in the location's time zone (5 January in Asia/Kolkata, though the occurrence
    # started on 4 January in UTC); the second a day late.
    audit(
        db_rows,
        tenant,
        SITE_1,
        "2027-01-05",
        100,
        failed=1,
        started=datetime(2027, 1, 5, 4, 30, tzinfo=UTC),
        submitted=datetime(2027, 1, 5, 5, 0, tzinfo=UTC),
        occurrence=datetime(2027, 1, 4, 20, 0, tzinfo=UTC),
    )
    audit(
        db_rows,
        tenant,
        SITE_1,
        "2027-01-03",
        60,
        failed=3,
        started=datetime(2027, 1, 3, 4, 0, tzinfo=UTC),
        submitted=datetime(2027, 1, 3, 5, 0, tzinfo=UTC),
        occurrence=datetime(2027, 1, 2, 4, 0, tzinfo=UTC),
    )
    audit(db_rows, tenant, SITE_2, "2027-01-04", 90, auditor=BEN)
    res = get(api, tenant, "/performance/auditors")
    assert res.status_code == 200, res.text
    ann, ben = res.json()["items"]
    assert ann == {
        "auditorId": ANN,
        "auditorName": "Ann",
        "completed": 2,
        "averageScore": 80.0,
        "averageFailed": 2.0,
        "averageDurationMinutes": 45.0,
        "onScheduledDayShare": 50.0,
    }
    # Ben's audit had no start time and no occurrence: nothing to average.
    assert (ben["averageDurationMinutes"], ben["onScheduledDayShare"]) == (None, None)
    only_ben = get(api, tenant, "/performance/auditors", params={"auditor": BEN}).json()["items"]
    assert [i["auditorName"] for i in only_ben] == ["Ben"]
    assert get(api, tenant, "/performance/auditors", params={"auditor": "x"}).status_code == 422


def test_performance_keeps_to_the_callers_scope(api, db_rows, tenant, services):
    audit(db_rows, tenant, SITE_1, "2027-01-05", 100)
    audit(db_rows, tenant, SITE_2, "2027-01-05", 50, auditor=BEN)
    headers = api.as_user(tenant, location_ids=[SITE_1])
    assert [
        i["name"] for i in get(api, tenant, "/performance", headers=headers).json()["items"]
    ] == ["North"]
    auditors = get(api, tenant, "/performance/auditors", headers=headers).json()["items"]
    assert [i["auditorName"] for i in auditors] == ["Ann"]
