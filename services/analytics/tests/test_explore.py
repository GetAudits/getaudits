"""Analytics dashboard, summary and trends (007 T11; FR-007-09 to 12; AC-007-02).

The figures of the seeded data set are worked out by hand next to each assertion. The default
period is 8 December 2026 to 6 January 2027 (the test clock is 6 January 2027).
"""

from datetime import UTC, datetime

from getaudits_shared.ids import new_id

NOW = datetime(2027, 1, 6, 12, 0, tzinfo=UTC)

COMPANY = "c" * 32
SITE_1, SITE_2 = "b" * 32, "d" * 32
K1 = "1" * 32
EXPORTER = ("analytics:portal:view", "analytics:portal:export")


def audit(db_rows, tenant, location, day, percentage, *, failed=0, report="AUD-1"):
    audit_id = new_id()
    db_rows(
        tenant,
        "INSERT INTO analytics.audit_facts (tenant_id, audit_id, status, report_no, company_id,"
        " company_name, location_id, location_name, checklist_id, checklist_name, audit_date,"
        " time_zone, submitted_at, percentage, failed_count, changed_at) VALUES (%s, %s,"
        " 'submitted', %s, %s, 'Acme', %s, %s, %s, 'Kitchen check', %s, 'Asia/Kolkata', %s, %s,"
        " %s, %s)",
        (
            tenant,
            audit_id,
            report,
            COMPANY,
            location,
            "North" if location == SITE_1 else "South",
            K1,
            day,
            NOW,
            percentage,
            failed,
            NOW,
        ),
    )
    return audit_id


def answer(
    db_rows,
    tenant,
    audit_id,
    question,
    labels,
    *,
    failed=False,
    na=False,
    score=None,
    max_score=None,
    comment=None,
):
    db_rows(
        tenant,
        "INSERT INTO analytics.answer_facts (tenant_id, audit_id, question_id, checklist_id,"
        " question_text, section_id, section_title, question_type, option_ids, option_labels,"
        " score, max_score, failed, not_applicable, comment) VALUES (%s, %s, %s, %s, %s, 's1',"
        " 'Hygiene', 'single-choice', %s, %s, %s, %s, %s, %s, %s)",
        (
            tenant,
            audit_id,
            question,
            K1,
            f"Question {question}",
            [label.lower() for label in labels],
            labels,
            score,
            max_score,
            failed,
            na,
            comment,
        ),
    )


def seed(db_rows, tenant):
    """q1 failed in 3 of the 4 audits that answered it (AC-007-02); a fifth audit marked it not
    applicable. q2 failed in 1 of 2."""
    a1 = audit(db_rows, tenant, SITE_1, "2027-01-05", 100, report="AUD-1")
    a2 = audit(db_rows, tenant, SITE_1, "2027-01-04", 50, failed=2, report="AUD-2")
    a3 = audit(db_rows, tenant, SITE_2, "2026-12-20", 0, failed=1, report="AUD-3")
    a4 = audit(db_rows, tenant, SITE_2, "2026-12-21", 80, failed=1, report="AUD-4")
    a5 = audit(db_rows, tenant, SITE_2, "2026-12-22", 90, report="AUD-5")
    answer(db_rows, tenant, a1, "q1", ["Yes"], score=1, max_score=1)
    answer(
        db_rows, tenant, a2, "q1", ["No"], failed=True, score=0, max_score=1, comment="Broken door"
    )
    answer(
        db_rows, tenant, a3, "q1", ["No"], failed=True, score=0, max_score=1, comment="Still broken"
    )
    answer(db_rows, tenant, a4, "q1", ["No"], failed=True, score=0, max_score=1)
    answer(db_rows, tenant, a5, "q1", ["N/A"], na=True)
    answer(db_rows, tenant, a1, "q2", ["Yes"], score=1, max_score=1)
    answer(db_rows, tenant, a2, "q2", ["No"], failed=True, score=0, max_score=1)
    return {"a2": a2, "a3": a3}


