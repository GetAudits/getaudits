"""Public API v1 schedules and occurrences (feature 011 T9; FR-011-22, 23; AC-011-07).

The clock is conftest NOW, Wednesday 6 January 2027 12:00 UTC.
"""

import asyncio
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from getaudits_schedules.public_app import create_schedules_public_app
from getaudits_shared.access_grant import (
    GrantCapsule,
    GrantClaims,
    GrantVerifier,
    issue_grant,
    jwks_of,
)
from getaudits_shared.db import make_pool
from getaudits_shared.ids import new_id
from getaudits_shared.internal import InternalCallError

from .conftest import NOW
from .test_schedules_api import CO_A, CO_B, DEPT, KOLKATA, LONDON, SAFETY, STOCK

B_SITE = "33" * 16
KEY_ID = "a" * 32
PERSON, LEAVER = "5" * 32, "6" * 32
READ_WRITE = {"feat:schedules": ["schedule:api:read", "schedule:api:write"]}
PLACES = {
    LONDON: ("London site", "Europe/London", CO_A, True),
    KOLKATA: ("Kolkata site", "Asia/Kolkata", CO_A, True),
    B_SITE: ("Other site", "UTC", CO_B, True),
}
CHECKLISTS = {
    SAFETY: ("Fire Safety", [], True),
    STOCK: ("Stock", [DEPT], False),  # archived: audits cannot start on it
}


class Fake:
    """An internal function for tests: platform `locations` and `recipients`, audits
    `checklists`, answered from the tables above; `down` fails every call."""

    def __init__(self) -> None:
        self.down = False
        self.calls: list[str] = []

    async def call(self, op: str, tenant_id: str, **args):
        self.calls.append(op)
        if self.down:
            raise InternalCallError(op)
        if op == "locations":
            return {
                "locations": [
                    {
                        "id": i,
                        "name": PLACES[i][0],
                        "timeZone": PLACES[i][1],
                        "companyId": PLACES[i][2],
                        "companyName": f"Company {PLACES[i][2][:2]}",
                        "active": PLACES[i][3],
                    }
                    for i in args["ids"]
                    if i in PLACES
                ],
                "next": None,
            }
        if op == "recipients":
            return [{"id": u, "name": "Pat Doe", "email": "p@example.test"} for u in args["users"]]
        if op == "checklists":
            return [
                {
                    "id": i,
                    "name": CHECKLISTS[i][0],
                    "department_ids": CHECKLISTS[i][1],
                    "tag_ids": [],
                    "active": CHECKLISTS[i][2],
                }
                for i in args["ids"]
                if i in CHECKLISTS
            ]
        raise AssertionError(op)


class People(Fake):
    async def call(self, op: str, tenant_id: str, **args):
        if op == "recipients" and not self.down:
            self.calls.append(op)
            return [{"id": PERSON, "name": "Pat Doe", "email": "p@example.test"}]
        return await super().call(op, tenant_id, **args)


PLATFORM, AUDITS = People(), Fake()


@pytest.fixture
def services():
    for fake in (PLATFORM, AUDITS):
        fake.down, fake.calls = False, []
    return PLATFORM, AUDITS


@pytest.fixture(scope="module")
def public(migrated_db, api):
    pool = make_pool(conninfo=migrated_db.app_url, min_size=1, max_size=2)
    verifier = GrantVerifier("schedules", jwks_fetcher=lambda: jwks_of(api.signer))
    app = create_schedules_public_app(
        pool=pool,
        grant_verifier=verifier,
        clock=lambda: NOW,
        platform=PLATFORM,
        audits=AUDITS,
    )
    loop = {"loop_factory": asyncio.SelectorEventLoop}
    with TestClient(app, backend_options=loop, raise_server_exceptions=False) as client:
        yield client


def key(api, tenant: str, grants=READ_WRITE, *, locations=(), checklists=()) -> dict:
    claims = GrantClaims(
        sub=KEY_ID,
        tenant_id=tenant,
        user_id=KEY_ID,
        user_name="API key: Rota",
        licence="API",
        service="schedules",
        capsules=[
            GrantCapsule(
                policy_id=KEY_ID,
                grants=grants,
                location_ids=list(locations),
                checklist_ids=list(checklists),
            )
        ],
        actor_kind="api_key",
    )
    return {"X-Access-Grant": issue_grant(api.signer, claims)}


