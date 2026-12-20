"""Action plan (007 T12; FR-007-15, 16; AC-007-04).

The test clock is 6 January 2027 12:00 UTC, which is 17:30 on 6 January in Asia/Kolkata, the
actions' time zone. The week is Monday 4 to Sunday 10 January.
"""

from datetime import UTC, datetime

from getaudits_shared.ids import new_id

NOW = datetime(2027, 1, 6, 12, 0, tzinfo=UTC)
COMPANY = "c" * 32
SITE_1, SITE_2 = "b" * 32, "d" * 32
K1 = "1" * 32
ME, OTHER = "1" * 32, "9" * 32


def action(
    db_rows,
    tenant,
    number,
    status,
    due,
    *,
    location=SITE_1,
    assignee=ME,
    priority=None,
    raised=NOW,
    closed=None,
    pending=None,
    archived=False,
    audit_id=None,
):
    action_id = new_id()
    db_rows(
        tenant,
        "INSERT INTO analytics.action_facts (tenant_id, action_id, number, title, status,"
        " priority, due_at, time_zone, company_id, company_name, location_id, location_name,"
        " checklist_id, checklist_name, audit_id, report_no, assignee_ids, assignee_names,"
        " raised_at, closed_at, pending_due_at, archived, changed_at) VALUES (%s, %s, %s,"
        " 'Fix it', %s, %s, %s, 'Asia/Kolkata', %s, 'Acme', %s, %s, %s, 'Kitchen check', %s,"
        " %s, %s, %s, %s, %s, %s, %s, %s)",
        (
            tenant,
            action_id,
            number,
            status,
            priority,
            due,
            COMPANY,
            location,
            "North" if location == SITE_1 else "South",
            K1,
            audit_id,
            "AUD-7" if audit_id else None,
            [assignee],
            ["Ada" if assignee == ME else "Bob"],
            raised,
            closed,
            pending,
            archived,
            NOW,
        ),
    )
    return action_id


def audit(db_rows, tenant, day):
    audit_id = new_id()
    db_rows(
        tenant,
        "INSERT INTO analytics.audit_facts (tenant_id, audit_id, status, report_no, company_id,"
        " location_id, location_name, checklist_id, checklist_name, audit_date, time_zone,"
        " submitted_at, percentage, changed_at) VALUES (%s, %s, 'submitted', 'AUD-7', %s, %s,"
        " 'North', %s, 'Kitchen check', %s, 'Asia/Kolkata', %s, 50, %s)",
        (tenant, audit_id, COMPANY, SITE_1, K1, day, NOW, NOW),
    )
    return audit_id


def seed(db_rows, tenant):
    audit_id = audit(db_rows, tenant, "2027-01-04")
    ids = {
        # Due 15:30 on 5 January local: one day late (AC-007-04).
        "ACT-1": action(
            db_rows,
            tenant,
            "ACT-1",
            "open",
            datetime(2027, 1, 5, 10, 0, tzinfo=UTC),
            priority="High",
            audit_id=audit_id,
        ),
        # Due 01:30 on 6 January local (still 5 January in UTC): due today, not late.
        "ACT-2": action(
            db_rows,
            tenant,
            "ACT-2",
            "in_progress",
            datetime(2027, 1, 5, 20, 0, tzinfo=UTC),
            assignee=OTHER,
        ),
        # Closed two days after its due date; raised 4 days before it closed.
        "ACT-3": action(
            db_rows,
            tenant,
            "ACT-3",
            "closed",
            datetime(2027, 1, 1, 6, 0, tzinfo=UTC),
            raised=datetime(2026, 12, 30, 12, 0, tzinfo=UTC),
            closed=datetime(2027, 1, 3, 12, 0, tzinfo=UTC),
        ),
        "ACT-4": action(
            db_rows, tenant, "ACT-4", "submitted", datetime(2027, 1, 8, 6, 0, tzinfo=UTC)
        ),
        "ACT-5": action(db_rows, tenant, "ACT-5", "rejected", None),
        "ACT-6": action(
            db_rows,
            tenant,
            "ACT-6",
            "open",
            datetime(2027, 1, 20, 6, 0, tzinfo=UTC),
            pending=datetime(2027, 1, 27, 6, 0, tzinfo=UTC),
        ),
    }
    action(db_rows, tenant, "ACT-7", "open", None, archived=True)
    action(db_rows, tenant, "ACT-8", "open", None, location=SITE_2)
    action(db_rows, tenant, "ACT-9", "open", None, raised=datetime(2026, 11, 1, tzinfo=UTC))
    return ids, audit_id


