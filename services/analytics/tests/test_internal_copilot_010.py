"""Analytics internal function for Copilot's read tools (010 T7; FR-010-14; AC-010-04; plan A6,
A13; research R10).

Copilot forwards the person's grant (issued for copilot); analytics answers with the page code
under that grant's scope. The default period is 8 December 2026 to 6 January 2027.
"""

import asyncio
import uuid
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from getaudits_analytics.internal_app import create_analytics_internal_app
from getaudits_shared.access_grant import (
    GrantCapsule,
    GrantClaims,
    GrantVerifier,
    LocalSigner,
    issue_grant,
    jwks_of,
)
from getaudits_shared.ids import new_id

NOW = datetime(2027, 1, 6, 12, 0, tzinfo=UTC)
COMPANY = "c" * 32
NORTH, SOUTH, EAST = "b" * 32, "d" * 32, "e" * 32
K1 = "1" * 32
SIGNER = LocalSigner.generate()


@pytest.fixture(scope="module")
def internal(migrated_db, services):
    schedules, platform = services
    app = create_analytics_internal_app(
        verifier=GrantVerifier("copilot", jwks_fetcher=lambda: jwks_of(SIGNER)),
        platform=platform,
        schedules=schedules,
        clock=lambda: NOW,
        database_url=migrated_db.app_url,
    )
    with TestClient(app, backend_options={"loop_factory": asyncio.SelectorEventLoop}) as client:
        yield client


class Fake:
    """An internal function the routes call (schedules, platform)."""

    def __init__(self) -> None:
        self.answer = None

    async def call(self, op: str, tenant_id: str, **args):
        from getaudits_shared.internal import InternalCallError

        if self.answer is None:
            raise InternalCallError(f"{op} unavailable in this test")
        return self.answer(op, tenant_id, args)


@pytest.fixture(scope="module")
def services():
    return Fake(), Fake()


def grant(tenant, *, locations=(), service="copilot", sees=("actions", "schedules")) -> str:
    grants = {"feat:analytics": ["analytics:portal:view"]}
    if "actions" in sees:
        grants["feat:actions"] = ["action:portal:view"]
    if "schedules" in sees:
        grants["feat:schedules"] = ["schedule:portal:view"]
    return issue_grant(
        SIGNER,
        GrantClaims(
            sub="sub-1",
            tenant_id=tenant,
            user_id="1" * 32,
            user_name="Ada Lovelace",
            licence="FULL",
            service=service,
            capsules=[
                GrantCapsule(policy_id="p" * 32, grants=grants, location_ids=list(locations))
            ],
        ),
    )


def call(client, tenant, op, **args):
    r = client.post("/invoke", json={"op": op, "tenant_id": tenant, "args": args})
    assert r.status_code == 200, r.text
    return r.json()


def audit(db_rows, tenant, location, name, day, percentage, *, failed=0):
    audit_id = new_id()
    db_rows(
        tenant,
        "INSERT INTO analytics.audit_facts (tenant_id, audit_id, status, report_no, company_id,"
        " company_name, location_id, location_name, checklist_id, checklist_name, audit_date,"
        " time_zone, submitted_at, percentage, failed_count, changed_at) VALUES (%s, %s,"
        " 'submitted', 'AUD-1', %s, 'Acme', %s, %s, %s, 'Kitchen check', %s, 'UTC', %s, %s,"
        " %s, %s)",
        (tenant, audit_id, COMPANY, location, name, K1, day, NOW, percentage, failed, NOW),
    )
    return audit_id


def answer(db_rows, tenant, audit_id, question, *, failed):
    db_rows(
        tenant,
        "INSERT INTO analytics.answer_facts (tenant_id, audit_id, question_id, checklist_id,"
        " question_text, section_id, section_title, question_type, option_ids, option_labels,"
        " score, max_score, failed, not_applicable, comment) VALUES (%s, %s, %s, %s, %s, 's1',"
        " 'Hygiene', 'single-choice', %s, %s, %s, 1, %s, false, NULL)",
        (
            tenant,
            audit_id,
            question,
            K1,
            f"Question {question}",
            ["no" if failed else "yes"],
            ["No" if failed else "Yes"],
            0 if failed else 1,
            failed,
        ),
    )