def body(**over) -> dict:
    return {
        "locationIds": [LONDON, KOLKATA],
        "checklistIds": [SAFETY],
        "assigneeIds": [PERSON],
        "assigneeMode": "any",
        "rule": {"kind": "weekly", "weekdays": [0], "start": "2027-01-04"},
        "startTime": "09:00",
        "durationMinutes": 120,
        **over,
    }


def test_create_resolves_ids_and_runs_the_product_checks(api, public, tenant, services, db_rows):
    """FR-011-22: the 004 shape and generation; names come from the platform and audits."""
    h = key(api, tenant) | {"Idempotency-Key": "rota-1"}
    res = public.post("/v1/schedules", json=body(category="Safety"), headers=h)
    assert res.status_code == 201, res.text
    made = res.json()
    assert made["title"] == "Weekly - Fire Safety - Mon 09:00"
    assert (made["companyId"], made["status"], made["createdByName"]) == (
        CO_A,
        "active",
        "API key: Rota",
    )
    assert [p["timeZone"] for p in made["locations"]] == ["Europe/London", "Asia/Kolkata"]
    assert made["assignees"] == [{"id": PERSON, "name": "Pat Doe"}]
    assert made["upcomingOccurrences"] == 26
    again = public.post("/v1/schedules", json=body(category="Safety"), headers=h)
    assert again.json() == made
    rows = db_rows(tenant, "SELECT id FROM schedules.schedules")
    assert [r["id"] for r in rows] == [made["id"]]
    london = db_rows(
        tenant,
        "SELECT starts_at FROM schedules.occurrences WHERE location_id = %s ORDER BY starts_at",
        (LONDON,),
    )
    assert london[0]["starts_at"] == datetime(2027, 1, 11, 9, 0, tzinfo=UTC)
    [log] = db_rows(tenant, "SELECT action, user_name FROM schedules.activity_log")
    assert (log["action"], log["user_name"]) == ("create", "API key: Rota")


def test_create_refuses_what_cannot_be_scheduled(api, public, tenant, services):
    platform, audits = services
    h = key(api, tenant)

    def code(payload, headers=h) -> tuple[int, str]:
        r = public.post("/v1/schedules", json=payload, headers=headers)
        return r.status_code, r.json()["error"]["code"]

    reader = key(api, tenant, {"feat:schedules": ["schedule:api:read"]})
    assert code(body(), reader) == (403, "forbidden")
    assert platform.calls == []  # refused before any other service is asked
    assert code(body(locationIds=[new_id()])) == (422, "unknown_location")
    assert code(body(locationIds=[LONDON, B_SITE])) == (422, "location_other_company")
    assert code(body(checklistIds=[STOCK])) == (422, "unknown_checklist")
    assert code(body(checklistIds=[new_id()])) == (422, "unknown_checklist")
    assert code(body(assigneeIds=[PERSON, LEAVER])) == (422, "unknown_assignee")
    assert code(body(locationIds=[KOLKATA]), key(api, tenant, locations=[LONDON])) == (
        403,
        "out_of_scope",
    )
    once = {"kind": "once", "start": "2026-12-01"}
    assert code(body(rule=once)) == (422, "no_occurrences")
    assert code(body(responsibleOnly=True))[0] == 422
    audits.down = True
    assert code(body()) == (503, "audits_unavailable")


