"""Summary reports over the copies (006 T21; FR-006-28; plan A14)."""

from datetime import timedelta

from getaudits_shared.ids import new_id

from .conftest import NOW
from .test_consumer import event, submitted
from .test_reports import AT, handle

C1, C2 = "c1" * 16, "c2" * 16
CO = "a0" * 16
L1, L2 = "b1" * 16, "b2" * 16
D1 = "d1" * 16
Q1, Q2 = "e1" * 16, "e2" * 16


def audit(in_tenant, tenant, *, checklist=C1, location=L1, pct=80.0, failed=(), day=0, **over):
    audit_id = new_id()
    e = submitted(
        tenant,
        AT + timedelta(days=day),
        audit_id=audit_id,
        checklist_id=checklist,
        checklist_name="Fire" if checklist == C1 else "Food",
        company_id=CO,
        location_id=location,
        location_name="North" if location == L1 else "South",
        department_ids=[D1] if checklist == C1 else [],
        audit_date=(AT + timedelta(days=day)).date().isoformat(),
        percentage=pct,
        rating="good" if pct >= 80 else "poor",
        failed_count=len(failed),
        failed_questions=[{"id": q, "text": f"Question {q[:2]}"} for q in failed],
        **over,
    )
    handle(in_tenant, e)
    return audit_id


def action(in_tenant, tenant, *, status="open", priority="High", location=L1, due_days=1, **over):
    e = event(
        "action.changed",
        tenant,
        AT,
        action_id=new_id(),
        number=f"ACT-{new_id()[:6]}",
        title=over.pop("title", "Fix it"),
        status=status,
        archived=False,
        priority=priority,
        due_at=(NOW + timedelta(days=due_days)).isoformat(),
        company_id=CO,
        location_id=location,
        location_name="North" if location == L1 else "South",
        checklist_id=over.pop("checklist_id", C1),
        checklist_name="Fire",
        audit_id=None,
        **over,
    )
    handle(in_tenant, e)


def get(api, tenant, path, params=None, **grant):
    return api.client.get(
        f"/api/reports/summaries/{path}", params=params or {}, headers=api.as_user(tenant, **grant)
    )


def test_audit_summary_totals_averages_and_top_failed(api, tenant, in_tenant):
    audit(in_tenant, tenant, pct=90.0)
    audit(in_tenant, tenant, pct=70.0, failed=[Q1, Q2])
    audit(in_tenant, tenant, location=L2, pct=50.0, failed=[Q1])
    audit(in_tenant, tenant, checklist=C2, location=L2, pct=100.0)
    r = get(api, tenant, "audits")
    assert r.status_code == 200, r.text
    s = r.json()
    assert (s["total"], s["averagePercentage"]) == (4, 77.5)
    by_location = {x["name"]: (x["count"], x["averagePercentage"]) for x in s["byLocation"]}
    assert by_location == {"North": (2, 80.0), "South": (2, 75.0)}
    by_checklist = {x["name"]: x["count"] for x in s["byChecklist"]}
    assert by_checklist == {"Fire": 3, "Food": 1}
    assert [(x["questionId"], x["count"]) for x in s["topFailed"]] == [(Q1, 2), (Q2, 1)]
    assert s["topFailed"][0]["text"] == "Question e1"


def test_audit_summary_filters(api, tenant, in_tenant):
    audit(in_tenant, tenant, pct=90.0, day=0)
    audit(in_tenant, tenant, pct=60.0, day=5)
    audit(in_tenant, tenant, checklist=C2, location=L2, pct=40.0)
    day5 = (AT + timedelta(days=5)).date().isoformat()
    cases = [
        ({"checklistId": C2}, 1),
        ({"locationId": L1}, 2),
        ({"companyId": CO}, 3),
        ({"departmentId": D1}, 2),
        ({"from": day5}, 1),
        ({"to": AT.date().isoformat()}, 2),
    ]
    for params, total in cases:
        assert get(api, tenant, "audits", params).json()["total"] == total, params
    assert get(api, tenant, "audits", {"from": day5, "to": "2020-01-01"}).status_code == 422