def get(api, tenant, path, **kwargs):
    headers = kwargs.pop("headers", None) or api.as_user(tenant)
    return api.client.get(f"/api/analytics{path}", headers=headers, **kwargs)


# Dashboard (FR-007-09, 10)


def test_question_table_counts_failures_without_not_applicable(api, db_rows, tenant, services):
    seed(db_rows, tenant)
    res = get(api, tenant, "/dashboard/questions")
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["total"] == 2
    first, second = body["items"]
    # Sorted by failure rate, highest first: q1 75 %, q2 50 %.
    assert first == {
        "checklistId": K1,
        "checklistName": "Kitchen check",
        "questionId": "q1",
        "questionText": "Question q1",
        "sectionTitle": "Hygiene",
        "answered": 4,  # the not applicable answer is left out (AC-007-02)
        "failed": 3,
        "failureRate": 75.0,
        "averageScore": 25.0,  # 1, 0, 0, 0 out of 1
        "comments": 2,
    }
    assert second["questionId"] == "q2"
    assert (second["answered"], second["failed"], second["failureRate"]) == (2, 1, 50.0)


def test_question_table_sorts_and_pages(api, db_rows, tenant, services):
    seed(db_rows, tenant)
    res = get(
        api,
        tenant,
        "/dashboard/questions",
        params={"sort": "failureRate", "order": "asc", "size": 1},
    )
    body = res.json()
    assert (body["total"], body["totalPages"]) == (2, 2)
    assert [i["questionId"] for i in body["items"]] == ["q2"]
    page_2 = get(api, tenant, "/dashboard/questions", params={"order": "asc", "size": 1, "page": 2})
    assert [i["questionId"] for i in page_2.json()["items"]] == ["q1"]
    bad = get(api, tenant, "/dashboard/questions", params={"sort": "password"})
    assert bad.status_code == 422
    assert bad.json()["error"]["code"] == "invalid_sort"


def test_question_table_keeps_to_the_callers_scope(api, db_rows, tenant, services):
    seed(db_rows, tenant)
    headers = api.as_user(tenant, location_ids=[SITE_1])
    items = get(api, tenant, "/dashboard/questions", headers=headers).json()["items"]
    q1 = next(i for i in items if i["questionId"] == "q1")
    # North only: AUD-1 passed, AUD-2 failed.
    assert (q1["answered"], q1["failed"], q1["failureRate"], q1["comments"]) == (2, 1, 50.0, 1)


def test_question_detail_shows_distribution_and_linked_comments(api, db_rows, tenant, services):
    ids = seed(db_rows, tenant)
    res = get(api, tenant, f"/dashboard/questions/{K1}/q1")
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["questionText"] == "Question q1"
    assert (body["answered"], body["failed"], body["notApplicable"]) == (4, 3, 1)
    assert body["distribution"] == [
        {"label": "No", "count": 3, "share": 75.0},
        {"label": "Yes", "count": 1, "share": 25.0},
    ]
    # Newest first, each linked to its audit (AC-007-02).
    assert [
        (c["auditId"], c["reportNo"], c["locationName"], c["auditDate"], c["comment"])
        for c in body["comments"]["items"]
    ] == [
        (ids["a2"], "AUD-2", "North", "2027-01-04", "Broken door"),
        (ids["a3"], "AUD-3", "South", "2026-12-20", "Still broken"),
    ]
    assert body["comments"]["total"] == 2


def test_question_detail_outside_scope_is_not_found(api, db_rows, tenant, services):
    seed(db_rows, tenant)
    res = get(api, tenant, f"/dashboard/questions/{K1}/q9")
    assert res.status_code == 404
    assert res.json()["error"]["code"] == "not_found"
    other = api.as_user(tenant, checklist_ids=["9" * 32])
    assert get(api, tenant, f"/dashboard/questions/{K1}/q1", headers=other).status_code == 404


