"""Insights and analytics settings (007 T14; FR-007-25 to 29; AC-007-06, AC-007-12).

Default period: 8 December 2026 to 6 January 2027. Figures are worked out next to assertions.
"""

from datetime import UTC, datetime

from getaudits_shared.ids import new_id

NOW = datetime(2027, 1, 6, 12, 0, tzinfo=UTC)
COMPANY = "c" * 32
SITE_1, SITE_2, SITE_3 = "b" * 32, "d" * 32, "e" * 32
NAMES = {SITE_1: "North", SITE_2: "South", SITE_3: "West"}
K1, K2 = "1" * 32, "2" * 32
FULL = ("analytics:portal:view", "analytics:portal:edit", "analytics:portal:archive")


def audit(
    db_rows, tenant, location, day, percentage, *, checklist=K1, failed=0, status="submitted"
):
    db_rows(
        tenant,
        "INSERT INTO analytics.audit_facts (tenant_id, audit_id, status, report_no, company_id,"
        " company_name, location_id, location_name, checklist_id, checklist_name, audit_date,"
        " time_zone, submitted_at, percentage, failed_count, changed_at) VALUES (%s, %s, %s,"
        " 'AUD-1', %s, 'Acme', %s, %s, %s, %s, %s, 'Asia/Kolkata', %s, %s, %s, %s)",
        (
            tenant,
            new_id(),
            status,
            COMPANY,
            location,
            NAMES[location],
            checklist,
            "Kitchen check" if checklist == K1 else "Safety walk",
            day,
            NOW if status == "submitted" else None,
            percentage if status == "submitted" else None,
            failed,
            NOW,
        ),
    )


def action(
    db_rows,
    tenant,
    status,
    priority,
    *,
    raised,
    closed=None,
    due=None,
    location=SITE_1,
    repeat=False,
):
    db_rows(
        tenant,
        "INSERT INTO analytics.action_facts (tenant_id, action_id, number, title, status,"
        " priority, due_at, time_zone, company_id, location_id, location_name, raised_at,"
        " closed_at, repeat, changed_at) VALUES (%s, %s, 'ACT', 'Fix', %s, %s, %s,"
        " 'Asia/Kolkata', %s, %s, %s, %s, %s, %s, %s)",
        (
            tenant,
            new_id(),
            status,
            priority,
            due,
            COMPANY,
            location,
            NAMES[location],
            raised,
            closed,
            repeat,
            NOW,
        ),
    )


def get(api, tenant, path, headers=None, **params):
    return api.client.get(
        f"/api/analytics{path}", headers=headers or api.as_user(tenant), params=params
    )


# Audit insights (FR-007-25)


def test_audit_insights(api, db_rows, tenant, services):
    audit(db_rows, tenant, SITE_1, "2027-01-05", 100)  # week of 4 January
    audit(db_rows, tenant, SITE_1, "2027-01-04", 60, failed=2)
    audit(db_rows, tenant, SITE_2, "2026-12-08", 80, checklist=K2, failed=1)  # week of 7 Dec
    res = get(api, tenant, "/insights/audits")
    assert res.status_code == 200, res.text
    body = res.json()
    weeks = {w["week"]: (w["completed"], w["averageScore"]) for w in body["weekly"]}
    assert len(body["weekly"]) == 5  # weeks of 7, 14, 21 and 28 December and 4 January
    assert weeks["2026-12-07"] == (1, 80.0)
    assert weeks["2026-12-14"] == (0, None)
    assert weeks["2027-01-04"] == (2, 80.0)
    assert [(c["name"], c["completed"], c["averageScore"]) for c in body["byCompany"]] == [
        ("Acme", 3, 80.0)
    ]
    assert [(c["name"], c["completed"]) for c in body["byChecklist"]] == [
        ("Kitchen check", 2),
        ("Safety walk", 1),
    ]
    assert body["bands"] == {"above90": 1, "from70To89": 1, "below70": 1}
    assert body["failedShare"] == 66.67  # 2 of 3 audits had a failed answer
    assert body["inProgress"] is None  # the setting is off


