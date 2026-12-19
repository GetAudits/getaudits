"""The report of a submitted audit as JSON (006 T19; FR-006-25; AC-006-07; plan A15; BR-006-05)."""

from datetime import UTC, datetime, timedelta

from getaudits_reports.consumer_app import HANDLERS
from getaudits_shared.ids import new_id
from psycopg.types.json import Jsonb

from .test_consumer import changed, event, submitted

AT = datetime(2027, 1, 6, 9, 30, tzinfo=UTC)
CHECKLIST, COMPANY, LOCATION, DEPARTMENT = "c" * 32, "a" * 32, "b" * 32, "e" * 32


def hid(n: int) -> str:
    return f"{n:032x}"


def yes_no(qid: int, base: int, **extra) -> dict:
    return {
        "id": hid(qid),
        "type": "single-choice",
        "text": f"Question {qid}",
        "options": [
            {"id": hid(base + 1), "label": "Yes", "score": 1},
            {"id": hid(base + 2), "label": "No", "score": 0, "failed": True},
            {"id": hid(base + 3), "label": "N/A", "na": True},
        ],
        **extra,
    }


CONTENT = {
    "scoring": True,
    "pages": [
        {
            "id": hid(1),
            "title": "Front of house",
            "sections": [
                {
                    "id": hid(2),
                    "title": "Doors",
                    "questions": [
                        {**yes_no(10, 100), "text": "Is the fire door shut?"},
                        {
                            "id": hid(11),
                            "type": "number",
                            "text": "Fridge temperature",
                            "unit": "C",
                        },
                    ],
                    "subsections": [
                        {
                            "id": hid(3),
                            "title": "Exits",
                            "questions": [{**yes_no(12, 200), "text": "Exit signs lit?"}],
                        }
                    ],
                },
                {
                    "id": hid(4),
                    "title": "Floors",
                    "questions": [
                        {**yes_no(13, 300), "text": "Is the floor clean?"},
                        # Shown only when the floor is not clean: hidden in this audit.
                        {
                            **yes_no(
                                14, 400, condition={"questionId": hid(13), "anyOf": [hid(302)]}
                            ),
                            "text": "Was it reported?",
                        },
                    ],
                },
            ],
        }
    ],
}


def audit_read(audit_id: str, **over) -> dict:
    answers = {
        hid(10): {"value": [hid(102)], "note": "Wedged open"},
        hid(11): {"value": 4.5},
        hid(12): {"value": [hid(201)]},
        hid(13): {"value": [hid(301)]},
    }
    audit = {
        "id": audit_id,
        "reportNo": "AUD-000005",
        "status": "submitted",
        "archived": False,
        "companyId": COMPANY,
        "companyName": "Company One",
        "location": {"id": LOCATION, "code": "S-1", "name": "Site One", "timeZone": "Asia/Kolkata"},
        "checklistId": CHECKLIST,
        "checklistName": "Fire safety",
        "departmentIds": [DEPARTMENT],
        "versionId": "d" * 32,
        "versionNumber": 3,
        "auditorId": "1" * 32,
        "auditorName": "Ada Lovelace",
        "auditDate": "2027-01-06",
        "score": 2,
        "maxScore": 3,
        "percentage": 66.7,
        "rating": "poor",
        "failedCount": 1,
        "setup": [
            {
                "fieldId": hid(50),
                "fieldName": "Shift",
                "fieldType": "single_choice",
                "value": "Day",
            },
            {"fieldId": hid(51), "fieldName": "Covers", "fieldType": "number", "value": 40.0},
        ],
        "answers": answers,
        "submittedAt": AT.isoformat(),
        "submittedByName": "Ada Lovelace",
        **over,
    }
    files = [
        {
            "id": hid(60),
            "questionId": hid(10),
            "kind": "photo",
            "fileName": "door.jpg",
            "contentType": "image/jpeg",
            "size": 1000,
            "state": "stored",
            "addedAt": AT.isoformat(),
            "url": "https://files.example.test/door",
        }
    ]
    return {"audit": audit, "content": CONTENT, "attachments": files}


PLACE = {
    "location_id": LOCATION,
    "location_name": "Site One",
    "location_code": "S-1",
    "company_id": COMPANY,
    "company_name": "Company One",
    "time_zone": "Asia/Kolkata",
    "active": True,
    "address": {
        "street": "1 High Street",
        "city": "Pune",
        "state": None,
        "postcode": "411001",
        "country": "India",
    },
}


def handle(in_tenant, e) -> None:
    in_tenant(e.tenant_id, lambda cur: HANDLERS[e.kind](cur, e))


