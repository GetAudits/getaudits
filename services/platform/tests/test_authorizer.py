"""Public API authorizer (feature 011 T2; FR-011-03, 04; AC-011-05; plan A3, A5, A6)."""

import asyncio

import pytest
from fastapi.testclient import TestClient
from getaudits_platform.api_keys import gateway_key_value
from getaudits_platform.authorizer import grants_for, service_for
from getaudits_platform.authorizer_app import create_authorizer_app
from getaudits_shared.access_grant import GrantVerifier, LocalSigner, jwks_of
from getaudits_shared.db import make_pool
from psycopg import sql

ARN = "arn:aws:execute-api:test-region-1:123456789012:abc123/v1/GET/audits"
KEYS = "/api/platform/api-keys"
# The test connection is the superuser, which row-level security does not limit: select by id.
LAST_USED = "SELECT last_used_at FROM platform.api_keys WHERE id = %s"


@pytest.fixture(scope="module")
def signer():
    return LocalSigner.generate()


@pytest.fixture(scope="module")
def authorizer(migrated_db, signer):
    pool = make_pool(conninfo=migrated_db.app_url, min_size=1, max_size=2)
    app = create_authorizer_app(pool=pool, signer=signer)
    loop = {"loop_factory": asyncio.SelectorEventLoop}
    with TestClient(app, backend_options=loop, raise_server_exceptions=False) as client:
        yield client


@pytest.fixture
def world(seed_factory):
    return seed_factory()


def _key(api, tenant, **over) -> dict:
    body = {"name": "BI export", "permissions": ["reporting:read"], **over}
    res = api.client.post(KEYS, json=body, headers=api.as_user(tenant, "admin"))
    assert res.status_code == 201, res.text
    return res.json()


def _ask(authorizer, secret: str | None, path: str = "/v1/audits") -> dict:
    headers = {} if secret is None else {"Authorization": f"Bearer {secret}"}
    event = {"type": "REQUEST", "methodArn": ARN, "path": path, "headers": headers}
    res = authorizer.post("/events", json=event)
    assert res.status_code == 200, res.text
    return res.json()


def _sql(db, tenant_id: str, query: str, params: tuple = ()):
    with db.admin() as conn, conn.transaction():
        conn.execute(sql.SQL("SET LOCAL app.tenant_id = {}").format(sql.Literal(tenant_id)))
        cur = conn.execute(query, params)
        return cur.fetchall() if cur.description else None


def _effect(answer: dict) -> str:
    return answer["policyDocument"]["Statement"][0]["Effect"]


def test_a_good_key_gets_a_grant_for_the_service_that_owns_the_path(
    api, authorizer, signer, migrated_db, world
):
    a = world["a"]
    made = _key(
        api,
        a,
        permissions=["reporting:read", "locations:write"],
        companyIds=a["companies"][:1],
        locationIds=a["locations"][:1],
    )
    key_id = made["key"]["id"]
    answer = _ask(authorizer, made["secret"])
    assert _effect(answer) == "Allow"
    assert answer["policyDocument"]["Statement"][0]["Resource"] == ARN
    assert answer["principalId"] == key_id
    assert answer["usageIdentifierKey"] == gateway_key_value(key_id)
    assert answer["context"]["tenantId"] == a["tenant_id"]
    verifier = GrantVerifier("audits", jwks_fetcher=lambda: jwks_of(signer))
    grant = verifier.verify_api_key(answer["context"]["grant"])
    assert (grant.sub, grant.user_id, grant.tenant_id) == (key_id, key_id, a["tenant_id"])
    assert grant.user_name == "API key: BI export" and grant.licence == "API"
    capsule = grant.capsules[0]
    assert capsule.grants == {
        "feat:actions": ["action:api:read"],
        "feat:analytics": ["analytics:api:read"],
        "feat:audits": ["audit:api:read"],
        "feat:locations": ["location:api:write"],
    }
    assert capsule.entity_ids == a["companies"][:1]
    assert capsule.location_ids == a["locations"][:1]
    used = _sql(migrated_db, a["tenant_id"], LAST_USED, (key_id,))
    assert used[0][0] is not None
    # A data sync path is the platform's.
    platform = _ask(authorizer, made["secret"], "/v1/locations/ext-1")
    assert GrantVerifier("platform", jwks_fetcher=lambda: jwks_of(signer)).verify_api_key(
        platform["context"]["grant"]
    )


@pytest.mark.parametrize(
    ("secret", "reason"),
    [
        (None, "missing_key"),
        ("", "missing_key"),
        ("not-a-key", "invalid_key"),
        ("ga_0123abcd_" + "x" * 43, "invalid_key"),
    ],
)
def test_missing_or_unknown_keys_are_denied(authorizer, secret, reason):
    answer = _ask(authorizer, secret)
    assert _effect(answer) == "Deny" and answer["context"] == {"reason": reason}
    assert "usageIdentifierKey" not in answer


def test_a_wrong_secret_with_a_real_prefix_is_denied(api, authorizer, world):
    secret = _key(api, world["a"])["secret"]
    forged = secret[:12] + ("A" if secret[12] != "A" else "B") + secret[13:]
    assert _ask(authorizer, forged)["context"] == {"reason": "invalid_key"}


def test_a_revoked_key_is_denied_at_once(api, authorizer, world):
    """AC-011-05."""
    a = world["a"]
    made = _key(api, a)
    assert _effect(_ask(authorizer, made["secret"])) == "Allow"
    api.client.post(f"{KEYS}/{made['key']['id']}/revoke", headers=api.as_user(a, "admin"))
    assert _ask(authorizer, made["secret"])["context"] == {"reason": "key_revoked"}


