"""Public API conventions (011 T3; FR-011-06 to 10; AC-011-04; plan A7 to A9)."""

import asyncio
from datetime import UTC, datetime, timedelta
from typing import Annotated

import psycopg
import pytest
from fastapi import APIRouter, Depends
from fastapi.testclient import TestClient
from getaudits_shared.access_grant import (
    HEADER,
    GrantCapsule,
    GrantClaims,
    GrantVerifier,
    LocalSigner,
    issue_grant,
    jwks_of,
)
from getaudits_shared.db import make_pool, tenant_transaction
from getaudits_shared.errors import ApiError
from getaudits_shared.ids import new_id
from getaudits_shared.public_api import (
    Cursor,
    CursorPage,
    CursorParams,
    Idempotency,
    KeyGrant,
    PublicInput,
    PublicModel,
    create_public_app,
    decode_cursor,
    encode_cursor,
    idempotency_for,
    idempotency_table_sql,
    request_hash,
    require_action,
    sweep_idempotency,
)

TENANT = "0123456789abcdef0123456789abcdef"
KEY_ID = "a" * 32
FEATURE = "feat:public_api"
READ = "location:api:read"
SCHEMA = "public_api_test"
NOW = datetime(2027, 1, 11, 9, 0, tzinfo=UTC)
LOOP = {"loop_factory": asyncio.SelectorEventLoop}  # psycopg async needs it on Windows


def claims(**over) -> GrantClaims:
    base = {
        "sub": KEY_ID,
        "tenant_id": TENANT,
        "user_id": KEY_ID,
        "user_name": "API key: BI export",
        "licence": "API",
        "owner": False,
        "service": "platform",
        "capsules": [GrantCapsule(policy_id=KEY_ID, grants={FEATURE: [READ]})],
        "actor_kind": "api_key",
    }
    base.update(over)
    return GrantClaims(**base)


@pytest.fixture(scope="module")
def signer() -> LocalSigner:
    return LocalSigner.generate()


def error_of(call) -> ApiError:
    with pytest.raises(ApiError) as caught:
        call()
    return caught.value


# Cursors (plan A8)


def test_a_cursor_round_trips_sort_value_and_id():
    cursor = encode_cursor("2027-01-11T09:00:00+00:00", "b" * 32)
    assert "=" not in cursor
    assert decode_cursor(cursor) == ("2027-01-11T09:00:00+00:00", "b" * 32)


@pytest.mark.parametrize(
    "cursor",
    [
        "not base64 !",
        encode_cursor("x", "y")[:-3],
        "WzFd",  # [1]
        "eyJhIjoxfQ",  # {"a":1}
        "WyIiLCJiIl0",  # ["","b"]
    ],
)
def test_a_cursor_not_made_here_is_refused(cursor):
    err = error_of(lambda: decode_cursor(cursor))
    assert (err.status, err.code) == (400, "invalid_cursor")


class Row(PublicModel):
    row_id: str


def page_of(rows, limit):
    params = CursorParams(limit, None)
    return CursorPage[Row].build(
        rows[: params.fetch], params, lambda r: Row(row_id=r[1]), lambda r: r[0], lambda r: r[1]
    )


def test_a_page_says_where_the_next_one_starts():
    rows = [("3", "c"), ("2", "b"), ("1", "a")]
    page = page_of(rows, 2)
    assert [item.row_id for item in page.items] == ["c", "b"]
    assert decode_cursor(page.next_cursor) == ("2", "b")
    body = page.model_dump(by_alias=True)
    assert body["items"] == [{"rowId": "c"}, {"rowId": "b"}]
    assert "nextCursor" in body


def test_the_last_page_has_no_next_cursor():
    assert page_of([("2", "b"), ("1", "a")], 2).next_cursor is None
    assert page_of([], 2).model_dump(by_alias=True) == {"items": [], "nextCursor": None}


# Request hashing (plan A7)


def test_the_same_json_in_another_order_or_spacing_hashes_the_same():
    a = request_hash("post", "/v1/actions", b'{"title": "Door", "priority": "high"}')
    b = request_hash("POST", "/v1/actions", b'{"priority":"high","title":"Door"}')
    assert a == b


def test_method_path_and_body_each_change_the_hash():
    base = request_hash("POST", "/v1/actions", b'{"a":1}')
    assert base != request_hash("PUT", "/v1/actions", b'{"a":1}')
    assert base != request_hash("POST", "/v1/schedules", b'{"a":1}')
    assert base != request_hash("POST", "/v1/actions", b'{"a":2}')
    assert request_hash("POST", "/v1/x", b"\xff not json") == request_hash(
        "POST", "/v1/x", b"\xff not json"
    )