def seed(in_tenant, internal, tenant: str, at: datetime = AT, **over) -> str:
    """A submitted audit: the copy (from its event) and the audits and platform reads."""
    audits, platform = internal
    audit_id = new_id()
    fields = {
        "checklist_id": CHECKLIST,
        "company_id": COMPANY,
        "location_id": LOCATION,
        "department_ids": [DEPARTMENT],
        **over,
    }
    handle(in_tenant, submitted(tenant, at, audit_id=audit_id, **fields))
    audits.answers[(tenant, audit_id)] = audit_read(audit_id, submittedAt=at.isoformat())
    platform.answers[(tenant, LOCATION)] = PLACE
    return audit_id


def get(api, tenant: str, audit_id: str, **grant):
    return api.client.get(f"/api/reports/reports/{audit_id}", headers=api.as_user(tenant, **grant))


def test_every_part_of_the_report_is_present(api, tenant, in_tenant, internal):
    """FR-006-25 and AC-006-07: header, score, history, summary, sections, failed answers,
    answers with notes and photos, actions, setup, in the default order."""
    audit_id = seed(in_tenant, internal, tenant)
    action = new_id()
    handle(
        in_tenant,
        changed(
            tenant,
            action,
            AT,
            audit_id=audit_id,
            question_id=hid(10),
            assignees=[{"user_id": None, "email": None, "name": "Bea Brown"}],
        ),
    )
    r = get(api, tenant, audit_id)
    assert r.status_code == 200, r.text
    report = r.json()
    assert report["parts"] == [
        "header",
        "history",
        "summary",
        "sections",
        "failed",
        "answers",
        "actions",
        "setup",
        "confidentiality",
    ]
    assert report["title"] == "Audit report"
    assert (report["reportNo"], report["settingsVersion"]) == ("AUD-000005", 1)
    header = report["header"]
    assert header["checklistName"] == "Fire safety"
    assert (header["locationName"], header["locationCode"]) == ("Site One", "S-1")
    assert header["address"]["city"] == "Pune"
    assert header["auditDate"] == "2027-01-06"
    # 09:30 UTC is 15:00 in Asia/Kolkata.
    assert header["submittedLocal"].startswith("2027-01-06T15:00:00+05:30")
    assert header["auditorName"] == "Ada Lovelace"
    assert report["score"] == {
        "score": 2,
        "maxScore": 3,
        "percentage": 66.7,
        "rating": "poor",
        "ratingLabel": "Poor",
        "failedCount": 1,
    }
    assert report["summary"] == (
        "Fire safety at Site One on 6 January 2027 scored 66.7% (Poor), with 1 failed answer."
    )
    assert [
        (s["title"], s["score"], s["maxScore"], s["percentage"]) for s in report["sections"]
    ] == [
        ("Doors", 1, 2, 50.0),
        ("Floors", 1, 1, 100.0),
    ]
    [failed] = report["failed"]
    assert (failed["text"], failed["answer"], failed["note"]) == (
        "Is the fire door shut?",
        "No",
        "Wedged open",
    )
    assert [f["fileName"] for f in failed["files"]] == ["door.jpg"]
    groups = [(g["sectionTitle"], [i["text"] for i in g["items"]]) for g in report["answers"]]
    # The hidden question is left out; the subsection is its own group.
    assert groups == [
        ("Doors", ["Is the fire door shut?", "Fridge temperature"]),
        ("Exits", ["Exit signs lit?"]),
        ("Floors", ["Is the floor clean?"]),
    ]
    fridge = report["answers"][0]["items"][1]
    assert (fridge["answer"], fridge["answered"], fridge["failed"]) == ("4.5 C", True, False)
    [act] = report["actions"]
    assert (act["actionId"], act["number"], act["questionId"], act["assignees"]) == (
        action,
        "ACT-000001",
        hid(10),
        ["Bea Brown"],
    )
    assert report["setup"] == [{"name": "Shift", "value": "Day"}, {"name": "Covers", "value": "40"}]
    assert report["confidentiality"] is None
    assert report["description"] is None


def test_history_is_the_last_4_results_at_the_location_oldest_first(
    api, tenant, in_tenant, internal
):
    earlier = [
        seed(in_tenant, internal, tenant, AT - timedelta(days=d), percentage=p)
        for d, p in ((5, 50), (4, 60), (3, 70), (2, 80))
    ]
    # Another location's result and a reopened one are not history.
    seed(in_tenant, internal, tenant, AT - timedelta(days=1), location_id="f" * 32)
    gone = seed(in_tenant, internal, tenant, AT - timedelta(hours=1))
    handle(in_tenant, event("audit.reopened", tenant, AT, audit_id=gone))
    current = seed(in_tenant, internal, tenant, AT + timedelta(hours=1), percentage=66.7)
    history = get(api, tenant, current).json()["history"]
    assert [h["auditId"] for h in history] == [*earlier[1:], current]
    assert [h["percentage"] for h in history] == [60, 70, 80, 66.7]
    assert [h["current"] for h in history] == [False, False, False, True]


