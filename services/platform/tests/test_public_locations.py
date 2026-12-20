"""Public API v1 locations (feature 011 T4; FR-011-03, 09, 16, 19; AC-011-02, 04, 07).

Each call goes the way the gateway sends it: the authorizer turns the key into a grant, and the
public app gets only the grant.
"""

import asyncio

import pytest
from fastapi.testclient import TestClient
from getaudits_platform.authorizer_app import create_authorizer_app
from getaudits_platform.public_app import create_platform_public_app
from getaudits_shared.access_grant import (
    HEADER,
    GrantCapsule,
    GrantClaims,
    LocalSigner,
    issue_grant,
)
from getaudits_shared.db import make_pool
from psycopg import sql

KEYS = "/api/platform/api-keys"
ARN = "arn:aws:execute-api:eu-west-2:123456789012:abc123/v1/PUT/locations"
LOOP = {"loop_factory": asyncio.SelectorEventLoop}


@pytest.fixture(scope="module")
def signer():
    return LocalSigner.generate()


@pytest.fixture(scope="module")
def authorizer(migrated_db, signer):
    pool = make_pool(conninfo=migrated_db.app_url, min_size=1, max_size=2)
    with TestClient(create_authorizer_app(pool=pool, signer=signer), backend_options=LOOP) as c:
        yield c


@pytest.fixture(scope="module")
def public(migrated_db, signer):
    pool = make_pool(conninfo=migrated_db.app_url, min_size=1, max_size=2)
    app = create_platform_public_app(pool=pool, signer=signer)
    with TestClient(app, backend_options=LOOP, raise_server_exceptions=False) as client:
        yield client


@pytest.fixture(scope="module")
def world(seed_factory):
    return seed_factory()


class Caller:
    def __init__(self, authorizer, public, secret: str) -> None:
        self.authorizer, self.public, self.secret = authorizer, public, secret

    def __call__(self, method: str, path: str, *, headers: dict | None = None, **kwargs):
        event = {
            "type": "REQUEST",
            "methodArn": ARN,
            "path": path.split("?")[0],
            "headers": {"Authorization": f"Bearer {self.secret}"},
        }
        answer = self.authorizer.post("/events", json=event).json()
        assert answer["policyDocument"]["Statement"][0]["Effect"] == "Allow", answer
        grant = {HEADER: answer["context"]["grant"], **(headers or {})}
        return self.public.request(method, path, headers=grant, **kwargs)


@pytest.fixture(scope="module")
def make_key(api, authorizer, public):
    count = iter(range(1000))

    def make(tenant: dict, permissions=("locations:write",), **over) -> Caller:
        body = {"name": f"Sync {next(count)}", "permissions": list(permissions), **over}
        res = api.client.post(KEYS, json=body, headers=api.as_user(tenant, "admin"))
        assert res.status_code == 201, res.text
        return Caller(authorizer, public, res.json()["secret"])

    return make


def _sql(db, tenant_id: str, query: str, params: tuple = ()):
    with db.admin() as conn, conn.transaction():
        conn.execute(sql.SQL("SET LOCAL app.tenant_id = {}").format(sql.Literal(tenant_id)))
        return conn.execute(query, params).fetchall()


def place(tenant: dict, **over) -> dict:
    return {
        "name": "Riverside depot",
        "companyId": tenant["companies"][0],
        "city": "Leeds",
        "timeZone": "Europe/London",
        "tags": ["demo"],
        **over,
    }


def log_rows(db, tenant: dict, location_id: str) -> list[tuple]:
    # The test connection is the superuser, which row-level security does not limit: filter.
    return _sql(
        db,
        tenant["tenant_id"],
        "SELECT action, user_name FROM platform.activity_log"
        " WHERE tenant_id = %s AND entity_id = %s ORDER BY at, id",
        (tenant["tenant_id"], location_id),
    )