def test_edit_archive_list_and_occurrences(api, public, tenant, services):
    """FR-011-22, 23."""
    h = key(api, tenant)
    first = public.post("/v1/schedules", json=body(locationIds=[LONDON]), headers=h).json()
    second = public.post("/v1/schedules", json=body(locationIds=[KOLKATA]), headers=h).json()

    edited = public.put(
        f"/v1/schedules/{first['id']}", json=body(locationIds=[LONDON], title="Opening"), headers=h
    )
    assert edited.status_code == 200, edited.text
    assert (edited.json()["title"], edited.json()["upcomingOccurrences"]) == ("Opening", 13)

    page = public.get("/v1/schedules", params={"limit": 1}, headers=h).json()
    rest = public.get("/v1/schedules", params={"cursor": page["nextCursor"]}, headers=h).json()
    assert [s["id"] for s in page["items"] + rest["items"]] == sorted([first["id"], second["id"]])
    london_only = key(api, tenant, locations=[LONDON])
    seen = public.get("/v1/schedules", headers=london_only).json()["items"]
    assert [s["id"] for s in seen] == [first["id"]]
    assert public.get(f"/v1/schedules/{second['id']}", headers=london_only).status_code == 404

    occ = public.get(
        "/v1/occurrences",
        params={"from": "2027-01-10", "to": "2027-01-31", "limit": 2},
        headers=h,
    ).json()
    assert [o["startsAt"] for o in occ["items"]] == [
        "2027-01-11T03:30:00Z",
        "2027-01-11T09:00:00Z",
    ]
    assert occ["items"][1]["title"] == "Opening"
    more = public.get(
        "/v1/occurrences",
        params={"from": "2027-01-10", "to": "2027-01-31", "cursor": occ["nextCursor"]},
        headers=h,
    ).json()
    assert len(more["items"]) == 4
    assert all(o["status"] == "to_do" for o in occ["items"] + more["items"])
    only = public.get(
        "/v1/occurrences",
        params={"from": "2027-01-10", "to": "2027-01-31", "scheduleId": second["id"]},
        headers=h,
    ).json()
    assert {o["locationId"] for o in only["items"]} == {KOLKATA}
    too_long = public.get("/v1/occurrences", params={"to": "2028-06-01"}, headers=h)
    assert too_long.json()["error"]["code"] == "range_too_long"

    archived = public.post(f"/v1/schedules/{second['id']}/archive", headers=h)
    assert archived.status_code == 200, archived.text
    assert (archived.json()["status"], archived.json()["upcomingOccurrences"]) == ("archived", 0)
    again = public.post(f"/v1/schedules/{second['id']}/archive", headers=h)
    assert again.json()["error"]["code"] == "already_archived"
    active = public.get("/v1/schedules", headers=h).json()["items"]
    assert [s["id"] for s in active] == [first["id"]]
    both = public.get("/v1/schedules", params={"status": "all"}, headers=h).json()["items"]
    assert len(both) == 2


def test_another_tenant_sees_nothing(api, public, tenant, services):
    """AC-011-07."""
    made = public.post("/v1/schedules", json=body(), headers=key(api, tenant)).json()
    stranger = key(api, new_id())
    assert public.get("/v1/schedules", headers=stranger).json()["items"] == []
    assert public.get(f"/v1/schedules/{made['id']}", headers=stranger).status_code == 404
    assert public.get("/v1/occurrences", headers=stranger).json()["items"] == []
    archive = public.post(f"/v1/schedules/{made['id']}/archive", headers=stranger)
    assert archive.status_code == 404
    edit = public.put(f"/v1/schedules/{made['id']}", json=body(), headers=stranger)
    assert edit.status_code == 404


def test_a_replay_and_a_reused_key_are_answered_before_ids_are_looked_up(
    api, public, tenant, services
):
    """CodeAnt on #402: the stored answer stands when the services are down, and a reused key
    is 409 even when the new body names an unknown id."""
    platform, audits = services
    h = key(api, tenant) | {"Idempotency-Key": f"replay-{new_id()[:8]}"}
    made = public.post("/v1/schedules", json=body(), headers=h)
    assert made.status_code == 201, made.text
    platform.down = audits.down = True
    platform.calls, audits.calls = [], []
    again = public.post("/v1/schedules", json=body(), headers=h)
    assert (again.status_code, again.json()) == (201, made.json())
    reused = public.post("/v1/schedules", json=body(locationIds=[new_id()]), headers=h)
    assert reused.status_code == 409
    assert reused.json()["error"]["code"] == "idempotency_key_reused"
    assert platform.calls == audits.calls == []


def test_edit_answers_404_403_and_409_before_the_new_ids(api, public, tenant, services):
    """CodeAnt on #402: a missing, out of scope or archived schedule is reported as such, not
    as an unknown id in the new body."""
    platform, _ = services
    h = key(api, tenant)
    unknown = body(locationIds=[new_id()])
    missing = public.put(f"/v1/schedules/{new_id()}", json=unknown, headers=h)
    assert (missing.status_code, missing.json()["error"]["code"]) == (404, "not_found")
    made = public.post("/v1/schedules", json=body(locationIds=[KOLKATA]), headers=h).json()
    london_only = key(api, tenant, locations=[LONDON])
    hidden = public.put(f"/v1/schedules/{made['id']}", json=unknown, headers=london_only)
    assert (hidden.status_code, hidden.json()["error"]["code"]) == (403, "out_of_scope")
    public.post(f"/v1/schedules/{made['id']}/archive", headers=h)
    platform.calls = []
    archived = public.put(f"/v1/schedules/{made['id']}", json=unknown, headers=h)
    assert (archived.status_code, archived.json()["error"]["code"]) == (409, "schedule_archived")
    assert platform.calls == []