@pytest.fixture
def seeded(db_rows):
    tenant = uuid.uuid4().hex
    a = audit(db_rows, tenant, NORTH, "North", "2027-01-05", 60, failed=1)
    audit(db_rows, tenant, SOUTH, "South", "2027-01-04", 80)
    audit(db_rows, tenant, EAST, "East", "2027-01-03", 40, failed=2)
    answer(db_rows, tenant, a, "q1", failed=True)
    return tenant


def test_ac_010_04_audit_results_keep_to_the_persons_locations(internal, seeded):
    scoped = grant(seeded, locations=[NORTH, SOUTH])
    out = call(internal, seeded, "audit_results", grant=scoped, groupBy="location")
    assert out["ok"], out
    names = [(i["name"], i["averageScore"]) for i in out["result"]["items"]]
    assert names == [("North", 60.0), ("South", 80.0)]  # East is outside the grant
    everyone = call(internal, seeded, "audit_results", grant=grant(seeded), groupBy="location")
    assert len(everyone["result"]["items"]) == 3


def test_filters_work_as_on_the_page(internal, seeded):
    out = call(
        internal,
        seeded,
        "audit_results",
        grant=grant(seeded),
        groupBy="location",
        query={"from": "2027-01-04", "to": "2027-01-06", "location": [NORTH]},
    )
    assert [i["name"] for i in out["result"]["items"]] == ["North"]
    bad = call(internal, seeded, "audit_results", grant=grant(seeded), query={"secret": "x"})
    assert (bad["ok"], bad["error"]["code"]) == (False, "invalid_filter")
    dates = call(internal, seeded, "audit_results", grant=grant(seeded), query={"from": "x"})
    assert dates["error"]["code"] == "invalid_filter"
    group = call(internal, seeded, "audit_results", grant=grant(seeded), groupBy="auditor")
    assert group["ok"] is False


def test_failed_questions_are_the_dashboard_rows(internal, seeded):
    out = call(internal, seeded, "failed_questions", grant=grant(seeded), limit=5)
    assert out["ok"], out
    [row] = out["result"]["items"]
    assert (row["questionText"], row["failed"], row["failureRate"]) == ("Question q1", 1, 100.0)
    bad = call(internal, seeded, "failed_questions", grant=grant(seeded), limit=26)
    assert bad["error"]["code"] == "invalid_request"


def test_actions_and_schedules_need_their_access(internal, seeded, services):
    schedules, _ = services
    schedules.answer = lambda op, tenant, args: {"rows": []}
    blind = grant(seeded, sees=())
    actions = call(internal, seeded, "actions_summary", grant=blind)
    assert (actions["ok"], actions["error"]["code"]) == (False, "forbidden")
    plans = call(internal, seeded, "schedule_completion", grant=blind)
    assert plans["error"]["code"] == "forbidden"
    out = call(internal, seeded, "actions_summary", grant=grant(seeded))
    assert out["ok"], out
    assert set(out["result"]) >= {"weekly", "byPriority", "topLocations"}


def test_list_checklists_names_no_people(internal, seeded, services):
    out = call(internal, seeded, "list_checklists", grant=grant(seeded))
    assert out["ok"], out
    result = out["result"]
    assert set(result) == {"companies", "locations", "checklists", "unavailable"}
    assert result["checklists"] == [{"id": K1, "name": "Kitchen check"}]


def test_the_grant_must_be_for_copilot_and_this_tenant(internal, seeded):
    other_tenant = grant(uuid.uuid4().hex)
    wrong = call(internal, seeded, "audit_results", grant=other_tenant)
    assert wrong["error"]["code"] == "grant_mismatch"
    for_analytics = grant(seeded, service="analytics")
    assert call(internal, seeded, "audit_results", grant=for_analytics)["error"]["code"] == (
        "grant_invalid"
    )
    assert call(internal, seeded, "audit_results")["error"]["code"] == "missing_grant"


def test_people_names_are_listed_for_removal(internal, seeded, db_rows):
    db_rows(
        seeded,
        "UPDATE analytics.audit_facts SET auditor_id = %s, auditor_name = 'Grace Hopper'",
        ("9" * 32,),
    )
    out = call(internal, seeded, "people_names", grant=grant(seeded))
    assert out["ok"], out
    assert "Grace Hopper" in out["result"]