def test_put_needs_locations_write_then_creates_keeps_and_updates(migrated_db, world, make_key):
    tenant = world["a"]
    reader = make_key(tenant, ("reporting:read",))
    res = reader("PUT", "/v1/locations/DEPOT-1", json=place(tenant))
    assert (res.status_code, res.json()["error"]["code"]) == (403, "forbidden")

    key = make_key(tenant)
    first = key("PUT", "/v1/locations/DEPOT-1", json=place(tenant))
    assert first.status_code == 201, first.text
    body = first.json()
    assert body["externalId"] == "DEPOT-1"
    assert body["active"] is True
    assert body["code"].startswith(tenant["code"])
    again = key("PUT", "/v1/locations/DEPOT-1", json=place(tenant))
    assert again.status_code == 200
    assert again.json()["updatedAt"] == body["updatedAt"]
    renamed = key("PUT", "/v1/locations/DEPOT-1", json=place(tenant, name="Riverside hub"))
    assert renamed.status_code == 200
    assert renamed.json()["name"] == "Riverside hub"

    rows = log_rows(migrated_db, tenant, body["id"])
    assert [r[0] for r in rows] == ["create", "update"]  # the unchanged put wrote nothing
    assert all(r[1].startswith("API key: Sync") for r in rows)

    got = key("GET", "/v1/locations/DEPOT-1")
    assert got.status_code == 200
    assert got.json()["name"] == "Riverside hub"


def test_company_by_code_and_the_company_checks(migrated_db, world, make_key):
    tenant = world["a"]
    key = make_key(tenant)
    code = _sql(
        migrated_db,
        tenant["tenant_id"],
        "SELECT code FROM platform.companies WHERE id = %s",
        (tenant["companies"][1],),
    )[0][0]
    res = key("PUT", "/v1/locations/BY-CODE", json=place(tenant, companyId=None, companyCode=code))
    assert res.status_code == 201, res.text
    assert res.json()["companyId"] == tenant["companies"][1]

    both = place(tenant, companyCode=code)
    res = key("PUT", "/v1/locations/BOTH", json=both)
    assert (res.status_code, res.json()["error"]["code"]) == (422, "validation_error")
    res = key("PUT", "/v1/locations/NONE", json=place(tenant, companyId="f" * 32))
    assert (res.status_code, res.json()["error"]["code"]) == (422, "unknown_company")
    res = key("PUT", "/v1/locations/TAG", json=place(tenant, tags=["no such tag"]))
    assert res.status_code == 422
    res = key("PUT", "/v1/locations/EXTRA", json=place(tenant, colour="red"))
    assert (res.status_code, res.json()["error"]["code"]) == (422, "validation_error")


def test_active_false_archives(migrated_db, world, make_key):
    tenant = world["a"]
    key = make_key(tenant)
    made = key("PUT", "/v1/locations/OLD-1", json=place(tenant)).json()
    res = key("PUT", "/v1/locations/OLD-1", json=place(tenant, active=False))
    assert res.status_code == 200
    assert res.json()["active"] is False
    assert [r[0] for r in log_rows(migrated_db, tenant, made["id"])] == ["create", "archive"]


def test_external_id_must_fit_a_path_segment(world, make_key):
    key = make_key(world["a"])
    res = key("PUT", "/v1/locations/has space", json=place(world["a"]))
    assert (res.status_code, res.json()["error"]["code"]) == (422, "invalid_external_id")


def test_list_pages_by_cursor_newest_first(world, make_key):
    tenant = world["b"]
    key = make_key(tenant)
    for n in range(3):
        assert key("PUT", f"/v1/locations/PAGE-{n}", json=place(tenant)).status_code == 201
    first = key("GET", "/v1/locations", params={"limit": 2})
    assert first.status_code == 200, first.text
    page = first.json()
    assert [i["externalId"] for i in page["items"]] == ["PAGE-2", "PAGE-1"]
    rest = key("GET", "/v1/locations", params={"limit": 2, "cursor": page["nextCursor"]})
    names = [i["externalId"] for i in rest.json()["items"]]
    assert names[0] == "PAGE-0"
    # The seeded locations follow, made in the product without an external id.
    seen = {i["id"] for i in page["items"]} | {i["id"] for i in rest.json()["items"]}
    assert len(seen) == 4
    archived = key("GET", "/v1/locations", params={"active": "false"})
    assert archived.json()["items"] == []


def test_a_company_limited_key_sees_and_writes_only_its_company(world, make_key):
    tenant = world["b"]
    one, two = tenant["companies"]
    key = make_key(tenant, companyIds=[one])
    assert key("PUT", "/v1/locations/MINE", json=place(tenant, companyId=one)).status_code == 201
    res = key("PUT", "/v1/locations/THEIRS", json=place(tenant, companyId=two))
    assert (res.status_code, res.json()["error"]["code"]) == (403, "out_of_scope")
    listed = key("GET", "/v1/locations", params={"limit": 200}).json()["items"]
    assert listed
    assert {i["companyId"] for i in listed} == {one}