def test_withdrawn_audits_are_left_out(api, tenant, in_tenant):
    kept = audit(in_tenant, tenant, pct=90.0)
    gone = audit(in_tenant, tenant, pct=10.0)
    handle(in_tenant, event("audit.reopened", tenant, AT + timedelta(hours=1), audit_id=gone))
    s = get(api, tenant, "audits").json()
    assert (s["total"], s["averagePercentage"]) == (1, 90.0)
    assert kept


def test_summaries_follow_scope(api, tenant, in_tenant):
    audit(in_tenant, tenant, pct=90.0)
    audit(in_tenant, tenant, checklist=C2, location=L2, pct=40.0)
    action(in_tenant, tenant)
    action(in_tenant, tenant, location=L2, checklist_id=C2)
    assert get(api, tenant, "audits", location_ids=[L2]).json()["total"] == 1
    assert get(api, tenant, "audits", checklist_ids=[C1]).json()["total"] == 1
    assert get(api, tenant, "audits", departments=[D1]).json()["total"] == 1
    assert get(api, tenant, "actions", location_ids=[L2]).json()["total"] == 1
    assert get(api, tenant, "audits", actions=()).status_code == 403
    assert get(api, new_id(), "audits").json()["total"] == 0


def test_action_summary_counts_and_overdue(api, tenant, in_tenant):
    action(in_tenant, tenant, status="open", priority="High", due_days=-1)
    action(in_tenant, tenant, status="in_progress", priority="Low", due_days=-2)
    action(in_tenant, tenant, status="closed", priority="High", due_days=-3)
    action(in_tenant, tenant, status="open", priority="High", location=L2, due_days=3)
    s = get(api, tenant, "actions").json()
    assert (s["total"], s["overdue"]) == (4, 2)
    assert {x["key"]: x["count"] for x in s["byStatus"]} == {
        "open": 2,
        "in_progress": 1,
        "closed": 1,
    }
    assert {x["key"]: x["count"] for x in s["byPriority"]} == {"High": 3, "Low": 1}
    by_location = {x["name"]: (x["count"], x["overdue"]) for x in s["byLocation"]}
    assert by_location == {"North": (3, 2), "South": (1, 0)}
    assert get(api, tenant, "actions", {"status": "closed"}).json()["total"] == 1
    assert get(api, tenant, "actions", {"priority": "Low"}).json()["total"] == 1


def test_csv_and_pdf_downloads(api, tenant, in_tenant):
    audit(in_tenant, tenant, pct=90.0, failed=[Q1])
    audit(in_tenant, tenant, pct=70.0)
    action(in_tenant, tenant, title="=HYPERLINK(1)")
    r = get(api, tenant, "audits/csv")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    lines = r.content.decode("utf-8-sig").strip().splitlines()
    assert lines[0].startswith("Report,Audit date,Checklist")
    assert len(lines) == 3
    r = get(api, tenant, "actions/csv")
    text = r.content.decode("utf-8-sig")
    assert "'=HYPERLINK(1)" in text
    for path in ("audits/pdf", "actions/pdf"):
        r = get(api, tenant, path)
        assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
        assert r.content.startswith(b"%PDF")


def test_options_list_what_the_caller_can_filter_by(api, tenant, in_tenant):
    """T22: the summary filters offer the companies, locations, checklists and priorities
    found in the caller's scope."""
    audit(in_tenant, tenant, pct=90.0)
    audit(in_tenant, tenant, checklist=C2, location=L2, pct=40.0)
    action(in_tenant, tenant, priority="High")
    r = get(api, tenant, "options")
    assert r.status_code == 200, r.text
    o = r.json()
    assert [c["name"] for c in o["companies"]] == ["Company One"]
    assert [(x["id"], x["name"]) for x in o["locations"]] == [(L1, "North"), (L2, "South")]
    assert [x["name"] for x in o["checklists"]] == ["Fire", "Food"]
    assert o["priorities"] == ["High"]
    assert o["departmentIds"] == [D1]
    scoped = get(api, tenant, "options", location_ids=[L2]).json()
    assert [x["name"] for x in scoped["locations"]] == ["South"]