def test_settings_choose_parts_order_title_and_texts(api, tenant, in_tenant, internal, db_rows):
    audit_id = seed(in_tenant, internal, tenant)
    payload = {
        "title": "Site inspection",
        "parts": ["header", "summary", "confidentiality"],
        "confidentiality": {"enabled": True, "text": "For internal use only."},
        "description": {"enabled": False, "text": "Hidden"},
        "logos": {"primary": {"logoId": hid(70), "placement": "right"}},
    }
    db_rows(
        tenant,
        "INSERT INTO reports.settings (tenant_id, id, version, payload) VALUES (%s, %s, 3, %s)",
        (tenant, new_id(), Jsonb(payload)),
    )
    report = get(api, tenant, audit_id).json()
    assert report["parts"] == ["header", "summary", "confidentiality"]
    assert (report["title"], report["settingsVersion"]) == ("Site inspection", 3)
    assert report["confidentiality"] == "For internal use only."
    assert report["description"] is None
    assert report["logos"] == {
        "primary": {"logoId": hid(70), "placement": "right"},
        "secondary": None,
    }
    # A checklist's own settings win over the tenant's.
    db_rows(
        tenant,
        "INSERT INTO reports.settings (tenant_id, id, checklist_id, version, payload)"
        " VALUES (%s, %s, %s, 1, %s)",
        (tenant, new_id(), CHECKLIST, Jsonb({"title": "Fire report"})),
    )
    report = get(api, tenant, audit_id).json()
    assert (report["title"], report["settingsVersion"]) == ("Fire report", 1)


def test_br_006_05_a_reopened_audit_has_no_report(api, tenant, in_tenant, internal):
    audit_id = seed(in_tenant, internal, tenant)
    handle(in_tenant, event("audit.reopened", tenant, AT + timedelta(hours=1), audit_id=audit_id))
    r = get(api, tenant, audit_id)
    assert (r.status_code, r.json()["error"]["code"]) == (409, "report_withdrawn")


def test_the_audits_service_decides_when_the_copy_is_behind(api, tenant, in_tenant, internal):
    audit_id = seed(in_tenant, internal, tenant)
    internal[0].refusals[(tenant, audit_id)] = "not_submitted"
    r = get(api, tenant, audit_id)
    assert (r.status_code, r.json()["error"]["code"]) == (409, "report_withdrawn")


def test_unknown_audit_is_404(api, tenant):
    assert get(api, tenant, new_id()).status_code == 404
    assert get(api, tenant, "not-an-id").status_code == 404


def test_without_view_access_is_403(api, tenant, in_tenant, internal):
    audit_id = seed(in_tenant, internal, tenant)
    r = get(api, tenant, audit_id, actions=())
    assert (r.status_code, r.json()["error"]["code"]) == (403, "forbidden")


def test_out_of_scope_location_or_checklist_is_403(api, tenant, in_tenant, internal):
    audit_id = seed(in_tenant, internal, tenant)
    for grant in ({"location_ids": ["f" * 32]}, {"checklist_ids": ["f" * 32]}, {"tags": [hid(9)]}):
        r = get(api, tenant, audit_id, **grant)
        assert (r.status_code, r.json()["error"]["code"]) == (403, "out_of_scope"), grant
    assert get(api, tenant, audit_id, departments=[DEPARTMENT]).status_code == 200
    assert get(api, tenant, audit_id, location_ids=[LOCATION]).status_code == 200


def test_another_tenants_report_is_not_found(api, tenant, in_tenant, internal):
    audit_id = seed(in_tenant, internal, tenant)
    assert get(api, new_id(), audit_id).status_code == 404


def test_unreachable_audits_service_is_503(api, tenant, in_tenant, internal):
    audit_id = seed(in_tenant, internal, tenant)
    internal[0].down = True
    r = get(api, tenant, audit_id)
    assert (r.status_code, r.json()["error"]["code"]) == (503, "audits_unavailable")


def test_a_gone_location_leaves_the_address_out(api, tenant, in_tenant, internal):
    audit_id = seed(in_tenant, internal, tenant)
    del internal[1].answers[(tenant, LOCATION)]
    r = get(api, tenant, audit_id)
    assert r.status_code == 200
    assert r.json()["header"]["address"] is None