# Action insights (FR-007-26)


def test_action_insights(api, db_rows, tenant, services):
    jan5 = datetime(2027, 1, 5, 6, 0, tzinfo=UTC)
    action(db_rows, tenant, "open", "High", raised=jan5, due=datetime(2027, 1, 1, tzinfo=UTC))
    action(db_rows, tenant, "open", "High", raised=jan5, location=SITE_2, repeat=True)
    action(
        db_rows,
        tenant,
        "closed",
        "High",
        raised=datetime(2026, 12, 20, 6, 0, tzinfo=UTC),
        closed=datetime(2026, 12, 22, 6, 0, tzinfo=UTC),
    )
    action(db_rows, tenant, "in_progress", "Low", raised=jan5)
    res = get(api, tenant, "/insights/actions")
    assert res.status_code == 200, res.text
    body = res.json()
    weeks = {w["week"]: (w["raised"], w["closed"]) for w in body["weekly"]}
    assert weeks["2026-12-14"] == (1, 0)  # raised Sunday 20 December
    assert weeks["2026-12-21"] == (0, 1)  # closed 22 December
    assert weeks["2027-01-04"] == (3, 0)
    assert body["byPriority"] == [
        {"priority": "High", "open": 2, "overdue": 1, "averageDaysToClose": 2.0},
        {"priority": "Low", "open": 1, "overdue": 0, "averageDaysToClose": None},
    ]
    assert body["repeat"] == 1
    assert [(t["name"], t["open"]) for t in body["topLocations"]] == [("North", 2), ("South", 1)]
    no_actions = api.as_user(tenant, sees=("schedules",))
    assert get(api, tenant, "/insights/actions", headers=no_actions).status_code == 403


# Schedule insights (FR-007-27; AC-007-06)


def wire_schedules(services, rows_by_group):
    schedules, _ = services

    def answer(op, tenant_id, args):
        return {"rows": rows_by_group[args.get("group_by", "none")]}

    schedules.answer = answer
    return schedules


def row(group_id, name, planned, on_time, late, missed, skipped):
    return {
        "groupId": group_id,
        "groupName": name,
        "bucket": None,
        "planned": planned,
        "completedOnTime": on_time,
        "completedLate": late,
        "missed": missed,
        "skipped": skipped,
    }


def test_ac_007_06_schedule_insights(api, db_rows, tenant, services):
    schedules = wire_schedules(
        services,
        {
            "none": [row(None, None, 10, 6, 1, 2, 1)],
            "location": [row(SITE_1, "North", 6, 5, 0, 0, 1), row(SITE_2, "South", 4, 1, 1, 2, 0)],
            "checklist": [row(K1, "Kitchen check", 10, 6, 1, 2, 1)],
        },
    )
    res = get(api, tenant, "/insights/schedules")
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["totals"] == {
        "planned": 10,
        "completedOnTime": 6,
        "completedLate": 1,
        "missed": 2,
        "skipped": 1,
        "completionRate": 70.0,  # 7 of 10
    }
    assert [(r["name"], r["completionRate"]) for r in body["byLocation"]] == [
        ("North", 83.33),
        ("South", 50.0),
    ]
    assert [(r["name"], r["completionRate"]) for r in body["byChecklist"]] == [
        ("Kitchen check", 70.0)
    ]
    assert [(r["name"], r["missed"]) for r in body["mostMissed"]] == [("South", 2)]
    op, args = schedules.calls[0]
    assert (op, args["from"], args["to"]) == ("occurrence_counts", "2026-12-08", "2027-01-06")
    assert args["scope"] == [
        {
            "entity_ids": [],
            "location_ids": [],
            "checklist_ids": [],
            "department_ids": [],
            "checklist_tag_ids": [],
        }
    ]
    schedules.down = True
    assert get(api, tenant, "/insights/schedules").status_code == 503
    no_schedules = api.as_user(tenant, sees=("actions",))
    assert get(api, tenant, "/insights/schedules", headers=no_schedules).status_code == 403


