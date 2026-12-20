"""Public API v1 reporting (feature 011 T7; FR-011-14, 15; AC-011-07).

The test clock is 6 January 2027 12:00 UTC, 17:30 in Asia/Kolkata (the actions' time zone).
"""

import asyncio
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from getaudits_analytics.public_app import create_analytics_public_app
from getaudits_shared.access_grant import (
    HEADER,
    GrantCapsule,
    GrantClaims,
    GrantVerifier,
    issue_grant,
    jwks_of,
)
from getaudits_shared.db import make_pool
from getaudits_shared.ids import new_id

from .conftest import SCHEDULES
from .test_action_plan import COMPANY, NOW, SITE_1, SITE_2, action

REPORTING = {
    "feat:actions": ["action:api:read"],
    "feat:analytics": ["analytics:api:read"],
    "feat:audits": ["audit:api:read"],
}


@pytest.fixture(scope="module")
def public(migrated_db, api):
    pool = make_pool(conninfo=migrated_db.app_url, min_size=1, max_size=2)
    verifier = GrantVerifier("analytics", jwks_fetcher=lambda: jwks_of(api.signer))
    app = create_analytics_public_app(
        pool=pool, grant_verifier=verifier, clock=lambda: NOW, schedules=SCHEDULES
    )
    loop = {"loop_factory": asyncio.SelectorEventLoop}
    with TestClient(app, backend_options=loop, raise_server_exceptions=False) as client:
        yield client


def key(api, tenant: str, grants=REPORTING, *, locations=()) -> dict:
    claims = GrantClaims(
        sub="a" * 32,
        tenant_id=tenant,
        user_id="a" * 32,
        user_name="API key: BI export",
        licence="API",
        service="analytics",
        capsules=[GrantCapsule(policy_id="a" * 32, grants=grants, location_ids=list(locations))],
        actor_kind="api_key",
    )
    return {HEADER: issue_grant(api.signer, claims)}


def day(n: int) -> datetime:
    return NOW - timedelta(days=n)


# Actions (FR-011-14)


def test_actions_newest_raised_first_with_days_overdue(api, public, tenant, db_rows):
    late = action(db_rows, tenant, "ACT-1", "open", day(3), raised=day(10), priority="High")
    done = action(db_rows, tenant, "ACT-2", "closed", day(3), raised=day(5), closed=day(4))
    action(db_rows, tenant, "ACT-3", "open", day(1), raised=day(2), archived=True)
    action(db_rows, tenant, "ACT-4", "open", day(1), raised=day(60))  # before the period

    assert public.get("/v1/reporting/actions", headers=key(api, tenant, {})).status_code == 403
    res = public.get("/v1/reporting/actions", headers=key(api, tenant))
    assert res.status_code == 200, res.text
    items = res.json()["items"]
    assert [i["id"] for i in items] == [done, late]
    first = items[1]
    assert (first["number"], first["priority"], first["overdueDays"]) == ("ACT-1", "High", 3)
    assert items[0]["overdueDays"] == 0  # closed
    assert first["locationId"] == SITE_1
    assert first["companyId"] == COMPANY


def test_action_filters_paging_and_limits(api, public, tenant, db_rows):
    a = action(db_rows, tenant, "A-1", "open", day(-3), raised=day(3), priority="Low")
    b = action(db_rows, tenant, "A-2", "open", day(-3), raised=day(2), location=SITE_2)
    c = action(db_rows, tenant, "A-3", "closed", day(-3), raised=day(1), closed=day(1))
    headers = key(api, tenant)
    page = public.get("/v1/reporting/actions", headers=headers, params={"limit": 2}).json()
    assert [i["id"] for i in page["items"]] == [c, b]
    rest = public.get(
        "/v1/reporting/actions", headers=headers, params={"cursor": page["nextCursor"]}
    ).json()
    assert [i["id"] for i in rest["items"]] == [a]

    by_status = public.get("/v1/reporting/actions", headers=headers, params={"status": "CLOSED"})
    assert [i["id"] for i in by_status.json()["items"]] == [c]
    by_priority = public.get("/v1/reporting/actions", headers=headers, params={"priority": "low"})
    assert [i["id"] for i in by_priority.json()["items"]] == [a]
    by_place = public.get("/v1/reporting/actions", headers=headers, params={"locationId": SITE_2})
    assert [i["id"] for i in by_place.json()["items"]] == [b]
    limited = public.get("/v1/reporting/actions", headers=key(api, tenant, locations=[SITE_2]))
    assert [i["id"] for i in limited.json()["items"]] == [b]
    period = {"from": day(2).date().isoformat(), "to": day(2).date().isoformat()}
    one_day = public.get("/v1/reporting/actions", headers=headers, params=period)
    assert [i["id"] for i in one_day.json()["items"]] == [b]
    too_long = {"from": "2025-01-01", "to": "2027-01-06"}
    res = public.get("/v1/reporting/actions", headers=headers, params=too_long)
    assert (res.status_code, res.json()["error"]["code"]) == (422, "invalid_filter")


def test_another_tenant_sees_no_actions(api, public, tenant, db_rows):
    """AC-011-07."""
    action(db_rows, tenant, "X-1", "open", day(1), raised=day(1))
    other = public.get("/v1/reporting/actions", headers=key(api, new_id()))
    assert other.json()["items"] == []


# Schedule completion (FR-011-15)


def test_schedule_completion_per_location_and_month(api, public, tenant, services):
    schedules, _ = services
    schedules.answer = lambda op, tenant_id, args: {
        "rows": [
            {
                "groupId": SITE_1,
                "groupName": "North",
                "bucket": "2026-12-01",
                "planned": 10,
                "completedOnTime": 6,
                "completedLate": 2,
                "missed": 1,
                "skipped": 1,
            }
        ]
    }
    params = {"from": "2026-12-01", "to": "2027-01-06", "period": "month"}
    res = public.get(
        "/v1/reporting/schedule-completion",
        headers=key(api, tenant, locations=[SITE_1]),
        params=params,
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert (body["groupBy"], body["period"]) == ("location", "month")
    assert body["rows"] == [
        {
            "groupId": SITE_1,
            "groupName": "North",
            "periodStart": "2026-12-01",
            "planned": 10,
            "completedOnTime": 6,
            "completedLate": 2,
            "missed": 1,
            "skipped": 1,
            "completionRate": 80.0,
        }
    ]
    op, args = schedules.calls[0]
    assert op == "occurrence_counts"
    assert (args["group_by"], args["bucket"], args["from"]) == ("location", "month", "2026-12-01")
    assert args["scope"] == [
        {
            "entity_ids": [],
            "location_ids": [SITE_1],
            "checklist_ids": [],
            "department_ids": [],
            "checklist_tag_ids": [],
        }
    ]


def test_schedule_completion_needs_reporting_and_the_service(api, public, tenant, services):
    schedules, _ = services
    actions_only = {"feat:actions": ["action:api:read"]}
    res = public.get("/v1/reporting/schedule-completion", headers=key(api, tenant, actions_only))
    assert res.status_code == 403
    schedules.down = True
    res = public.get("/v1/reporting/schedule-completion", headers=key(api, tenant))
    assert (res.status_code, res.json()["error"]["code"]) == (503, "schedules_unavailable")
    res = public.get(
        "/v1/reporting/schedule-completion", headers=key(api, tenant), params={"period": "year"}
    )
    assert res.status_code == 422
