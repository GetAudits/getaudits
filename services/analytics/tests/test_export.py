"""Export page: view the first 100 rows or download CSV for the whole filter (007 T13;
FR-007-23, 24; AC-007-08)."""

from datetime import UTC, datetime

from getaudits_shared.ids import new_id

NOW = datetime(2027, 1, 6, 12, 0, tzinfo=UTC)
COMPANY = "c" * 32
SITE_1 = "b" * 32
K1 = "1" * 32
EXPORTER = ("analytics:portal:view", "analytics:portal:export")


def audit(db_rows, tenant, n, *, location_name="North", kind="audit", category=None):
    audit_id = new_id()
    db_rows(
        tenant,
        "INSERT INTO analytics.audit_facts (tenant_id, audit_id, status, report_no, company_id,"
        " company_name, location_id, location_name, checklist_id, checklist_name, checklist_kind,"
        " auditor_name, audit_date, time_zone, started_at, submitted_at, percentage, rating,"
        " failed_count, incident_category, changed_at) VALUES (%s, %s, 'submitted', %s, %s,"
        " 'Acme', %s, %s, %s, 'Kitchen check', %s, 'Ann', '2027-01-05', 'Asia/Kolkata', %s, %s,"
        " 80, 'Good', 1, %s, %s)",
        (
            tenant,
            audit_id,
            f"AUD-{n:04d}",
            COMPANY,
            SITE_1,
            location_name,
            K1,
            kind,
            datetime(2027, 1, 5, 4, 0, tzinfo=UTC),
            datetime(2027, 1, 5, 5, 0, tzinfo=UTC),
            category,
            NOW,
        ),
    )
    return audit_id


def export(api, tenant, kind, headers=None):
    return api.client.get(
        "/api/analytics/export/csv",
        headers=headers or api.as_user(tenant, EXPORTER),
        params={"type": kind},
    )


def test_ac_007_08_audit_results_csv(api, db_rows, tenant, services):
    for n in range(119):
        audit(db_rows, tenant, n)
    audit(db_rows, tenant, 119, location_name='=HYPERLINK("x")')
    res = export(api, tenant, "audits")
    assert res.status_code == 200, res.text
    assert res.headers["content-type"].startswith("text/csv")
    assert 'filename="analytics-audits.csv"' in res.headers["content-disposition"]
    assert res.content.startswith(b"\xef\xbb\xbf")  # byte order mark for spreadsheet apps
    lines = res.content.decode("utf-8-sig").splitlines()
    assert len(lines) == 121  # 120 rows plus the header
    assert lines[0].startswith("Report number,Audit date,Company,Location,Checklist")
    # Times in the location's time zone, ISO form.
    assert "2027-01-05T09:30:00+05:30" in lines[1]
    assert "2027-01-05T10:30:00+05:30" in lines[1]
    safe = [line for line in lines if "HYPERLINK" in line]
    assert len(safe) == 1 and ',"\'=HYPERLINK(""x"")",' in safe[0]


def test_export_writes_the_activity_log(api, db_rows, tenant, services):
    audit(db_rows, tenant, 1)
    assert export(api, tenant, "audits").status_code == 200
    rows = db_rows(
        tenant,
        "SELECT user_id, user_name, action, entity_type, after FROM analytics.activity_log",
    )
    assert len(rows) == 1
    row = rows[0]
    assert (row["user_id"], row["user_name"], row["action"]) == ("1" * 32, "Ada Lovelace", "export")
    assert row["entity_type"] == "analytics_export"
    assert row["after"]["type"] == "audits"
    assert row["after"]["rows"] == 1
    assert row["after"]["filters"]["from"] == "2026-12-08"


def test_export_over_the_limit_is_refused(api, db_rows, tenant, services, monkeypatch):
    from getaudits_analytics.routes import export as module

    monkeypatch.setattr(module, "MAX_EXPORT_ROWS", 2)
    for n in range(3):
        audit(db_rows, tenant, n)
    res = export(api, tenant, "audits")
    assert res.status_code == 422
    assert res.json()["error"]["code"] == "export_too_large"
    assert db_rows(tenant, "SELECT count(*) AS n FROM analytics.activity_log")[0]["n"] == 0


def test_view_shows_the_first_100_rows(api, db_rows, tenant, services):
    for n in range(101):
        audit(db_rows, tenant, n)
    res = api.client.get(
        "/api/analytics/export", headers=api.as_user(tenant), params={"type": "audits"}
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["total"] == 101
    assert len(body["rows"]) == 100
    assert body["columns"][0] == {"key": "reportNo", "label": "Report number"}
    assert body["rows"][0]["reportNo"] == "AUD-0000"
    assert body["rows"][0]["submittedAt"] == "2027-01-05T10:30:00+05:30"


def test_answers_actions_and_incidents_exports(api, db_rows, tenant, services):
    a = audit(db_rows, tenant, 1)
    audit(db_rows, tenant, 2, kind="incident", category="Fire")
    db_rows(
        tenant,
        "INSERT INTO analytics.answer_facts (tenant_id, audit_id, question_id, checklist_id,"
        " question_text, question_type, option_labels, failed, comment) VALUES (%s, %s, 'q1', %s,"
        " 'Is the door shut?', 'single-choice', ARRAY['No'], true, '@risk')",
        (tenant, a, K1),
    )
    db_rows(
        tenant,
        "INSERT INTO analytics.action_facts (tenant_id, action_id, number, title, status,"
        " time_zone, company_id, location_id, location_name, assignee_names, raised_at,"
        " changed_at) VALUES (%s, %s, 'ACT-1', 'Fix it', 'open', 'Asia/Kolkata', %s, %s, 'North',"
        " ARRAY['Ada', 'Bob'], %s, %s)",
        (tenant, new_id(), COMPANY, SITE_1, NOW, NOW),
    )
    answers = export(api, tenant, "answers").content.decode("utf-8-sig").splitlines()
    assert len(answers) == 2
    assert "Is the door shut?,No," in answers[1] and answers[1].endswith(",'@risk")
    actions = export(api, tenant, "actions").content.decode("utf-8-sig").splitlines()
    assert len(actions) == 2 and "ACT-1,Fix it,open" in actions[1] and "Ada; Bob" in actions[1]
    assert "2027-01-06T17:30:00+05:30" in actions[1]
    incidents = export(api, tenant, "incidents").content.decode("utf-8-sig").splitlines()
    assert len(incidents) == 2 and "AUD-0002" in incidents[1] and "Fire" in incidents[1]


def test_export_access(api, db_rows, tenant, services):
    viewer = api.as_user(tenant)
    assert export(api, tenant, "audits", headers=viewer).status_code == 403
    no_actions = api.as_user(tenant, EXPORTER, sees=())
    assert export(api, tenant, "actions", headers=no_actions).status_code == 403
    assert export(api, tenant, "everything").status_code == 422