def test_the_table_sql_takes_only_a_plain_schema_name():
    assert "FORCE ROW LEVEL SECURITY" in idempotency_table_sql("actions")
    with pytest.raises(ValueError):
        idempotency_table_sql("actions; DROP TABLE x")
    with pytest.raises(ValueError):
        idempotency_for("Bad-Name")


# The app (FR-011-06, 07, 10; plan A4, A9)


class NoteIn(PublicInput):
    note_text: str


class NoteOut(PublicModel):
    note_text: str
    key_name: str


def app_with(signer, pool=None):
    router = APIRouter()

    @router.get("/notes")
    def notes(grant: KeyGrant, cursor: Cursor) -> dict:
        require_action(grant, FEATURE, READ)
        return {"limit": cursor.limit, "after": cursor.after}

    @router.post("/notes", response_model=NoteOut, response_model_by_alias=True)
    def create(body: NoteIn, grant: KeyGrant) -> NoteOut:
        return NoteOut(note_text=body.note_text, key_name=grant.user_name)

    idem = idempotency_for(SCHEMA)

    @router.post("/counted", status_code=201)
    async def counted(
        grant: KeyGrant, key: Annotated[Idempotency, Depends(idem)], body: NoteIn
    ) -> dict:
        async with tenant_transaction(pool, grant.tenant_id) as cur:
            stored = await key.begin(cur, NOW)
            if stored is not None:
                return stored.response()
            await cur.execute(
                f"INSERT INTO {SCHEMA}.made (tenant_id, id) VALUES (%s, %s)",  # noqa: S608  (constant)
                (grant.tenant_id, new_id()),
            )
            answer = {"made": body.note_text}
            await key.finish(cur, NOW, 201, answer)
            return answer

    verifier = GrantVerifier("platform", jwks_fetcher=lambda: jwks_of(signer))
    return create_public_app("test", [router], grant_verifier=verifier, pool=pool, extra="x")


def test_routes_sit_under_v1_with_the_error_shape(signer):
    with TestClient(app_with(signer)) as client:
        assert client.app.state.extra == "x"
        res = client.get("/notes")
        assert res.status_code == 404
        res = client.get("/v1/notes")
        assert res.status_code == 401
        assert res.json()["error"]["code"] == "missing_grant"
        assert res.json()["error"]["requestId"]


def test_a_person_grant_is_refused_and_a_key_grant_is_accepted(signer):
    with TestClient(app_with(signer)) as client:
        person = issue_grant(signer, claims(actor_kind="user", sub="user-1"))
        res = client.get("/v1/notes", headers={HEADER: person})
        assert (res.status_code, res.json()["error"]["code"]) == (401, "grant_invalid")
        res = client.get(
            "/v1/notes",
            headers={HEADER: issue_grant(signer, claims())},
            params={"limit": 5, "cursor": encode_cursor("2", "b")},
        )
        assert res.status_code == 200, res.text
        assert res.json() == {"limit": 5, "after": ["2", "b"]}


def test_a_key_without_the_permission_is_forbidden(signer):
    grant = claims(capsules=[GrantCapsule(policy_id=KEY_ID, grants={FEATURE: ["other"]})])
    with TestClient(app_with(signer)) as client:
        res = client.get("/v1/notes", headers={HEADER: issue_grant(signer, grant)})
        assert (res.status_code, res.json()["error"]["code"]) == (403, "forbidden")


@pytest.mark.parametrize(
    ("params", "code"),
    [({"limit": 201}, "validation_error"), ({"limit": 0}, "validation_error")],
)
def test_limit_is_one_to_two_hundred(signer, params, code):
    with TestClient(app_with(signer)) as client:
        res = client.get(
            "/v1/notes", headers={HEADER: issue_grant(signer, claims())}, params=params
        )
        assert (res.status_code, res.json()["error"]["code"]) == (422, code)


def test_a_bad_cursor_answers_400(signer):
    with TestClient(app_with(signer)) as client:
        res = client.get(
            "/v1/notes", headers={HEADER: issue_grant(signer, claims())}, params={"cursor": "zz"}
        )
        assert (res.status_code, res.json()["error"]["code"]) == (400, "invalid_cursor")


def test_bodies_are_camel_case_and_unknown_fields_are_refused(signer):
    with TestClient(app_with(signer)) as client:
        headers = {HEADER: issue_grant(signer, claims())}
        res = client.post("/v1/notes", headers=headers, json={"noteText": "Hello"})
        assert res.json() == {"noteText": "Hello", "keyName": "API key: BI export"}
        res = client.post("/v1/notes", headers=headers, json={"noteText": "Hi", "colour": "red"})
        assert (res.status_code, res.json()["error"]["code"]) == (422, "validation_error")


