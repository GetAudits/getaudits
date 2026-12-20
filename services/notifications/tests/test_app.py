"""Notifications service app (006 T23; AC-006-12; ADR-005): health, errors, token, grants."""

from fastapi.testclient import TestClient
from getaudits_notifications.app import API_PREFIX, create_app
from getaudits_shared.access_grant import (
    GrantCapsule,
    GrantClaims,
    GrantVerifier,
    LocalSigner,
    issue_grant,
    jwks_of,
)
from getaudits_shared.auth import TokenVerifier
from getaudits_shared.testing.fake_issuer import FakeIssuer

ISSUER = FakeIssuer()
SIGNER = LocalSigner.generate()
TENANT = "a" * 32


def client() -> TestClient:
    verifier = TokenVerifier(
        ISSUER.issuer, ISSUER.client_id, ISSUER.jwks_url, jwks_fetcher=ISSUER.jwks
    )
    grants = GrantVerifier("notifications", jwks_fetcher=lambda: jwks_of(SIGNER))
    return TestClient(create_app(token_verifier=verifier, grant_verifier=grants))


def headers(sub: str = "user-1", service: str = "notifications") -> dict[str, str]:
    grant = issue_grant(
        SIGNER,
        GrantClaims(
            sub=sub,
            tenant_id=TENANT,
            user_id="1" * 32,
            user_name="Ada Lovelace",
            licence="FULL",
            service=service,
            capsules=[GrantCapsule(policy_id="p", grants={"feat:notifications_admin": ["x"]})],
        ),
    )
    return {"Authorization": f"Bearer {ISSUER.mint('user-1', TENANT)}", "X-Access-Grant": grant}


def test_health_is_200_without_auth():
    r = client().get(f"{API_PREFIX}/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_unknown_route_uses_the_shared_error_shape():
    r = client().get(f"{API_PREFIX}/nope")
    assert r.status_code == 404
    assert set(r.json()["error"]) == {"code", "message", "details", "requestId"}


def test_route_without_a_token_is_401():
    r = client().get(f"{API_PREFIX}/me")
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "missing_token"


def test_route_without_a_grant_is_401():
    token = ISSUER.mint("user-1", TENANT)
    r = client().get(f"{API_PREFIX}/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "missing_grant"


def test_grant_for_another_service_is_refused():
    r = client().get(f"{API_PREFIX}/me", headers=headers(service="forms"))
    assert r.json()["error"]["code"] == "grant_invalid"


def test_grant_of_another_sign_in_is_refused():
    r = client().get(f"{API_PREFIX}/me", headers=headers(sub="user-2"))
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "grant_mismatch"


def test_me_answers_from_the_grant():
    r = client().get(f"{API_PREFIX}/me", headers=headers())
    assert r.status_code == 200
    assert r.json() == {"userId": "1" * 32, "userName": "Ada Lovelace", "tenantId": TENANT}


def test_openapi_is_served_under_the_prefix():
    r = client().get(f"{API_PREFIX}/openapi.json")
    assert r.status_code == 200
    assert f"{API_PREFIX}/me" in r.json()["paths"]
