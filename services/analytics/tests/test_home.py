"""Home page figures (007 T10; FR-007-06, 08; BR-007-01 to 04). The seeded data set's figures
are worked out by hand in each assertion's comment."""

from datetime import UTC, datetime

from getaudits_shared.ids import new_id

# The test app's clock (conftest NOW).
NOW = datetime(2027, 1, 6, 12, 0, tzinfo=UTC)

COMPANY = "c" * 32
SITE_1, SITE_2, SITE_3 = "b" * 32, "d" * 32, "e" * 32
K1, K2 = "1" * 32, "2" * 32
USER = "1" * 32


def audit(db_rows, tenant, location, checklist, day, percentage, *, failed=0, status="submitted"):
    audit_id = new_id()
    db_rows(
        tenant,
        "INSERT INTO analytics.audit_facts (tenant_id, audit_id, status, report_no, company_id,"
        " location_id, location_name, checklist_id, checklist_name, audit_date, time_zone,"
        " submitted_at, percentage, failed_count, changed_at) VALUES (%s, %s, %s, 'AUD-1', %s,"
        " %s, %s, %s, %s, %s, 'Asia/Kolkata', %s, %s, %s, %s)",
        (
            tenant,
            audit_id,
            status,
            COMPANY,
            location,
            f"Site {location[0]}",
            checklist,
            f"Checklist {checklist[0]}",
            day,
            NOW if status == "submitted" else None,
            percentage if status == "submitted" else None,
            failed,
            NOW,
        ),
    )
    return audit_id


def answer(db_rows, tenant, audit_id, checklist, question, *, failed=False, na=False):
    db_rows(
        tenant,
        "INSERT INTO analytics.answer_facts (tenant_id, audit_id, question_id, checklist_id,"
        " question_text, question_type, failed, not_applicable) VALUES (%s, %s, %s, %s, %s,"
        " 'single-choice', %s, %s)",
        (tenant, audit_id, question, checklist, f"Question {question}", failed, na),
    )


def action(db_rows, tenant, number, status, due, assignee=USER):
    db_rows(
        tenant,
        "INSERT INTO analytics.action_facts (tenant_id, action_id, number, title, status,"
        " due_at, location_name, assignee_ids, raised_at, changed_at) VALUES (%s, %s, %s,"
        " 'Fix it', %s, %s, 'Site b', %s, %s, %s)",
        (tenant, new_id(), number, status, due, [assignee], NOW, NOW),
    )


def seed(db_rows, tenant):
    # Default period: 8 December 2026 to 6 January 2027; previous: 8 November to 7 December.
    a1 = audit(db_rows, tenant, SITE_1, K1, "2027-01-05", 95)
    a2 = audit(db_rows, tenant, SITE_1, K2, "2027-01-04", 75, failed=1)
    a3 = audit(db_rows, tenant, SITE_2, K1, "2026-12-20", 50, failed=2)
    audit(db_rows, tenant, SITE_2, K1, "2027-01-06", None, status="in_progress")
    audit(db_rows, tenant, SITE_1, K1, "2026-11-20", 60)
    answer(db_rows, tenant, a1, K1, "q1")
    answer(db_rows, tenant, a1, K1, "q3", na=True)
    answer(db_rows, tenant, a2, K2, "q1", failed=True)
    answer(db_rows, tenant, a3, K1, "q1", failed=True)
    answer(db_rows, tenant, a3, K1, "q2", failed=True)
    action(db_rows, tenant, "ACT-1", "open", datetime(2027, 1, 1, tzinfo=UTC))
    action(db_rows, tenant, "ACT-2", "in_progress", datetime(2027, 1, 10, tzinfo=UTC))
    action(db_rows, tenant, "ACT-3", "closed", datetime(2027, 1, 2, tzinfo=UTC))
    action(db_rows, tenant, "ACT-4", "open", None)
    action(db_rows, tenant, "ACT-5", "open", None, assignee="9" * 32)


def wire(services):
    schedules, platform = services

    def schedule_answer(op, tenant, args):
        if op == "occurrence_counts":
            return {"rows": [{"planned": 5, "missed": 1, "completedOnTime": 3, "completedLate": 0}]}
        return {
            "items": [
                {
                    "id": "7" * 32,
                    "scheduleId": "8" * 32,
                    "locationId": SITE_1,
                    "locationName": "Site b",
                    "checklistId": K1,
                    "checklistName": "Checklist 1",
                    "timeZone": "Asia/Kolkata",
                    "startsAt": "2027-01-07T03:30:00+00:00",
                    "endsAt": "2027-01-07T05:30:00+00:00",
                    "status": "to_do",
                }
            ]
        }

    def platform_answer(op, tenant, args):
        sites = [SITE_1, SITE_2, SITE_3]
        if args.get("ids"):
            sites = [s for s in sites if s in args["ids"]]
        return {
            "locations": [{"id": s, "companyId": COMPANY} for s in sites],
            "next": None,
        }

    schedules.answer = schedule_answer
    platform.answer = platform_answer
    return schedules, platform