# Summary (FR-007-11)


def test_summary_by_location_with_total(api, db_rows, tenant, services):
    seed(db_rows, tenant)
    res = get(api, tenant, "/summary", params={"groupBy": "location"})
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["groupBy"] == "location"
    north, south = body["items"]
    assert north == {
        "id": SITE_1,
        "name": "North",
        "completed": 2,
        "averageScore": 75.0,
        "lowestScore": 50.0,
        "highestScore": 100.0,
        "failedAnswers": 2,
        "above90": 1,
        "from70To89": 0,
        "below70": 1,
        "inProgress": None,  # only counted when the tenant setting includes them (T14)
    }
    # South: 0, 80, 90.
    assert (
        south["completed"],
        south["averageScore"],
        south["lowestScore"],
        south["highestScore"],
    ) == (3, 56.67, 0.0, 90.0)
    assert (south["above90"], south["from70To89"], south["below70"], south["failedAnswers"]) == (
        1,
        1,
        1,
        2,
    )
    # The total is over audits, not an average of the rows: (100 + 50 + 0 + 80 + 90) / 5.
    total = body["total"]
    assert (
        total["completed"],
        total["averageScore"],
        total["lowestScore"],
        total["highestScore"],
    ) == (5, 64.0, 0.0, 100.0)
    assert (total["failedAnswers"], total["above90"], total["from70To89"], total["below70"]) == (
        4,
        2,
        1,
        2,
    )


def test_summary_groups_by_company_and_checklist(api, db_rows, tenant, services):
    seed(db_rows, tenant)
    by_company = get(api, tenant, "/summary", params={"groupBy": "company"}).json()
    assert [(r["id"], r["name"], r["completed"]) for r in by_company["items"]] == [
        (COMPANY, "Acme", 5)
    ]
    by_checklist = get(api, tenant, "/summary", params={"groupBy": "checklist"}).json()
    assert [(r["id"], r["name"]) for r in by_checklist["items"]] == [(K1, "Kitchen check")]
    bad = get(api, tenant, "/summary", params={"groupBy": "auditor"})
    assert bad.status_code == 422


def test_summary_export_needs_export_access_and_is_csv(api, db_rows, tenant, services):
    seed(db_rows, tenant)
    refused = get(api, tenant, "/summary/csv", params={"groupBy": "location"})
    assert refused.status_code == 403
    res = get(
        api,
        tenant,
        "/summary/csv",
        params={"groupBy": "location"},
        headers=api.as_user(tenant, EXPORTER),
    )
    assert res.status_code == 200, res.text
    assert res.headers["content-type"].startswith("text/csv")
    assert 'filename="analytics-summary-location.csv"' in res.headers["content-disposition"]
    lines = res.content.decode("utf-8-sig").splitlines()
    assert lines[0] == (
        "Location,Audits completed,Average score,Lowest score,Highest score,Failed answers,"
        "90 and above,70 to 89,Below 70"
    )
    assert lines[1] == "North,2,75.0,50.0,100.0,2,1,0,1"
    assert lines[-1] == "Total,5,64.0,0.0,100.0,4,2,1,2"


# Trends (FR-007-12)


def test_trends_by_month_count_each_choice(api, db_rows, tenant, services):
    seed(db_rows, tenant)
    res = get(api, tenant, "/trends", params={"interval": "month"})
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["periods"] == ["2026-12-01", "2027-01-01"]
    series = {s["label"]: s["counts"] for s in body["series"]}
    # December: q1 No (AUD-3, AUD-4) and N/A (AUD-5); January: q1 Yes and No, q2 Yes and No.
    assert series == {"No": [2, 2], "Yes": [0, 2], "N/A": [1, 0]}
    assert [s["label"] for s in body["series"]] == ["No", "Yes", "N/A"]  # most picked first
    assert body["truncated"] is False


