"""Template service: health, the shared error shape, and the token check on routes."""

from fastapi.testclient import TestClient
from getaudits_shared.auth import TokenVerifier
from getaudits_shared.testing.fake_issuer import FakeIssuer
from getaudits_template.app import API_PREFIX, create_app

ISSUER = FakeIssuer()


def client() -> TestClient:
    verifier = TokenVerifier(
        ISSUER.issuer, ISSUER.client_id, ISSUER.jwks_url, jwks_fetcher=ISSUER.jwks
    )
    return TestClient(create_app(token_verifier=verifier))


def test_health_is_200_without_auth():
    r = client().get(f"{API_PREFIX}/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_unknown_route_uses_the_shared_error_shape():
    r = client().get(f"{API_PREFIX}/nope")
    assert r.status_code == 404
    assert set(r.json()["error"]) == {"code", "message", "details", "requestId"}


def test_route_without_a_token_is_401():
    r = client().get(f"{API_PREFIX}/caller")
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "missing_token"


def test_route_with_a_valid_token_sees_the_caller():
    tenant = "a" * 32
    token = ISSUER.mint("user-1", tenant)
    r = client().get(f"{API_PREFIX}/caller", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    assert r.json() == {"sub": "user-1", "tenantId": tenant}


def test_openapi_is_served_under_the_prefix():
    r = client().get(f"{API_PREFIX}/openapi.json")
    assert r.status_code == 200
    assert f"{API_PREFIX}/caller" in r.json()["paths"]