def test_the_public_app_serves_no_openapi_page(signer):
    app = app_with(signer)
    with TestClient(app) as client:
        assert client.get("/openapi.json").status_code == 404
    assert "/v1/notes" in app.openapi()["paths"]


# Idempotency against the database (FR-011-09, AC-011-04)


@pytest.fixture(scope="module")
def schema(pg_url):
    with psycopg.connect(pg_url, autocommit=True) as conn:
        conn.execute(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE")
        conn.execute(f"CREATE SCHEMA {SCHEMA}")
        conn.execute(idempotency_table_sql(SCHEMA))
        conn.execute(f"CREATE TABLE {SCHEMA}.made (tenant_id char(32), id char(32))")
    yield SCHEMA
    with psycopg.connect(pg_url, autocommit=True) as conn:
        conn.execute(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE")


def made_count(pg_url, tenant):
    with psycopg.connect(pg_url) as conn:
        return conn.execute(
            f"SELECT count(*) FROM {SCHEMA}.made WHERE tenant_id = %s",  # noqa: S608  (constant)
            (tenant,),
        ).fetchone()[0]


def test_the_same_create_twice_makes_one_thing_and_answers_the_same(signer, pg_url, schema):
    tenant = new_id()
    headers = {
        HEADER: issue_grant(signer, claims(tenant_id=tenant)),
        "Idempotency-Key": "order-1",
    }
    with TestClient(app_with(signer, make_pool(conninfo=pg_url)), backend_options=LOOP) as client:
        first = client.post("/v1/counted", headers=headers, json={"noteText": "Door"})
        spaced = {**headers, "content-type": "application/json"}
        again = client.post("/v1/counted", headers=spaced, content=b'{ "noteText":"Door" }')
        assert (first.status_code, again.status_code) == (201, 201)
        assert first.json() == again.json() == {"made": "Door"}
        assert made_count(pg_url, tenant) == 1

        other = client.post("/v1/counted", headers=headers, json={"noteText": "Window"})
        assert (other.status_code, other.json()["error"]["code"]) == (409, "idempotency_key_reused")

        no_key = {HEADER: headers[HEADER]}
        client.post("/v1/counted", headers=no_key, json={"noteText": "Door"})
        client.post("/v1/counted", headers=no_key, json={"noteText": "Door"})
        assert made_count(pg_url, tenant) == 3


@pytest.mark.parametrize("key", ["", "has space", "x" * 256, "caf\u00e9".encode()])
def test_a_malformed_idempotency_key_answers_400(signer, pg_url, schema, key):
    headers = {HEADER: issue_grant(signer, claims()), "Idempotency-Key": key}
    with TestClient(app_with(signer, make_pool(conninfo=pg_url)), backend_options=LOOP) as client:
        res = client.post("/v1/counted", headers=headers, json={"noteText": "Door"})
        assert (res.status_code, res.json()["error"]["code"]) == (400, "invalid_idempotency_key")


def test_a_key_is_free_again_after_24_hours_and_the_sweep_clears_it(pg_url, schema):
    tenant = new_id()
    key = Idempotency(SCHEMA, KEY_ID, "k-1", "1" * 64)

    async def run():
        pool = make_pool(conninfo=pg_url)
        await pool.open()
        try:
            async with tenant_transaction(pool, tenant) as cur:
                assert await key.begin(cur, NOW) is None
                await key.finish(cur, NOW, 201, {"id": "x"})
            later = NOW + timedelta(hours=24)
            async with tenant_transaction(pool, tenant) as cur:
                stored = await key.begin(cur, later - timedelta(seconds=1))
                assert (stored.status, stored.body) == (201, {"id": "x"})
                # Expired: another body is accepted and replaces the record.
                replaced = Idempotency(SCHEMA, KEY_ID, "k-1", "2" * 64)
                assert await replaced.begin(cur, later) is None
                await replaced.finish(cur, later, 200, {"id": "y"})
            async with tenant_transaction(pool, new_id()) as cur:
                # Another tenant never sees this tenant's records.
                assert await replaced.begin(cur, later) is None
            async with tenant_transaction(pool, tenant) as cur:
                assert await sweep_idempotency(cur, SCHEMA, later + timedelta(hours=23)) == 0
                assert await sweep_idempotency(cur, SCHEMA, later + timedelta(hours=24)) == 1
        finally:
            await pool.close()

    asyncio.run(run(), loop_factory=asyncio.SelectorEventLoop)
