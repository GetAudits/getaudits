"""Shared builders for the actions tests: configurations, rules and audit events."""

from datetime import UTC, datetime

from getaudits_shared.events import Event
from getaudits_shared.ids import new_id

CONFIGURATIONS = "/api/actions/configurations"
RULES = "/api/actions/assignee-rules"
# The API tests run at this time (conftest.NOW): Wednesday 6 January 2027, 12:00 UTC.
NOW = datetime(2027, 1, 6, 12, 0, tzinfo=UTC)

PRIORITIES = [
    {"id": "high", "label": "High", "color": "#c62828", "dueInValue": 1, "dueInUnit": "days"},
    {
        "id": "medium",
        "label": "Medium",
        "color": "#ef6c00",
        "dueInValue": 3,
        "dueInUnit": "days",
        "isDefault": True,
    },
    {"id": "low", "label": "Low", "color": "#2e7d32", "dueInValue": 7, "dueInUnit": "days"},
]


def configuration(api, headers, **over) -> dict:
    settings = {"priorityChoices": PRIORITIES, **over.pop("settings", {})}
    body = {
        "name": over.pop("name", f"Config {new_id()[:6]}"),
        "actionType": "Corrective",
        "applyMode": "manual",
        "scope": "all",
        "settings": settings,
        **over,
    }
    r = api.client.post(CONFIGURATIONS, json=body, headers=headers)
    assert r.status_code == 201, r.text
    made = r.json()
    if body["scope"] == "all":
        r = api.client.post(f"{CONFIGURATIONS}/{made['id']}/make-default", headers=headers)
        assert r.status_code == 200, r.text
    return made


def rule(api, headers, assignees, *, default=False, **over) -> dict:
    body = {
        "name": over.pop("name", f"Rule {new_id()[:6]}"),
        "ruleType": "ad_hoc",
        "locationIds": [],
        "assignees": assignees,
        **over,
    }
    r = api.client.post(RULES, json=body, headers=headers)
    assert r.status_code == 201, r.text
    made = r.json()
    if default:
        api.client.post(f"{RULES}/{made['id']}/make-default", headers=headers)
    return made


def submitted_event(
    tenant: str,
    place: dict,
    *,
    at: datetime,
    audit_id: str | None = None,
    checklist_id: str | None = None,
    failed: list[tuple[str, str]] = (("q1", "Is the fire door shut?"),),
    report_no: str = "AUD-000001",
) -> Event:
    data = {
        "audit_id": audit_id or new_id(),
        "occurrence_id": None,
        "user_id": "1" * 32,
        "user_name": "Ada Lovelace",
        "report_no": report_no,
        "score": 3,
        "max_score": 4,
        "percentage": 75,
        "rating": "fair",
        "failed_count": len(failed),
        "failed_questions": [{"id": q, "text": text} for q, text in failed],
        "checklist_id": checklist_id or new_id(),
        "checklist_name": "Fire safety",
        "version_id": new_id(),
        "version_number": 1,
        "department_ids": [],
        "company_id": place["company_id"],
        "company_name": place["company_name"],
        "location_id": place["location_id"],
        "location_name": place["location_name"],
        "time_zone": place["time_zone"],
        "audit_date": at.date().isoformat(),
        "auditor_id": "1" * 32,
        "auditor_name": "Ada Lovelace",
        "submitted_at": at.isoformat(),
    }
    return Event(
        id=new_id(),
        kind="audit.submitted",
        tenant_id=tenant,
        at=at,
        producer="audits",
        data=data,
    )


def audit_event(kind: str, tenant: str, audit_id: str, at: datetime, **data) -> Event:
    return Event(
        id=new_id(),
        kind=kind,
        tenant_id=tenant,
        at=at,
        producer="audits",
        data={
            "audit_id": audit_id,
            "occurrence_id": None,
            "user_id": "1" * 32,
            "user_name": "Ada Lovelace",
            **data,
        },
    )
