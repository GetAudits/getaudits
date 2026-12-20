"""Incident dashboard and incident summary (007 T13; FR-007-18 to 20; AC-007-05).

An incident is an audit of a checklist marked as an incident form; its category, severity and
classification come from the questions with those roles (copied with the audit, T8).
"""

from datetime import UTC, datetime

from getaudits_shared.ids import new_id

NOW = datetime(2027, 1, 6, 12, 0, tzinfo=UTC)
COMPANY = "c" * 32
SITE_1, SITE_2 = "b" * 32, "d" * 32
IK, K1 = "7" * 32, "1" * 32
ANN, BEN = "a" * 32, "f" * 32


def incident(
    db_rows,
    tenant,
    report,
    location,
    day,
    *,
    category=None,
    severity=None,
    classification=None,
    auditor=ANN,
    status="submitted",
    kind="incident",
):
    audit_id = new_id()

    def ident(label):
        return label.lower() if label else None

    db_rows(
        tenant,
        "INSERT INTO analytics.audit_facts (tenant_id, audit_id, status, report_no, company_id,"
        " company_name, location_id, location_name, checklist_id, checklist_name, checklist_kind,"
        " auditor_id, auditor_name, audit_date, time_zone, submitted_at, percentage,"
        " incident_category, incident_category_id, incident_severity, incident_severity_id,"
        " incident_classification, incident_classification_id, changed_at) VALUES (%s, %s, %s,"
        " %s, %s, 'Acme', %s, %s, %s, %s, %s, %s, %s, %s, 'Asia/Kolkata', %s, %s, %s, %s, %s,"
        " %s, %s, %s, %s)",
        (
            tenant,
            audit_id,
            status,
            report,
            COMPANY,
            location,
            "North" if location == SITE_1 else "South",
            IK if kind == "incident" else K1,
            "Incident report" if kind == "incident" else "Kitchen check",
            kind,
            auditor,
            "Ann" if auditor == ANN else "Ben",
            day,
            NOW if status == "submitted" else None,
            100 if status == "submitted" else None,
            category,
            ident(category),
            severity,
            ident(severity),
            classification,
            ident(classification),
            NOW,
        ),
    )
    return audit_id


def seed(db_rows, tenant):
    ids = {
        "INC-1": incident(
            db_rows,
            tenant,
            "INC-1",
            SITE_1,
            "2027-01-05",
            category="Fire",
            severity="High",
            classification="Hazard",
        ),
        "INC-2": incident(
            db_rows,
            tenant,
            "INC-2",
            SITE_1,
            "2027-01-04",
            category="Fire",
            severity="Low",
            auditor=BEN,
        ),
        "INC-3": incident(
            db_rows, tenant, "INC-3", SITE_2, "2027-01-03", category="Slip", severity="High"
        ),
    }
    # An incident still being reported, and an ordinary audit that is not an incident.
    incident(db_rows, tenant, "INC-4", SITE_2, "2027-01-06", status="in_progress")
    incident(db_rows, tenant, "AUD-1", SITE_1, "2027-01-05", kind="audit")
    return ids


def get(api, tenant, path, headers=None, **params):
    return api.client.get(
        f"/api/analytics{path}", headers=headers or api.as_user(tenant), params=params
    )


def counts(items):
    return [(i["id"], i["label"], i["count"]) for i in items]


def test_ac_007_05_counts_match_and_a_bar_filters_the_list(api, db_rows, tenant, services):
    ids = seed(db_rows, tenant)
    res = get(api, tenant, "/incidents", status="submitted")
    assert res.status_code == 200, res.text
    body = res.json()
    assert counts(body["byCategory"]) == [("fire", "Fire", 2), ("slip", "Slip", 1)]
    assert counts(body["bySeverity"]) == [("high", "High", 2), ("low", "Low", 1)]
    assert counts(body["byClassification"]) == [("hazard", "Hazard", 1), (None, None, 2)]
    assert counts(body["byLocation"]) == [(SITE_1, "North", 2), (SITE_2, "South", 1)]
    assert [i["reportNo"] for i in body["items"]] == ["INC-1", "INC-2", "INC-3"]
    first = body["items"][0]
    assert first == {
        "auditId": ids["INC-1"],
        "reportNo": "INC-1",
        "auditDate": "2027-01-05",
        "locationName": "North",
        "checklistName": "Incident report",
        "category": "Fire",
        "severity": "High",
        "classification": "Hazard",
        "reporter": "Ann",
        "status": "submitted",
    }
    # Selecting the Fire bar filters the list; the charts keep showing the whole filter.
    fire = get(api, tenant, "/incidents", status="submitted", category="fire").json()
    assert [i["reportNo"] for i in fire["items"]] == ["INC-1", "INC-2"]
    assert fire["total"] == 2
    assert counts(fire["byCategory"]) == counts(body["byCategory"])


def test_incidents_include_reports_in_progress_unless_filtered(api, db_rows, tenant, services):
    seed(db_rows, tenant)
    body = get(api, tenant, "/incidents").json()
    assert [i["reportNo"] for i in body["items"]] == ["INC-4", "INC-1", "INC-2", "INC-3"]
    assert (None, None, 1) in counts(body["byCategory"])  # INC-4 has no category yet
    progress = get(api, tenant, "/incidents", status="in_progress").json()
    assert [i["reportNo"] for i in progress["items"]] == ["INC-4"]
    assert get(api, tenant, "/incidents", status="lost").status_code == 422


def test_incidents_reporter_severity_and_scope(api, db_rows, tenant, services):
    seed(db_rows, tenant)
    by_ben = get(api, tenant, "/incidents", reporter=BEN).json()
    assert [i["reportNo"] for i in by_ben["items"]] == ["INC-2"]
    high = get(api, tenant, "/incidents", severity="high").json()
    assert [i["reportNo"] for i in high["items"]] == ["INC-1", "INC-3"]
    north = get(
        api, tenant, "/incidents", headers=api.as_user(tenant, location_ids=[SITE_1])
    ).json()
    assert {i["reportNo"] for i in north["items"]} == {"INC-1", "INC-2"}
    assert get(api, tenant, "/incidents", reporter="ann").status_code == 422


def test_incident_summary_by_company_and_location_tag(api, db_rows, tenant, services):
    seed(db_rows, tenant)
    _, platform = services

    def platform_answer(op, tenant_id, args):
        return {
            "locations": [
                {"id": SITE_1, "tags": [{"id": "e" * 32, "label": "Region: East"}]},
                {"id": SITE_2, "tags": []},
            ],
            "next": None,
        }

    platform.answer = platform_answer
    by_company = get(api, tenant, "/incidents/summary", status="submitted").json()
    assert by_company["groupBy"] == "company"
    (acme,) = by_company["items"]
    assert (acme["id"], acme["name"], acme["total"]) == (COMPANY, "Acme", 3)
    assert counts(acme["byCategory"]) == [("fire", "Fire", 2), ("slip", "Slip", 1)]
    assert counts(acme["bySeverity"]) == [("high", "High", 2), ("low", "Low", 1)]

    by_tag = get(
        api, tenant, "/incidents/summary", groupBy="locationTag", status="submitted"
    ).json()
    rows = [(r["id"], r["name"], r["total"]) for r in by_tag["items"]]
    # North carries the Region: East tag; South has no tag.
    assert rows == [("e" * 32, "Region: East", 2), (None, None, 1)]
    platform.down = True
    down = get(api, tenant, "/incidents/summary", groupBy="locationTag")
    assert down.status_code == 503
