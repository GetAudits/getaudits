import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from getaudits_shared.auth import Claims, TokenVerifier, current_claims
from getaudits_shared.errors import ApiError, install_error_handlers
from getaudits_shared.testing import FakeIssuer

TENANT = "0123456789abcdef0123456789abcdef"


@pytest.fixture(scope="module")
def issuer():
    return FakeIssuer()


@pytest.fixture(scope="module")
def verifier(issuer):
    return TokenVerifier(issuer.issuer, issuer.client_id, issuer.jwks_url, jwks_fetcher=issuer.jwks)


def code_of(verifier, token) -> str:
    with pytest.raises(ApiError) as info:
        verifier.verify(token)
    assert info.value.status == 401
    return info.value.code


def test_good_token(verifier, issuer):
    claims = verifier.verify(issuer.mint("user-1", TENANT))
    assert claims == Claims(sub="user-1", tenant_id=TENANT, token_use="access", exp=claims.exp)


def test_dashed_tenant_claim_is_normalised(verifier, issuer):
    token = issuer.mint("u", "01234567-89ab-cdef-0123-456789abcdef")
    assert verifier.verify(token).tenant_id == TENANT


def test_expired_token(verifier, issuer):
    assert code_of(verifier, issuer.mint("u", TENANT, expires_in=-60)) == "token_expired"


def test_wrong_issuer(verifier, issuer):
    other = FakeIssuer(issuer="https://evil.test")
    # same key id, different key and issuer: rejected either way
    assert code_of(verifier, other.mint("u", TENANT)) == "invalid_token"
    assert code_of(verifier, issuer.mint("u", TENANT, iss="https://evil.test")) == "invalid_token"


def test_wrong_client(verifier, issuer):
    assert code_of(verifier, issuer.mint("u", TENANT, client_id="other")) == "invalid_token"


def test_id_token_rejected(verifier, issuer):
    assert code_of(verifier, issuer.mint("u", TENANT, token_use="id")) == "invalid_token"


def test_missing_tenant_claim(verifier, issuer):
    assert code_of(verifier, issuer.mint("u", None)) == "missing_tenant"


def test_bad_tenant_claim(verifier, issuer):
    assert code_of(verifier, issuer.mint("u", "x'; --")) == "invalid_token"


def test_garbage_token(verifier):
    assert code_of(verifier, "not.a.jwt") == "invalid_token"


def test_unsigned_token_rejected(verifier):
    import jwt

    token = jwt.encode({"sub": "u", "tenant_id": TENANT}, key=None, algorithm="none")
    assert code_of(verifier, token) == "invalid_token"


def make_client(verifier) -> TestClient:
    app = FastAPI()
    install_error_handlers(app)
    app.state.token_verifier = verifier

    @app.get("/who")
    def who(claims: Claims = Depends(current_claims)):  # noqa: B008  (FastAPI idiom)
        return {"sub": claims.sub}

    return TestClient(app)


def test_dependency_reads_bearer_header(verifier, issuer):
    client = make_client(verifier)
    ok = client.get("/who", headers={"Authorization": f"Bearer {issuer.mint('u9', TENANT)}"})
    assert ok.status_code == 200
    assert ok.json() == {"sub": "u9"}
    assert client.get("/who").json()["error"]["code"] == "missing_token"
    assert client.get("/who", headers={"Authorization": "Basic abc"}).status_code == 401
