"""Smart search over audits and dynamic search over answers (007 T13; FR-007-21, 22)."""

from datetime import UTC, datetime

from getaudits_shared.ids import new_id

NOW = datetime(2027, 1, 6, 12, 0, tzinfo=UTC)
COMPANY = "c" * 32
SITE_1, SITE_2 = "b" * 32, "d" * 32
K1 = "1" * 32
ANN, BEN = "a" * 32, "f" * 32


def audit(db_rows, tenant, report, day, percentage, *, auditor=ANN, failed=0, status="submitted"):
    audit_id = new_id()
    db_rows(
        tenant,
        "INSERT INTO analytics.audit_facts (tenant_id, audit_id, status, report_no, company_id,"
        " location_id, location_name, checklist_id, checklist_name, auditor_id, auditor_name,"
        " audit_date, time_zone, submitted_at, percentage, rating, failed_count, changed_at)"
        " VALUES (%s, %s, %s, %s, %s, %s, 'North', %s, 'Kitchen check', %s, %s, %s,"
        " 'Asia/Kolkata', %s, %s, %s, %s, %s)",
        (
            tenant,
            audit_id,
            status,
            report,
            COMPANY,
            SITE_1,
            K1,
            auditor,
            "Ann" if auditor == ANN else "Ben",
            day,
            NOW if status == "submitted" else None,
            percentage,
            ("Good" if (percentage or 0) >= 90 else "Poor") if percentage is not None else None,
            failed,
            NOW,
        ),
    )
    return audit_id


def answer(
    db_rows, tenant, audit_id, question, *, section="s1", labels=(), text=None, comment=None
):
    db_rows(
        tenant,
        "INSERT INTO analytics.answer_facts (tenant_id, audit_id, question_id, checklist_id,"
        " question_text, section_id, section_title, question_type, option_ids, option_labels,"
        " value_text, comment) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
        (
            tenant,
            audit_id,
            question,
            K1,
            f"Question {question}",
            section,
            "Hygiene" if section == "s1" else "Safety",
            "text" if text else "single-choice",
            [label.lower() for label in labels],
            list(labels),
            text,
            comment,
        ),
    )


def seed(db_rows, tenant):
    ids = {
        "AUD-1": audit(db_rows, tenant, "AUD-1", "2027-01-05", 95),
        "AUD-2": audit(db_rows, tenant, "AUD-2", "2027-01-04", 60, auditor=BEN, failed=3),
        "AUD-3": audit(db_rows, tenant, "AUD-3", "2027-01-06", None, status="in_progress"),
    }
    answer(db_rows, tenant, ids["AUD-1"], "q1", labels=["Yes"])
    answer(db_rows, tenant, ids["AUD-2"], "q1", labels=["No"], comment="Door cracked again")
    answer(db_rows, tenant, ids["AUD-2"], "q2", section="s2", text="Exit blocked by boxes")
    return ids


def search(api, tenant, conditions, headers=None, **params):
    return api.client.post(
        "/api/analytics/search/audits",
        headers=headers or api.as_user(tenant),
        params=params,
        json={"conditions": conditions},
    )


def reports(res):
    assert res.status_code == 200, res.text
    return [i["reportNo"] for i in res.json()["items"]]


def cond(field, op, value=None, value2=None):
    return {"field": field, "op": op, "value": value, "value2": value2}


def test_smart_search_conditions(api, db_rows, tenant, services):
    seed(db_rows, tenant)
    assert reports(search(api, tenant, [])) == ["AUD-3", "AUD-1", "AUD-2"]  # newest first
    assert reports(search(api, tenant, [cond("score", "gt", 70)])) == ["AUD-1"]
    assert reports(search(api, tenant, [cond("failedAnswers", "between", 1, 5)])) == ["AUD-2"]
    assert reports(search(api, tenant, [cond("auditor", "contains", "an")])) == ["AUD-3", "AUD-1"]
    assert reports(search(api, tenant, [cond("status", "eq", "in_progress")])) == ["AUD-3"]
    assert reports(search(api, tenant, [cond("score", "empty")])) == ["AUD-3"]
    assert reports(search(api, tenant, [cond("reportNo", "eq", "aud-2")])) == ["AUD-2"]
    assert reports(search(api, tenant, [cond("rating", "ne", "Poor")])) == ["AUD-1"]
    assert reports(
        search(api, tenant, [cond("auditDate", "between", "2027-01-04", "2027-01-05")])
    ) == ["AUD-1", "AUD-2"]
    # Conditions combine with AND.
    both = [cond("auditor", "contains", "ann"), cond("score", "gt", 90)]
    assert reports(search(api, tenant, both)) == ["AUD-1"]


def test_smart_search_result_fields(api, db_rows, tenant, services):
    ids = seed(db_rows, tenant)
    item = search(api, tenant, [cond("reportNo", "eq", "AUD-1")]).json()["items"][0]
    assert item == {
        "auditId": ids["AUD-1"],
        "reportNo": "AUD-1",
        "checklistName": "Kitchen check",
        "locationName": "North",
        "auditDate": "2027-01-05",
        "auditorName": "Ann",
        "score": 95.0,
        "status": "submitted",
    }


def test_smart_search_refuses_bad_conditions(api, db_rows, tenant, services):
    for bad in (
        [cond("score", "contains", "9")],
        [cond("password", "eq", "x")],
        [cond("score", "gt", "high")],
        [cond("score", "between", 1)],
        [cond("auditDate", "gt", "yesterday")],
        [cond("status", "eq", "lost")],
        [cond("auditor", "contains", "")],
        [cond("score", "gt", 1)] * 21,
    ):
        res = search(api, tenant, bad)
        assert res.status_code == 422, bad
        assert res.json()["error"]["code"] == "invalid_condition"


def test_smart_search_keeps_to_scope(api, db_rows, tenant, services):
    seed(db_rows, tenant)
    other_site = api.as_user(tenant, location_ids=[SITE_2])
    assert reports(search(api, tenant, [], headers=other_site)) == []


def test_dynamic_search_picks_and_matches(api, db_rows, tenant, services):
    ids = seed(db_rows, tenant)
    headers = api.as_user(tenant)
    picks = api.client.get(
        "/api/analytics/search/answers/questions", headers=headers, params={"checklistId": K1}
    )
    assert picks.status_code == 200, picks.text
    assert picks.json()["sections"] == [
        {"id": "s1", "title": "Hygiene", "questions": [{"id": "q1", "text": "Question q1"}]},
        {"id": "s2", "title": "Safety", "questions": [{"id": "q2", "text": "Question q2"}]},
    ]

    def find(**params):
        res = api.client.get(
            "/api/analytics/search/answers", headers=headers, params={"checklistId": K1, **params}
        )
        assert res.status_code == 200, res.text
        return res.json()

    by_value = find(questionId="q1", value="no")
    assert by_value["total"] == 1
    assert by_value["items"] == [
        {
            "auditId": ids["AUD-2"],
            "questionId": "q1",
            "reportNo": "AUD-2",
            "locationName": "North",
            "auditDate": "2027-01-04",
            "sectionTitle": "Hygiene",
            "questionText": "Question q1",
            "answer": "No",
            "comment": "Door cracked again",
        }
    ]
    # Text matches the answer or its comment.
    assert [i["questionText"] for i in find(text="crack")["items"]] == ["Question q1"]
    assert [i["answer"] for i in find(text="BOXES")["items"]] == ["Exit blocked by boxes"]
    assert find(section="s2")["total"] == 1
    assert find(section="s1")["total"] == 2
    missing = api.client.get("/api/analytics/search/answers", headers=headers)
    assert missing.status_code == 422
