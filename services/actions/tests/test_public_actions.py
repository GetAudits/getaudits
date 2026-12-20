"""Public API v1 actions (feature 011 T8; FR-011-20, 21; AC-011-04, 07)."""

import asyncio

import pytest
from fastapi.testclient import TestClient
from getaudits_actions.public_app import create_actions_public_app
from getaudits_shared.access_grant import (
    GrantCapsule,
    GrantClaims,
    GrantVerifier,
    issue_grant,
    jwks_of,
)
from getaudits_shared.db import make_pool
from getaudits_shared.ids import new_id

from .conftest import NOW, PLATFORM
from .helpers import configuration, rule

KEY_ID = "a" * 32
READ_WRITE = {"feat:actions": ["action:api:read", "action:api:write"]}


@pytest.fixture(scope="module")
def public(migrated_db, api):
    pool = make_pool(conninfo=migrated_db.app_url, min_size=1, max_size=2)
    verifier = GrantVerifier("actions", jwks_fetcher=lambda: jwks_of(api.signer))
    app = create_actions_public_app(
        pool=pool, grant_verifier=verifier, clock=lambda: NOW, platform=PLATFORM
    )
    loop = {"loop_factory": asyncio.SelectorEventLoop}
    with TestClient(app, backend_options=loop, raise_server_exceptions=False) as client:
        yield client


def key(api, tenant: str, grants=READ_WRITE, *, locations=(), companies=()) -> dict:
    claims = GrantClaims(
        sub=KEY_ID,
        tenant_id=tenant,
        user_id=KEY_ID,
        user_name="API key: Helpdesk",
        licence="API",
        service="actions",
        capsules=[
            GrantCapsule(
                policy_id=KEY_ID,
                grants=grants,
                entity_ids=list(companies),
                location_ids=list(locations),
            )
        ],
        actor_kind="api_key",
    )
    return {"X-Access-Grant": issue_grant(api.signer, claims)}


def body(place: dict, **over) -> dict:
    return {"title": "Replace the fire blanket", "locationId": place["location_id"], **over}


def test_raise_is_idempotent_and_follows_the_configuration(api, public, tenant, platform, db_rows):
    """AC-011-04; FR-011-20: the 006 routing, priorities and the raised event apply."""
    place = platform.add_place(tenant, time_zone="Asia/Kolkata")
    person = platform.add_person(tenant, "Bea Brown")
    rule(api, api.as_user(tenant), [{"userId": person, "name": "x"}], default=True)
    h = key(api, tenant) | {"Idempotency-Key": "ticket-4411"}
    payload = body(place, priority="high", externalReference="HD-4411", description="Expired")
    first = public.post("/v1/actions", json=payload, headers=h)
    assert first.status_code == 201, first.text
    again = public.post("/v1/actions", json=payload, headers=h)
    assert (again.status_code, again.json()) == (201, first.json())
    made = first.json()
    assert made["number"] == "ACT-000001"
    assert (made["priority"], made["externalReference"], made["source"]) == (
        "High",
        "HD-4411",
        "ad_hoc",
    )
    assert made["assignees"] == [{"userId": person, "email": None, "name": "Bea Brown"}]
    assert made["raisedByName"] == "API key: Helpdesk"
    rows = db_rows(tenant, "SELECT id FROM actions.actions")
    assert [r["id"] for r in rows] == [made["id"]]
    [event] = db_rows(
        tenant,
        "SELECT data FROM actions.outbox WHERE data->>'kind' = 'action.changed'"
        " AND data->'data'->>'action_id' = %s",
        (made["id"],),
    )
    assert event["data"]["data"]["change"] == "raised"
    changed = public.post("/v1/actions", json=body(place, title="Other"), headers=h)
    assert (changed.status_code, changed.json()["error"]["code"]) == (
        409,
        "idempotency_key_reused",
    )


def test_raise_checks_access_and_the_configuration(api, public, tenant, platform):
    place, other = platform.add_place(tenant), platform.add_place(tenant)
    person = platform.add_person(tenant)
    made = configuration(
        api,
        api.as_user(tenant),
        settings={"assignmentRules": {"allowIndependentActions": True}},
    )
    limited = key(api, tenant, locations=[place["location_id"]])

    def code(payload, headers=limited) -> tuple[int, str]:
        r = public.post("/v1/actions", json=payload, headers=headers)
        return r.status_code, r.json()["error"]["code"]

    reader = key(api, tenant, {"feat:actions": ["action:api:read"]})
    assert code(body(place), reader) == (403, "forbidden")
    assert code(body(other)) == (403, "out_of_scope")
    assert code(body(place, locationId=new_id())) == (422, "unknown_location")
    assert code(body(place, priority="Urgent")) == (422, "unknown_priority")
    assert code(body(place, configurationId=new_id())) == (422, "unknown_configuration")
    assert code(body(place, assignees=[{"userId": new_id()}])) == (422, "unknown_assignee")
    assert code(body(place, unknown=1))[0] == 422
    third = public.post(
        "/v1/actions",
        json=body(
            place,
            configurationId=made["id"],
            assignees=[{"email": "Sam@Example.com"}, {"userId": person}],
        ),
        headers=limited,
    )
    assert third.status_code == 201, third.text
    # Both are added in one transaction, so their order is not part of the contract.
    assert sorted((a["userId"] or "", a["email"] or "") for a in third.json()["assignees"]) == [
        ("", "sam@example.com"),
        (person, ""),
    ]
    assert third.json()["configurationId"] == made["id"]