def test_after_rotation_the_old_secret_works_for_24_hours_then_fails(
    api, authorizer, migrated_db, world
):
    """AC-011-05."""
    a = world["a"]
    old = _key(api, a)
    key_id = old["key"]["id"]
    res = api.client.post(f"{KEYS}/{key_id}/rotate", headers=api.as_user(a, "admin"))
    new = res.json()["secret"]
    assert _effect(_ask(authorizer, new)) == "Allow"
    assert _effect(_ask(authorizer, old["secret"])) == "Allow"
    _sql(
        migrated_db,
        a["tenant_id"],
        "UPDATE platform.api_keys SET previous_until = now() - interval '1 second' WHERE id = %s",
        (key_id,),
    )
    assert _ask(authorizer, old["secret"])["context"] == {"reason": "invalid_key"}
    assert _effect(_ask(authorizer, new)) == "Allow"


def test_an_expired_key_is_denied(api, authorizer, migrated_db, world):
    a = world["a"]
    made = _key(api, a)
    _sql(
        migrated_db,
        a["tenant_id"],
        "UPDATE platform.api_keys SET expires_at = now() - interval '1 second' WHERE id = %s",
        (made["key"]["id"],),
    )
    assert _ask(authorizer, made["secret"])["context"] == {"reason": "key_expired"}


def test_a_key_of_an_archived_tenant_is_denied(api, authorizer, migrated_db, world):
    b = world["b"]
    made = _key(api, b)
    _sql(
        migrated_db,
        b["tenant_id"],
        "UPDATE platform.tenants SET status = 2 WHERE id = %s",
        (b["tenant_id"],),
    )
    assert _ask(authorizer, made["secret"])["context"] == {"reason": "tenant_inactive"}


def test_a_path_no_service_owns_is_denied(api, authorizer, world):
    made = _key(api, world["a"])
    assert _ask(authorizer, made["secret"], "/v1/nothing")["context"] == {"reason": "unknown_path"}


def test_last_use_is_written_at_most_once_a_minute(api, authorizer, migrated_db, world):
    a = world["a"]
    made = _key(api, a)
    key = (made["key"]["id"],)
    _ask(authorizer, made["secret"])
    first = _sql(migrated_db, a["tenant_id"], LAST_USED, key)
    _ask(authorizer, made["secret"])
    again = _sql(migrated_db, a["tenant_id"], LAST_USED, key)
    assert first[0][0] is not None and first == again


def test_paths_map_to_their_services():
    assert service_for("/v1/reporting/actions") == "analytics"
    assert service_for("/v1/audits/abc") == "audits"
    assert service_for("/v1/auditsx") is None
    assert service_for("/v1/occurrences") == "schedules"
    assert service_for("/v1/users/batch") == "platform"
    assert service_for("/api/platform/me") is None


def test_permissions_become_feature_actions():
    assert grants_for(["actions:read", "actions:write"]) == {
        "feat:actions": ["action:api:read", "action:api:write"]
    }
    assert grants_for([]) == {}


# 013 T6: API Gateway calls the authorizer with TOKEN events (the Lambda Web Adapter forwards a
# REQUEST event as an HTTP request instead of to /events): the token and the methodArn only.
def _token_arn(path: str) -> str:
    return f"arn:aws:execute-api:test-region-1:123456789012:abc123/api/GET{path}"


def _ask_token(authorizer, token: str, path: str) -> dict:
    event = {"type": "TOKEN", "authorizationToken": token, "methodArn": _token_arn(path)}
    res = authorizer.post("/events", json=event)
    assert res.status_code == 200, res.text
    return res.json()


def test_a_token_event_finds_the_service_from_the_method_arn(api, authorizer, signer, world):
    made = _key(api, world["a"], permissions=["reporting:read", "locations:write"])
    audits = _ask_token(authorizer, f"Bearer {made['secret']}", "/v1/audits")
    assert _effect(audits) == "Allow"
    assert audits["policyDocument"]["Statement"][0]["Resource"] == _token_arn("/v1/audits")
    assert GrantVerifier("audits", jwks_fetcher=lambda: jwks_of(signer)).verify_api_key(
        audits["context"]["grant"]
    )
    platform = _ask_token(authorizer, f"Bearer {made['secret']}", "/v1/locations/ext-1")
    assert GrantVerifier("platform", jwks_fetcher=lambda: jwks_of(signer)).verify_api_key(
        platform["context"]["grant"]
    )


@pytest.mark.parametrize(
    ("token", "path", "reason"),
    [
        ("", "/v1/audits", "missing_key"),
        ("Basic abc", "/v1/audits", "missing_key"),
        ("Bearer not-a-key", "/v1/audits", "invalid_key"),
    ],
)
def test_a_token_event_without_a_good_key_is_denied(authorizer, token, path, reason):
    answer = _ask_token(authorizer, token, path)
    assert _effect(answer) == "Deny"
    assert answer["context"]["reason"] == reason


def test_the_path_comes_from_the_method_arn_when_the_event_has_none():
    from getaudits_platform.authorizer import _path

    assert _path({"methodArn": _token_arn("/v1/reporting/summary")}) == "/v1/reporting/summary"
    assert _path({"methodArn": "arn:aws:execute-api:r:1:api/stage/GET"}) == ""
    assert _path({"path": "/v1/audits", "methodArn": _token_arn("/v1/x")}) == "/v1/audits"
    assert _path({}) == ""