def test_trends_by_week_start_on_monday(api, db_rows, tenant, services):
    seed(db_rows, tenant)
    body = get(api, tenant, "/trends", params={"interval": "week"}).json()
    assert body["periods"] == ["2026-12-07", "2026-12-14", "2026-12-21", "2026-12-28", "2027-01-04"]
    series = {s["label"]: s["counts"] for s in body["series"]}
    # 20 December is a Sunday (week of the 14th); 21 and 22 December fall in the next week.
    assert series["No"] == [0, 1, 1, 0, 2]
    assert series["N/A"] == [0, 0, 1, 0, 0]


def test_trends_filter_by_choice_pattern_and_text(api, db_rows, tenant, services):
    seed(db_rows, tenant)

    def labels(**params):
        body = get(api, tenant, "/trends", params={"interval": "month", **params}).json()
        return {s["label"]: s["counts"] for s in body["series"]}

    assert labels(pattern="failed") == {"No": [2, 2]}
    assert labels(pattern="passed") == {"Yes": [0, 2]}
    assert labels(pattern="na") == {"N/A": [1, 0]}
    assert labels(choiceText="ye") == {"Yes": [0, 2]}
    assert labels(choiceText="%") == {}  # wildcards are matched as text
    bad = get(api, tenant, "/trends", params={"pattern": "maybe"})
    assert bad.status_code == 422


def test_trends_chart_keeps_ten_lines_and_groups_the_rest(api, db_rows, tenant, services):
    a = audit(db_rows, tenant, SITE_1, "2027-01-05", 100)
    for i in range(12):
        answer(db_rows, tenant, a, f"m{i:02d}", [f"Choice {i:02d}"] * 1)
    extra = audit(db_rows, tenant, SITE_1, "2027-01-05", 100)
    for i in range(10):
        answer(db_rows, tenant, extra, f"m{i:02d}", [f"Choice {i:02d}"])
    body = get(api, tenant, "/trends", params={"interval": "month"}).json()
    assert len(body["series"]) == 12  # the table keeps every choice
    chart = body["chart"]
    assert len(chart) == 11
    assert [s["label"] for s in chart[:10]] == [f"Choice {i:02d}" for i in range(10)]
    assert chart[10] == {"label": "Other", "counts": [0, 2]}  # Choice 10 and 11, once each


def test_explore_needs_analytics_access(api, db_rows, tenant, services):
    headers = api.as_user(tenant, actions=())
    for path in ("/dashboard/questions", "/summary", "/trends"):
        assert get(api, tenant, path, headers=headers).status_code == 403


def test_default_period_includes_audits_already_dated_tomorrow_east_of_utc(
    api, db_rows, tenant, services
):
    """At 12:00 UTC on 6 January it is already 7 January in some zones; an audit dated then
    is counted, and the period still starts 30 days back from the date it ends on."""
    seed(db_rows, tenant)
    a6 = audit(db_rows, tenant, SITE_1, "2027-01-07", 0, failed=1, report="AUD-6")
    answer(db_rows, tenant, a6, "q2", ["No"], failed=True, score=0, max_score=1)
    res = get(api, tenant, "/dashboard/questions")
    assert res.status_code == 200, res.text
    q2 = next(item for item in res.json()["items"] if item["questionId"] == "q2")
    assert (q2["answered"], q2["failed"]) == (3, 2)


def test_default_period_ends_on_the_utc_date_without_later_audits(api, db_rows, tenant, services):
    """No audit is dated after 6 January, so the period is 8 December to 6 January and an
    audit dated 7 December stays out."""
    seed(db_rows, tenant)
    old = audit(db_rows, tenant, SITE_1, "2026-12-07", 0, failed=1, report="AUD-7")
    answer(db_rows, tenant, old, "q2", ["No"], failed=True, score=0, max_score=1)
    res = get(api, tenant, "/dashboard/questions")
    q2 = next(item for item in res.json()["items"] if item["questionId"] == "q2")
    assert (q2["answered"], q2["failed"]) == (2, 1)