# Location insights (FR-007-28)


def test_location_insights_list_not_audited_first(api, db_rows, tenant, services):
    audit(db_rows, tenant, SITE_1, "2027-01-05", 90)
    audit(db_rows, tenant, SITE_1, "2026-12-10", 70)
    audit(db_rows, tenant, SITE_2, "2026-12-01", 50)  # before the period
    action(db_rows, tenant, "open", "High", raised=NOW)
    _, platform = services
    platform.answer = lambda op, t, args: {
        "locations": [
            {"id": s, "name": NAMES[s], "companyId": COMPANY, "active": True, "tags": []}
            for s in (SITE_1, SITE_2, SITE_3)
        ],
        "next": None,
    }
    wire_schedules(services, {"location": [row(SITE_2, "South", 2, 0, 0, 2, 0)]})
    res = get(api, tenant, "/insights/locations")
    assert res.status_code == 200, res.text
    items = res.json()["items"]
    # South and West have no audit in the period, so they come first (by name).
    assert [i["name"] for i in items] == ["South", "West", "North"]
    north = items[2]
    assert north == {
        "locationId": SITE_1,
        "name": "North",
        "audited": True,
        "completed": 2,
        "averageScore": 80.0,
        "lastAuditDate": "2027-01-05",
        "openActions": 1,
        "missedOccurrences": 0,
    }
    assert (items[0]["lastAuditDate"], items[0]["missedOccurrences"]) == ("2026-12-01", 2)
    scoped = api.as_user(tenant, location_ids=[SITE_1])
    assert [
        i["name"] for i in get(api, tenant, "/insights/locations", headers=scoped).json()["items"]
    ] == ["North"]


# Settings (FR-007-29; AC-007-12)


def test_settings_need_the_full_level_and_write_the_log(api, db_rows, tenant, services):
    assert get(api, tenant, "/settings").json()["includeInProgress"] is False
    editor = api.as_user(tenant, ("analytics:portal:view", "analytics:portal:edit"))
    refused = api.client.put(
        "/api/analytics/settings", headers=editor, json={"includeInProgress": True}
    )
    assert refused.status_code == 403
    res = api.client.put(
        "/api/analytics/settings",
        headers=api.as_user(tenant, FULL),
        json={"includeInProgress": True},
    )
    assert res.status_code == 200, res.text
    assert res.json()["includeInProgress"] is True
    assert get(api, tenant, "/settings").json()["includeInProgress"] is True
    log = db_rows(tenant, "SELECT action, entity_type, before, after FROM analytics.activity_log")
    assert [(r["action"], r["entity_type"], r["before"], r["after"]) for r in log] == [
        ("update", "analytics_settings", {"includeInProgress": False}, {"includeInProgress": True})
    ]


def test_ac_007_12_in_progress_counts_but_never_scores(api, db_rows, tenant, services):
    audit(db_rows, tenant, SITE_1, "2027-01-05", 80)
    audit(db_rows, tenant, SITE_1, "2027-01-06", None, status="in_progress")
    off = get(api, tenant, "/summary").json()
    assert off["items"][0]["inProgress"] is None
    api.client.put(
        "/api/analytics/settings",
        headers=api.as_user(tenant, FULL),
        json={"includeInProgress": True},
    )
    on = get(api, tenant, "/summary").json()
    north = on["items"][0]
    assert (north["completed"], north["inProgress"], north["averageScore"]) == (1, 1, 80.0)
    assert (on["total"]["inProgress"], on["total"]["averageScore"]) == (1, 80.0)
    assert get(api, tenant, "/insights/audits").json()["inProgress"] == 1
