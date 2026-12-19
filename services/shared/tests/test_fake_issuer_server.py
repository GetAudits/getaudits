"""The fake issuer as an HTTP server for the end to end stack (task T24)."""

import json
import threading
import urllib.error
import urllib.request

import jwt
import pytest
from getaudits_shared.auth import TokenVerifier
from getaudits_shared.testing.fake_issuer import make_server

TENANT = "0" * 31 + "a"


@pytest.fixture
def server():
    srv = make_server(port=0, users={"e2e-a-admin": TENANT}, client_id="e2e-client")
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    yield srv
    srv.shutdown()
    srv.server_close()


def post(url: str, body: dict) -> tuple[int, dict]:
    req = urllib.request.Request(  # noqa: S310 (local test server over http)
        url,
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=5) as res:  # noqa: S310 (local test server)
            return res.status, json.loads(res.read())
    except urllib.error.HTTPError as err:
        return err.code, json.loads(err.read())


def test_issues_a_token_for_a_known_subject_that_the_verifier_accepts(server):
    issuer = server.issuer
    assert issuer.issuer.startswith("http://127.0.0.1:")
    status, body = post(f"{issuer.issuer}/token", {"sub": "e2e-a-admin"})
    assert status == 200
    assert body["token_type"] == "Bearer"
    assert body["expires_in"] == 3600
    claims = jwt.decode(body["access_token"], options={"verify_signature": False})
    assert claims["sub"] == "e2e-a-admin"
    assert claims["tenant_id"] == TENANT
    assert claims["client_id"] == "e2e-client"

    # The platform service checks it against the served JWKS, as in the stack.
    verifier = TokenVerifier(issuer.issuer, "e2e-client", issuer.jwks_url)
    checked = verifier.verify(body["access_token"])
    assert (checked.sub, checked.tenant_id) == ("e2e-a-admin", TENANT)


def test_serves_jwks(server):
    url = server.issuer.jwks_url
    with urllib.request.urlopen(url, timeout=5) as res:  # noqa: S310 (local test server)
        keys = json.loads(res.read())["keys"]
    assert keys[0]["kid"] == server.issuer.kid
    assert keys[0]["alg"] == "RS256"


def test_refuses_unknown_subjects_and_bad_requests(server):
    status, body = post(f"{server.issuer.issuer}/token", {"sub": "nobody"})
    assert (status, body["error"]) == (404, "unknown_subject")
    status, body = post(f"{server.issuer.issuer}/token", {})
    assert (status, body["error"]) == (400, "bad_request")
    with pytest.raises(urllib.error.HTTPError) as err:
        urllib.request.urlopen(f"{server.issuer.issuer}/nope", timeout=5)  # noqa: S310 (local test server)
    assert err.value.code == 404


def test_signs_in_a_subject_invited_after_start(tmp_path):
    """The local stack's fake identity appends invitations; the issuer reads them (002 T17)."""
    invites = tmp_path / "invites.jsonl"
    invites.write_text("", encoding="utf-8")
    srv = make_server(port=0, users={}, client_id="e2e-client", invites=invites)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    try:
        url = f"{srv.issuer.issuer}/token"
        assert post(url, {"sub": "fake-new"})[0] == 404
        line = {
            "event": "invite",
            "email": "n@example.test",
            "sub": "fake-new",
            "tenant_id": TENANT,
        }
        invites.write_text(json.dumps(line) + "\n", encoding="utf-8")
        status, body = post(url, {"sub": "fake-new"})
        assert status == 200
        claims = jwt.decode(body["access_token"], options={"verify_signature": False})
        assert claims["tenant_id"] == TENANT
    finally:
        srv.shutdown()
        srv.server_close()
