"""The Brief (015 T2; FR-015-03 to 07; AC-015-02 to 06; BR-015-01, 02). The seeded figures are
worked out by hand in each assertion's comment."""

from datetime import UTC, datetime

from .test_home import K1, K2, SITE_1, SITE_2, USER, action, audit

URL = "/api/analytics/brief"
DUE = "7" * 32


def draft(number: int, *, reopened: bool = False) -> dict:
    return {
        "audit_id": f"{number:032x}",
        "report_no": f"AUD-{number:06d}",
        "location_name": "Site b",
        "checklist_name": "Checklist 1",
        "time_zone": "Asia/Kolkata",
        "started_at": "2027-01-05T04:00:00+00:00",
        "updated_at": f"2027-01-06T0{number}:00:00+00:00",
        "reopened": reopened,
    }


def upcoming(n: int) -> list[dict]:
    return [
        {
            "id": f"{i + 1:032x}",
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
        for i in range(n)
    ]


def wire(brief_services, *, drafts=None, due=None, due_total=None):
    schedules, audits = brief_services
    seen: list[str] = []

    def schedule_answer(op, tenant, args):
        assert op == "upcoming"
        seen.append(tenant)
        items = upcoming(1) if due is None else due
        # The real operation applies the limit and counts every match.
        return {
            "items": items[: args["limit"]],
            "total": len(items) if due_total is None else due_total,
        }

    def audits_answer(op, tenant, args):
        assert op == "my_drafts"
        seen.append(tenant)
        items = [draft(1, reopened=True)] if drafts is None else drafts
        return {"items": items[: args["limit"]], "total": len(items)}

    schedules.answer = schedule_answer
    audits.answer = audits_answer
    return schedules, audits, seen


def seed(db_rows, tenant):
    # Last 30 days: 8 December 2026 to 6 January 2027; before: 8 November to 7 December.
    audit(db_rows, tenant, SITE_1, K1, "2027-01-05", 95)
    audit(db_rows, tenant, SITE_1, K2, "2027-01-04", 75)
    audit(db_rows, tenant, SITE_2, K1, "2026-12-20", 50)
    audit(db_rows, tenant, SITE_2, K1, "2027-01-06", None, status="in_progress")
    audit(db_rows, tenant, SITE_1, K1, "2026-11-20", 60)
    action(db_rows, tenant, "ACT-1", "open", datetime(2027, 1, 1, tzinfo=UTC))
    action(db_rows, tenant, "ACT-2", "in_progress", datetime(2027, 1, 10, tzinfo=UTC))
    action(db_rows, tenant, "ACT-3", "closed", datetime(2027, 1, 2, tzinfo=UTC))
    action(db_rows, tenant, "ACT-4", "open", None, assignee="9" * 32)


def test_ac_015_02_needs_you_and_the_position(api, db_rows, tenant, brief_services):
    seed(db_rows, tenant)
    _, audits, seen = wire(brief_services)
    res = api.client.get(URL, headers=api.as_user(tenant))
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["period"] == {"dateFrom": "2026-12-08", "dateTo": "2027-01-06"}
    assert body["previousPeriod"] == {"dateFrom": "2026-11-08", "dateTo": "2026-12-07"}

    # Mine and open: ACT-1 (overdue) before ACT-2; closed and others' actions left out.
    actions = body["actions"]
    assert [a["number"] for a in actions["items"]] == ["ACT-1", "ACT-2"]
    assert actions["total"] == 2
    assert [a["overdue"] for a in actions["items"]] == [True, False]

    drafts = body["drafts"]
    assert drafts["total"] == 1
    [one] = drafts["items"]
    assert one == {
        "auditId": "1".rjust(32, "0"),
        "reportNo": "AUD-000001",
        "locationName": "Site b",
        "checklistName": "Checklist 1",
        "timeZone": "Asia/Kolkata",
        "startedAt": "2027-01-05T04:00:00Z",
        "updatedAt": "2027-01-06T01:00:00Z",
        "reopened": True,
    }
    assert audits.calls == [("my_drafts", {"user_id": USER, "limit": 5})]

    assert body["upcoming"]["total"] == 1
    assert body["upcoming"]["items"][0]["checklistName"] == "Checklist 1"
    assert set(seen) == {tenant}

    # 95, 75 and 50 now (73.33); 60 before; in progress left out (BR-015-02).
    position = body["position"]
    assert position["averageScore"] == 73.33
    assert position["previousAverage"] == 60.0
    assert position["change"] == 13.33
    assert position["completed"] == 3
    assert position["attention"]["locationId"] == SITE_2
    assert position["attention"]["averageScore"] == 50.0
    assert body["unavailable"] == []


def test_lists_show_five_and_count_all(api, db_rows, tenant, brief_services):
    for n in range(7):
        action(db_rows, tenant, f"ACT-{n}", "open", None)
    wire(brief_services, drafts=[draft(n) for n in range(1, 8)], due=upcoming(9))
    body = api.client.get(URL, headers=api.as_user(tenant)).json()
    for part, total in (("actions", 7), ("drafts", 7), ("upcoming", 9)):
        assert len(body[part]["items"]) == 5, part
        assert body[part]["total"] == total, part


def test_upcoming_total_is_the_schedules_count_not_a_capped_list(
    api, db_rows, tenant, brief_services
):
    # Review of #535: more than 50 due audits must not be reported as 50.
    wire(brief_services, due=upcoming(9), due_total=120)
    body = api.client.get(URL, headers=api.as_user(tenant)).json()
    assert len(body["upcoming"]["items"]) == 5
    assert body["upcoming"]["total"] == 120


def test_ac_015_03_lists_without_access_are_left_out(api, db_rows, tenant, brief_services):
    seed(db_rows, tenant)
    schedules, _, _ = wire(brief_services)
    body = api.client.get(URL, headers=api.as_user(tenant, sees=())).json()
    assert body["actions"] is None and body["upcoming"] is None
    assert schedules.calls == []
    # Drafts are the user's own audits (BR-015-01).
    assert body["drafts"]["total"] == 1


def test_ac_015_04_an_unreachable_source_is_named(api, db_rows, tenant, brief_services):
    seed(db_rows, tenant)
    schedules, audits, _ = wire(brief_services)
    schedules.down = audits.down = True
    body = api.client.get(URL, headers=api.as_user(tenant)).json()
    assert body["unavailable"] == ["audits", "schedules"]
    assert body["upcoming"] is None and body["drafts"] is None
    assert body["actions"]["total"] == 2
    assert body["position"]["averageScore"] == 73.33


def test_ac_015_05_another_tenants_items_never_show(api, db_rows, tenant, brief_services):
    seed(db_rows, "f" * 32)
    wire(brief_services, drafts=[], due=[])
    body = api.client.get(URL, headers=api.as_user(tenant)).json()
    assert body["actions"] == {"items": [], "total": 0}
    assert body["position"] == {
        "averageScore": None,
        "previousAverage": None,
        "change": None,
        "completed": 0,
        "attention": None,
    }


def test_ac_015_06_nothing_needs_the_user(api, tenant, brief_services):
    wire(brief_services, drafts=[], due=[])
    body = api.client.get(URL, headers=api.as_user(tenant)).json()
    for part in ("actions", "drafts", "upcoming"):
        assert body[part] == {"items": [], "total": 0}


def test_the_position_keeps_to_the_users_scope(api, db_rows, tenant, brief_services):
    seed(db_rows, tenant)
    wire(brief_services)
    body = api.client.get(URL, headers=api.as_user(tenant, location_ids=[SITE_1])).json()
    # Site b only: 95 and 75 now; 60 before.
    assert body["position"]["averageScore"] == 85.0
    assert body["position"]["completed"] == 2
    assert body["position"]["attention"]["locationId"] == SITE_1


def test_the_brief_needs_analytics_view(api, tenant, brief_services):
    res = api.client.get(URL, headers=api.as_user(tenant, actions=()))
    assert res.status_code == 403