def test_list_get_and_comment(api, public, tenant, platform):
    """FR-011-21: status, history and comments; the comment shows in the activity log."""
    north, south = platform.add_place(tenant), platform.add_place(tenant)
    configuration(
        api,
        api.as_user(tenant),
        settings={"assignmentRules": {"allowCreatingWithoutAssignee": True}},
    )
    h = key(api, tenant)
    ids = []
    for place, ref in ((north, "A"), (south, "B"), (north, "C")):
        r = public.post("/v1/actions", json=body(place, externalReference=ref), headers=h)
        assert r.status_code == 201, r.text
        ids.append(r.json()["id"])

    page = public.get("/v1/actions", params={"limit": 2}, headers=h).json()
    # The fixed clock gives every action the same raised time, so the id breaks the tie.
    expected = sorted(ids, reverse=True)
    assert [a["id"] for a in page["items"]] == expected[:2]
    rest = public.get("/v1/actions", params={"cursor": page["nextCursor"]}, headers=h).json()
    assert [a["id"] for a in rest["items"]] == expected[2:]
    assert rest["nextCursor"] is None
    only_north = public.get(
        "/v1/actions", params={"locationId": north["location_id"]}, headers=h
    ).json()
    assert sorted(a["id"] for a in only_north["items"]) == sorted([ids[0], ids[2]])
    by_ref = public.get("/v1/actions", params={"externalReference": "B"}, headers=h).json()
    assert [a["id"] for a in by_ref["items"]] == [ids[1]]
    south_key = key(api, tenant, locations=[south["location_id"]])
    assert [a["id"] for a in public.get("/v1/actions", headers=south_key).json()["items"]] == [
        ids[1]
    ]
    assert public.get(f"/v1/actions/{ids[0]}", headers=south_key).status_code == 404
    bad = public.get("/v1/actions", params={"status": "done"}, headers=h)
    assert bad.status_code == 422

    said = public.post(
        f"/v1/actions/{ids[0]}/comments", json={"text": "Supplier booked"}, headers=h
    )
    assert said.status_code == 201, said.text
    assert said.json()["byName"] == "API key: Helpdesk"
    detail = public.get(f"/v1/actions/{ids[0]}", headers=h).json()
    assert detail["status"] == "open"
    assert [e["activity"] for e in detail["history"]] == ["raise"]
    assert [(c["text"], c["byName"]) for c in detail["comments"]] == [
        ("Supplier booked", "API key: Helpdesk")
    ]
    product = api.client.get(
        f"/api/actions/actions/{ids[0]}/activity", headers=api.as_user(tenant)
    ).json()
    assert [a["action"] for a in product["items"]] == ["comment", "raise"]
    empty = public.post(f"/v1/actions/{ids[0]}/comments", json={"text": " "}, headers=h)
    assert empty.status_code == 422
    reader = key(api, tenant, {"feat:actions": ["action:api:read"]})
    refused = public.post(f"/v1/actions/{ids[0]}/comments", json={"text": "x"}, headers=reader)
    assert refused.status_code == 403


def test_another_tenant_sees_nothing(api, public, tenant, platform):
    """AC-011-07."""
    place = platform.add_place(tenant)
    configuration(
        api,
        api.as_user(tenant),
        settings={"assignmentRules": {"allowCreatingWithoutAssignee": True}},
    )
    made = public.post("/v1/actions", json=body(place), headers=key(api, tenant)).json()
    stranger = key(api, new_id())
    assert public.get("/v1/actions", headers=stranger).json()["items"] == []
    assert public.get(f"/v1/actions/{made['id']}", headers=stranger).status_code == 404
    r = public.post(f"/v1/actions/{made['id']}/comments", json={"text": "x"}, headers=stranger)
    assert r.status_code == 404
    # A person's grant is refused by the public app (plan A3).
    assert public.get("/v1/actions", headers=api.as_user(tenant)).status_code == 401
