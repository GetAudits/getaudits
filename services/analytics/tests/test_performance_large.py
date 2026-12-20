"""Every analytics page answers in under 2 seconds on a large tenant (007 T15; plan R1).

One tenant gets 20,000 submitted audits over a year (50 locations, 5 checklists, 4 companies),
5 answers each (100,000 rows) and 5,000 actions, made with generate_series. Each page is asked
for the whole year, the widest period a user can choose, as a user with full access."""

import time

import pytest

AUDITS, ANSWERS_PER_AUDIT, ACTIONS = 20_000, 5, 5_000
YEAR = {"from": "2026-01-07", "to": "2027-01-06"}  # 365 days ending on the test clock's today
LIMIT_SECONDS = 2.0
CHECKLIST = f"{3000000:032x}"  # checklist of rows where n % 5 = 0

SEED = [
    # Audits: location, checklist and company come from the row number; dates spread over the year.
    """
    INSERT INTO analytics.audit_facts (tenant_id, audit_id, status, report_no, company_id,
      company_name, location_id, location_name, checklist_id, checklist_name, checklist_kind,
      department_ids, checklist_tag_ids, auditor_id, auditor_name, audit_date, time_zone,
      started_at, submitted_at, percentage, score, max_score, failed_count,
      incident_category, changed_at)
    SELECT %(t)s, lpad(to_hex(n), 32, '0'), 'submitted', 'AUD-' || n,
      lpad(to_hex(1000000 + n %% 4), 32, '0'), 'Company ' || n %% 4,
      lpad(to_hex(2000000 + n %% 50), 32, '0'), 'Site ' || n %% 50,
      lpad(to_hex(3000000 + n %% 5), 32, '0'), 'Checklist ' || n %% 5,
      CASE WHEN n %% 10 = 0 THEN 'incident' ELSE 'audit' END, '{}', '{}',
      lpad(to_hex(4000000 + n %% 30), 32, '0'), 'Auditor ' || n %% 30,
      date '2027-01-06' - (n %% 365), 'Asia/Kolkata',
      timestamptz '2027-01-06 08:00+00' - make_interval(days => n %% 365),
      timestamptz '2027-01-06 09:00+00' - make_interval(days => n %% 365),
      n %% 101, n %% 101, 100, n %% 4,
      CASE WHEN n %% 10 = 0 THEN 'Category ' || n %% 3 END, now()
    FROM generate_series(1, %(audits)s) AS n
    """,
    """
    INSERT INTO analytics.answer_facts (tenant_id, audit_id, question_id, checklist_id,
      question_text, section_id, section_title, question_type, option_ids, option_labels,
      score, max_score, failed, not_applicable)
    SELECT %(t)s, lpad(to_hex(n), 32, '0'), lpad(to_hex(q), 32, '0'),
      lpad(to_hex(3000000 + n %% 5), 32, '0'), 'Question ' || q, lpad(to_hex(9), 32, '0'),
      'Section', 'single-choice', ARRAY[lpad(to_hex((n + q) %% 2), 32, '0')],
      ARRAY[CASE WHEN (n + q) %% 2 = 0 THEN 'Yes' ELSE 'No' END],
      (n + q + 1) %% 2, 1, (n + q) %% 2 = 1, false
    FROM generate_series(1, %(audits)s) AS n, generate_series(1, %(answers)s) AS q
    """,
    """
    INSERT INTO analytics.action_facts (tenant_id, action_id, number, title, status, priority,
      due_at, time_zone, company_id, company_name, location_id, location_name, checklist_id,
      checklist_name, audit_id, report_no, assignee_ids, assignee_names, raised_at, closed_at,
      changed_at)
    SELECT %(t)s, lpad(to_hex(5000000 + n), 32, '0'), 'ACT-' || n, 'Action ' || n,
      (ARRAY['open', 'in_progress', 'submitted', 'closed'])[1 + n %% 4],
      (ARRAY['Low', 'Medium', 'High'])[1 + n %% 3],
      timestamptz '2027-01-06 12:00+00' - make_interval(days => n %% 300 - 30), 'Asia/Kolkata',
      lpad(to_hex(1000000 + n %% 4), 32, '0'), 'Company ' || n %% 4,
      lpad(to_hex(2000000 + n %% 50), 32, '0'), 'Site ' || n %% 50,
      lpad(to_hex(3000000 + n %% 5), 32, '0'), 'Checklist ' || n %% 5,
      lpad(to_hex(n * 4), 32, '0'), 'AUD-' || n * 4,
      ARRAY[lpad(to_hex(4000000 + n %% 30), 32, '0')], ARRAY['Auditor ' || n %% 30],
      timestamptz '2027-01-06 12:00+00' - make_interval(days => n %% 300),
      CASE WHEN n %% 4 = 3 THEN timestamptz '2027-01-06 12:00+00'
        - make_interval(days => n %% 300 - 3) END,
      now()
    FROM generate_series(1, %(actions)s) AS n
    """,
]

PAGES = [
    ("/home", {}),
    ("/dashboard/questions", {}),
    ("/summary", {"groupBy": "location"}),
    ("/summary", {"groupBy": "checklist"}),
    ("/trends", {"interval": "week"}),
    ("/performance", {}),
    ("/performance/auditors", {}),
    ("/actions", {}),
    ("/incidents", {}),
    ("/incidents/summary", {"groupBy": "company"}),
    ("/search/answers/questions", {"checklistId": CHECKLIST}),
    ("/search/answers", {"checklistId": CHECKLIST, "value": "No"}),
    ("/export", {"type": "audits"}),
    ("/insights/audits", {}),
    ("/insights/actions", {}),
]


@pytest.fixture(scope="module")
def large_tenant(migrated_db):
    tenant = "f" * 24 + "00000015"
    with migrated_db.admin() as conn:
        for statement in SEED:
            conn.execute(
                statement,
                {"t": tenant, "audits": AUDITS, "answers": ANSWERS_PER_AUDIT, "actions": ACTIONS},
            )
        conn.execute("ANALYZE analytics.audit_facts")
        conn.execute("ANALYZE analytics.answer_facts")
        conn.execute("ANALYZE analytics.action_facts")
    return tenant


def test_the_large_tenant_holds_the_full_set(large_tenant, db_rows):
    rows = db_rows(large_tenant, "SELECT count(*) AS n FROM analytics.answer_facts")
    assert rows[0]["n"] == AUDITS * ANSWERS_PER_AUDIT


@pytest.mark.parametrize(("path", "params"), PAGES, ids=[f"{p}{q}" for p, q in PAGES])
def test_each_page_answers_in_under_two_seconds(api, large_tenant, services, path, params):
    headers = api.as_user(
        large_tenant,
        actions=(
            "analytics:portal:view",
            "analytics:portal:export",
            "analytics:portal:archive",
        ),
    )
    api.client.get(f"/api/analytics{path}", headers=headers, params={**YEAR, **params})  # warm
    started = time.perf_counter()
    r = api.client.get(f"/api/analytics{path}", headers=headers, params={**YEAR, **params})
    took = time.perf_counter() - started
    assert r.status_code == 200, r.text
    assert took < LIMIT_SECONDS, f"{path} took {took:.2f} s"