def get(api, tenant, **params):
    headers = params.pop("headers", None) or api.as_user(tenant)
    return api.client.get("/api/analytics/actions", headers=headers, params=params)


def numbers(body):
    return [i["number"] for i in body["items"]]


def test_action_plan_counts_and_delays(api, db_rows, tenant, services):
    ids, audit_id = seed(db_rows, tenant)
    res = get(api, tenant)
    assert res.status_code == 200, res.text
    body = res.json()
    # ACT-7 is archived and ACT-9 was raised before the period.
    assert body["counts"] == {
        "open": 3,  # ACT-1, ACT-6, ACT-8
        "inProgress": 1,
        "submitted": 1,
        "overdue": 1,  # ACT-1 only: ACT-2 is due today in its time zone
        "rejected": 1,
        "closed": 1,
        "averageDaysToClose": 4.0,
    }
    assert body["total"] == 7
    # Due date first, actions without one last.
    assert numbers(body) == ["ACT-3", "ACT-1", "ACT-2", "ACT-4", "ACT-6", "ACT-5", "ACT-8"]
    by_number = {i["number"]: i for i in body["items"]}
    first = by_number["ACT-1"]
    assert first["delayedBy"] == 1  # AC-007-04
    assert (first["auditId"], first["reportNo"], first["auditDate"]) == (
        audit_id,
        "AUD-7",
        "2027-01-04",
    )
    assert (first["priority"], first["assignees"], first["locationName"]) == (
        "High",
        ["Ada"],
        "North",
    )
    assert first["actionId"] == ids["ACT-1"]
    assert by_number["ACT-2"]["delayedBy"] is None
    assert by_number["ACT-3"]["delayedBy"] == 2  # closed late
    assert by_number["ACT-6"]["requestedDueAt"] == "2027-01-27T06:00:00Z"
    assert by_number["ACT-5"]["delayedBy"] is None


def test_action_plan_show_only(api, db_rows, tenant, services):
    seed(db_rows, tenant)
    assert numbers(get(api, tenant, show="overdue").json()) == ["ACT-1"]
    assert numbers(get(api, tenant, show="due_week").json()) == ["ACT-1", "ACT-2", "ACT-4"]
    assert numbers(get(api, tenant, show="closed").json()) == ["ACT-3"]
    assert "ACT-3" not in numbers(get(api, tenant, show="open").json())
    # The counts describe the filter before "Show only", so they stay the same.
    assert get(api, tenant, show="closed").json()["counts"]["open"] == 3
    assert get(api, tenant, show="later").status_code == 422


def test_action_plan_assignee_priority_and_scope(api, db_rows, tenant, services):
    seed(db_rows, tenant)
    assert numbers(get(api, tenant, assignee=OTHER).json()) == ["ACT-2"]
    assert numbers(get(api, tenant, priority="High").json()) == ["ACT-1"]
    assert get(api, tenant, assignee="nobody").status_code == 422
    scoped = api.as_user(tenant, location_ids=[SITE_1])
    assert "ACT-8" not in numbers(get(api, tenant, headers=scoped).json())
    paged = get(api, tenant, size=2, page=2).json()
    assert (paged["totalPages"], numbers(paged)) == (4, ["ACT-2", "ACT-4"])


def test_action_plan_needs_action_access(api, db_rows, tenant, services):
    res = get(api, tenant, headers=api.as_user(tenant, sees=("schedules",)))
    assert res.status_code == 403