def test_home_figures_match_the_seeded_data(api, db_rows, tenant, services):
    seed(db_rows, tenant)
    schedules, _ = wire(services)
    res = api.client.get("/api/analytics/home", headers=api.as_user(tenant))
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["period"] == {"dateFrom": "2026-12-08", "dateTo": "2027-01-06"}
    assert body["previousPeriod"] == {"dateFrom": "2026-11-08", "dateTo": "2026-12-07"}

    summary = body["auditsSummary"]
    # Three submitted now, one before (+200 %); the in progress audit is its own figure and is
    # not in the total while the setting is off. Schedules answered 5 planned, 1 missed.
    assert summary["current"] == {
        "completed": 3,
        "inProgress": 1,
        "total": 3,
        "scheduled": 5,
        "missed": 1,
    }
    assert summary["previous"]["completed"] == 1
    assert summary["completedChange"] == 200.0
    scope = next(args for op, args in schedules.calls if op == "occurrence_counts")["scope"]
    assert scope == [
        {
            "entity_ids": [],
            "location_ids": [],
            "checklist_ids": [],
            "department_ids": [],
            "checklist_tag_ids": [],
        }
    ]

    score = body["scoreSummary"]
    # (95 + 75 + 50) / 3 = 73.33 against 60 before; one audit in each band; site e has no audit.
    assert score == {
        "averageScore": 73.33,
        "previousAverage": 60.0,
        "change": 13.33,
        "above90": 1,
        "from70To89": 1,
        "below70": 1,
        "locationsNotAudited": 1,
    }

    trend = body["scoreTrend"]
    assert trend[0]["month"] == "2026-02-01"
    assert trend[-1] == {"month": "2027-01-01", "averageScore": 85.0, "completed": 2}
    assert trend[-2] == {"month": "2026-12-01", "averageScore": 50.0, "completed": 1}
    assert trend[-3] == {"month": "2026-11-01", "averageScore": 60.0, "completed": 1}
    assert len(trend) == 12

    # Checklist 1: (95 + 50) / 2 = 72.5 is lowest, then checklist 2 at 75.
    assert [
        (c["checklistId"], c["averageScore"], c["audits"]) for c in body["checklistScores"]
    ] == [
        (K1, 72.5, 2),
        (K2, 75.0, 1),
    ]
    assert [(loc["locationId"], loc["averageScore"]) for loc in body["locationsAttention"]] == [
        (SITE_2, 50.0),
        (SITE_1, 85.0),
    ]
    # N/A answers are answered but not counted in the failure rate (BR-007-02).
    assert [
        (f["checklistId"], f["questionId"], f["failed"], f["answered"], f["failureRate"])
        for f in body["topFailures"]
    ] == [(K1, "q1", 1, 2, 50.0), (K1, "q2", 1, 1, 100.0), (K2, "q1", 1, 1, 100.0)]

    assert [u["id"] for u in body["myUpcoming"]] == ["7" * 32]
    # Overdue first, then by due date, dateless last; closed and others' actions left out.
    assert [(a["number"], a["overdue"]) for a in body["myActions"]] == [
        ("ACT-1", True),
        ("ACT-2", False),
        ("ACT-4", False),
    ]
    assert body["unavailable"] == []


def test_ac_007_01_a_lite_user_sees_only_their_locations(api, db_rows, tenant, services):
    seed(db_rows, tenant)
    wire(services)
    headers = api.as_user(tenant, location_ids=[SITE_1])
    body = api.client.get("/api/analytics/home", headers=headers).json()
    # Site b only: 95 and 75 now; its one location was audited.
    assert body["auditsSummary"]["current"]["completed"] == 2
    assert body["scoreSummary"]["averageScore"] == 85.0
    assert body["scoreSummary"]["locationsNotAudited"] == 0
    assert [loc["locationId"] for loc in body["locationsAttention"]] == [SITE_1]


def test_panels_without_access_are_left_out(api, db_rows, tenant, services):
    seed(db_rows, tenant)
    schedules, _ = wire(services)
    headers = api.as_user(tenant, sees=())
    body = api.client.get("/api/analytics/home", headers=headers).json()
    assert body["myUpcoming"] is None and body["myActions"] is None
    assert body["auditsSummary"]["current"]["scheduled"] is None
    assert schedules.calls == []


def test_an_unreachable_service_is_named_not_guessed(api, db_rows, tenant, services):
    seed(db_rows, tenant)
    schedules, platform = wire(services)
    schedules.down = platform.down = True
    body = api.client.get("/api/analytics/home", headers=api.as_user(tenant)).json()
    assert body["unavailable"] == ["platform", "schedules"]
    assert body["scoreSummary"]["locationsNotAudited"] is None
    assert body["myUpcoming"] is None
    assert body["auditsSummary"]["current"]["scheduled"] is None
    assert body["scoreSummary"]["averageScore"] == 73.33


def test_filters_and_access_apply(api, db_rows, tenant, services):
    seed(db_rows, tenant)
    wire(services)
    res = api.client.get(
        "/api/analytics/home",
        params={"checklist": K2, "from": "2027-01-01", "to": "2027-01-06"},
        headers=api.as_user(tenant),
    )
    assert res.json()["auditsSummary"]["current"]["completed"] == 1
    bad = api.client.get("/api/analytics/home?from=yesterday", headers=api.as_user(tenant))
    assert bad.status_code == 422 and bad.json()["error"]["code"] == "invalid_filter"
    none = api.client.get("/api/analytics/home", headers=api.as_user(tenant, actions=()))
    assert none.status_code == 403