def test_a_key_never_sees_another_tenants_location(world, make_key):
    a_key, b_key = make_key(world["a"]), make_key(world["b"])
    assert a_key("PUT", "/v1/locations/SHARED-ID", json=place(world["a"])).status_code == 201
    res = b_key("GET", "/v1/locations/SHARED-ID")
    assert res.status_code == 404
    listed = b_key("GET", "/v1/locations", params={"limit": 200}).json()["items"]
    assert all(i["externalId"] != "SHARED-ID" for i in listed)
    # The same external id in tenant B is a separate location.
    res = b_key("PUT", "/v1/locations/SHARED-ID", json=place(world["b"]))
    assert res.status_code == 201


def test_batch_reports_each_row_and_repeats_with_the_same_key(migrated_db, world, make_key):
    tenant = world["a"]
    key = make_key(tenant)
    key("PUT", "/v1/locations/B-OLD", json=place(tenant))
    rows = [
        {"externalId": "B-NEW", **place(tenant)},
        {"externalId": "B-OLD", **place(tenant)},
        {"externalId": "B-BAD", **place(tenant, timeZone="Mars/Base")},
        {"externalId": "B-NEW", **place(tenant)},
        {"name": "No id", "companyId": tenant["companies"][0], "timeZone": "UTC"},
    ]
    headers = {"Idempotency-Key": "batch-1"}
    res = key("POST", "/v1/locations/batch", json={"items": rows}, headers=headers)
    assert res.status_code == 200, res.text
    body = res.json()
    assert (body["created"], body["updated"], body["unchanged"], body["failed"]) == (1, 0, 1, 3)
    outcomes = [(i["externalId"], i["outcome"]) for i in body["items"]]
    assert outcomes == [
        ("B-NEW", "created"),
        ("B-OLD", "unchanged"),
        ("B-BAD", "failed"),
        ("B-NEW", "failed"),
        (None, "failed"),
    ]
    assert body["items"][2]["error"]["code"] == "validation_error"
    assert body["items"][3]["error"]["code"] == "duplicate_in_batch"

    again = key("POST", "/v1/locations/batch", json={"items": rows}, headers=headers)
    assert again.json() == body
    count = _sql(
        migrated_db,
        tenant["tenant_id"],
        "SELECT count(*) FROM platform.locations WHERE tenant_id = %s AND external_id = 'B-NEW'",
        (tenant["tenant_id"],),
    )[0][0]
    assert count == 1
    other = key("POST", "/v1/locations/batch", json={"items": rows[:1]}, headers=headers)
    assert (other.status_code, other.json()["error"]["code"]) == (409, "idempotency_key_reused")


def test_batch_takes_at_most_500_rows(world, make_key):
    key = make_key(world["a"])
    rows = [{"externalId": f"X{n}", **place(world["a"])} for n in range(501)]
    res = key("POST", "/v1/locations/batch", json={"items": rows})
    assert (res.status_code, res.json()["error"]["code"]) == (422, "validation_error")


def test_a_product_location_is_linked_once(world, make_key):
    tenant = world["b"]
    key = make_key(tenant)
    seeded = tenant["locations"][1]
    path = f"/v1/locations/{seeded}/external-id"
    res = key("POST", path, json={"externalId": "LINKED-1"})
    assert res.status_code == 200, res.text
    assert res.json()["externalId"] == "LINKED-1"
    assert key("POST", path, json={"externalId": "LINKED-1"}).status_code == 200
    res = key("POST", path, json={"externalId": "LINKED-2"})
    assert (res.status_code, res.json()["error"]["code"]) == (409, "external_id_already_set")
    assert key("GET", "/v1/locations/LINKED-1").json()["id"] == seeded

    key("PUT", "/v1/locations/TAKEN", json=place(tenant))
    other = f"/v1/locations/{tenant['locations'][0]}/external-id"
    res = key("POST", other, json={"externalId": "TAKEN"})
    assert (res.status_code, res.json()["error"]["code"]) == (409, "external_id_taken")
    res = key("POST", f"/v1/locations/{'f' * 32}/external-id", json={"externalId": "X"})
    assert res.status_code == 404


def test_a_person_grant_is_refused(world, public, signer):
    claims = GrantClaims(
        sub="someone",
        tenant_id=world["a"]["tenant_id"],
        user_id="1" * 32,
        user_name="Ada",
        licence="FULL",
        owner=False,
        service="platform",
        capsules=[GrantCapsule(policy_id="p", grants={"feat:locations": ["location:api:write"]})],
    )
    res = public.get("/v1/locations", headers={HEADER: issue_grant(signer, claims)})
    assert (res.status_code, res.json()["error"]["code"]) == (401, "grant_invalid")
