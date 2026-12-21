"""003 T1 (FR-003-42, plan ADR-005, A2 to A5): access grants for module services."""

import base64
import json
import time

import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from getaudits_shared.access_grant import (
    ChecklistScope,
    GrantCapsule,
    GrantClaims,
    GrantVerifier,
    KmsSigner,
    LocalSigner,
    checklist_scope,
    current_grant,
    grants_action,
    issue_grant,
    jwks_of,
)
from getaudits_shared.auth import Claims, TokenVerifier
from getaudits_shared.errors import ApiError, install_error_handlers
from getaudits_shared.testing import FakeIssuer

TENANT = "0123456789abcdef0123456789abcdef"
OTHER_TENANT = "fedcba9876543210fedcba9876543210"
VIEW = "checklist:portal:view"
EDIT = "checklist:portal:edit"
A = "a" * 32
B = "b" * 32


def grant_claims(**over) -> GrantClaims:
    base = {
        "sub": "user-1",
        "tenant_id": TENANT,
        "user_id": "1" * 32,
        "user_name": "Ada Lovelace",
        "licence": "FULL",
        "owner": False,
        "service": "forms",
        "capsules": [GrantCapsule(policy_id="p1", grants={"feat:checklists": [VIEW]})],
    }
    base.update(over)
    return GrantClaims(**base)


def token_claims(sub: str = "user-1", tenant: str = TENANT) -> Claims:
    return Claims(sub=sub, tenant_id=tenant, token_use="access", exp=int(time.time()) + 300)


@pytest.fixture(scope="module")
def signer() -> LocalSigner:
    return LocalSigner.generate()


@pytest.fixture(scope="module")
def verifier(signer) -> GrantVerifier:
    return GrantVerifier("forms", jwks_fetcher=lambda: jwks_of(signer))


def error_of(fn) -> ApiError:
    with pytest.raises(ApiError) as info:
        fn()
    return info.value


def test_round_trip(signer, verifier):
    token = issue_grant(signer, grant_claims())
    got = verifier.verify(token, token_claims())
    assert got.user_name == "Ada Lovelace"
    assert got.capsules[0].grants == {"feat:checklists": [VIEW]}


def test_header_names_the_key(signer):
    header = json.loads(
        base64.urlsafe_b64decode(issue_grant(signer, grant_claims()).split(".")[0] + "==")
    )
    assert header == {"alg": "ES256", "typ": "JWT", "kid": signer.kid}


def test_expired_grant(signer, verifier):
    token = issue_grant(signer, grant_claims(), now=int(time.time()) - 600)
    err = error_of(lambda: verifier.verify(token, token_claims()))
    assert (err.status, err.code) == (401, "grant_expired")


def test_other_service_is_refused(signer):
    token = issue_grant(signer, grant_claims(service="audits"))
    err = error_of(
        lambda: GrantVerifier("forms", jwks_fetcher=lambda: jwks_of(signer)).verify(
            token, token_claims()
        )
    )
    assert (err.status, err.code) == (401, "grant_invalid")


def test_foreign_key_is_refused(signer, verifier):
    token = issue_grant(LocalSigner.generate(), grant_claims())
    err = error_of(lambda: verifier.verify(token, token_claims()))
    assert (err.status, err.code) == (401, "grant_invalid")


def test_tampered_grant_is_refused(signer, verifier):
    head, body, sig = issue_grant(signer, grant_claims()).split(".")
    payload = json.loads(base64.urlsafe_b64decode(body + "=="))
    payload["own"] = True
    forged = base64.urlsafe_b64encode(json.dumps(payload).encode()).rstrip(b"=").decode()
    err = error_of(lambda: verifier.verify(f"{head}.{forged}.{sig}", token_claims()))
    assert err.code == "grant_invalid"


@pytest.mark.parametrize(
    "claims", [token_claims(sub="someone-else"), token_claims(tenant=OTHER_TENANT)]
)
def test_grant_must_match_the_token(signer, verifier, claims):
    err = error_of(lambda: verifier.verify(issue_grant(signer, grant_claims()), claims))
    assert (err.status, err.code) == (403, "grant_mismatch")


def test_pem_round_trip(tmp_path, signer):
    path = tmp_path / "grant.pem"
    LocalSigner.write_new_key(path)
    loaded = LocalSigner.from_pem_file(path)
    assert loaded.kid == LocalSigner.from_pem_file(path).kid
    assert loaded.kid != signer.kid


class FakeKms:
    """Stands in for the boto3 KMS client: signs with a local key, answers DER like KMS."""

    def __init__(self) -> None:
        self.key = ec.generate_private_key(ec.SECP256R1())
        self.calls: list[dict] = []

    def sign(self, **params):
        self.calls.append(params)
        der = self.key.sign(params["Message"], ec.ECDSA(hashes.SHA256()))
        return {"Signature": der, "SigningAlgorithm": params["SigningAlgorithm"]}

    def get_public_key(self, **params):
        der = self.key.public_key().public_bytes(
            serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
        )
        return {"PublicKey": der, "KeySpec": "ECC_NIST_P256"}


def test_kms_signer_converts_der_signatures():
    kms = FakeKms()
    signer = KmsSigner(kms, "alias/grants")
    token = issue_grant(signer, grant_claims())
    assert len(base64.urlsafe_b64decode(token.split(".")[2] + "==")) == 64
    assert kms.calls[0]["KeyId"] == "alias/grants"
    assert kms.calls[0]["SigningAlgorithm"] == "ECDSA_SHA_256"
    assert kms.calls[0]["MessageType"] == "RAW"
    got = GrantVerifier("forms", jwks_fetcher=lambda: jwks_of(signer)).verify(token, token_claims())
    assert got.sub == "user-1"


def test_grants_action_is_a_union():
    g = grant_claims(
        capsules=[
            GrantCapsule(policy_id="p1", grants={"feat:checklists": [VIEW]}),
            GrantCapsule(policy_id="p2", grants={"feat:checklists": [VIEW, EDIT]}),
        ]
    )
    assert grants_action(g, "feat:checklists", EDIT)
    assert not grants_action(g, "feat:checklists", "checklist:portal:archive")
    assert not grants_action(g, "feat:tags", VIEW)


D1, D2, T1 = "d" * 32, "e" * 32, "f" * 32


def test_checklist_scope_unions_ids_departments_and_tags():
    """002 plan A18: a capsule limits checklists by id, department or tag; capsules add up."""
    by_dept = GrantCapsule(policy_id="p1", grants={"feat:checklists": [VIEW]}, department_ids=[D1])
    by_tag = GrantCapsule(
        policy_id="p2",
        grants={"feat:checklists": [VIEW, EDIT]},
        checklist_ids=[A],
        checklist_tag_ids=[T1],
    )
    scope = checklist_scope(grant_claims(capsules=[by_dept, by_tag]), "feat:checklists", VIEW)
    assert scope == ChecklistScope(frozenset({A}), frozenset({D1}), frozenset({T1}))
    assert scope.covers(A, [], [])
    assert scope.covers(B, [D2, D1], [])
    assert scope.covers(B, [], [T1])
    assert not scope.covers(B, [D2], ["0" * 32])
    edit = checklist_scope(grant_claims(capsules=[by_dept, by_tag]), "feat:checklists", EDIT)
    assert not edit.covers(B, [D1], [])
    everything = GrantCapsule(policy_id="p3", grants={"feat:checklists": [VIEW]})
    assert (
        checklist_scope(grant_claims(capsules=[by_dept, everything]), "feat:checklists", VIEW)
        is None
    )
    assert checklist_scope(grant_claims(capsules=[]), "feat:checklists", VIEW) == ChecklistScope()


def test_checklist_scope_survives_the_round_trip(signer, verifier):
    capsule = GrantCapsule(
        policy_id="p1",
        grants={"feat:checklists": [VIEW]},
        department_ids=[D1],
        checklist_tag_ids=[T1],
    )
    token = issue_grant(signer, grant_claims(capsules=[capsule]))
    got = verifier.verify(token, token_claims())
    assert got.capsules[0].department_ids == [D1]
    assert got.capsules[0].checklist_tag_ids == [T1]


E1, E2, L1, L2 = "1" * 32, "2" * 32, "3" * 32, "4" * 32


def test_location_scope_survives_the_round_trip(signer, verifier):
    """004 plan A7: capsules carry company (e) and location (l) scope for schedules."""
    capsule = GrantCapsule(
        policy_id="p1",
        grants={"feat:schedules": ["schedule:portal:view"]},
        entity_ids=[E1],
        location_ids=[L1],
    )
    token = issue_grant(signer, grant_claims(service="forms", capsules=[capsule]))
    payload = json.loads(base64.urlsafe_b64decode(token.split(".")[1] + "=="))
    assert payload["caps"][0]["e"] == [E1]
    assert payload["caps"][0]["l"] == [L1]
    got = verifier.verify(token, token_claims())
    assert got.capsules[0].entity_ids == [E1]
    assert got.capsules[0].location_ids == [L1]


def test_empty_location_scope_is_left_out(signer):
    token = issue_grant(signer, grant_claims())
    payload = json.loads(base64.urlsafe_b64decode(token.split(".")[1] + "=="))
    assert "e" not in payload["caps"][0]
    assert "l" not in payload["caps"][0]


def test_capsule_covers_location():
    """Empty lists mean no restriction (plan A6); both parts must hold when both are set."""
    open_capsule = GrantCapsule(policy_id="p1")
    assert open_capsule.covers_location(E1, L1)
    by_company = GrantCapsule(policy_id="p1", entity_ids=[E1])
    assert by_company.covers_location(E1, L2)
    assert not by_company.covers_location(E2, L1)
    by_location = GrantCapsule(policy_id="p1", location_ids=[L1])
    assert by_location.covers_location(E2, L1)
    assert not by_location.covers_location(E1, L2)
    both = GrantCapsule(policy_id="p1", entity_ids=[E1], location_ids=[L1])
    assert both.covers_location(E1, L1)
    assert not both.covers_location(E1, L2)
    assert not both.covers_location(E2, L1)


def test_dependency_reads_the_header(signer):
    issuer = FakeIssuer()
    app = FastAPI()
    install_error_handlers(app)
    app.state.token_verifier = TokenVerifier(
        issuer.issuer, issuer.client_id, issuer.jwks_url, jwks_fetcher=issuer.jwks
    )
    app.state.grant_verifier = GrantVerifier("forms", jwks_fetcher=lambda: jwks_of(signer))

    @app.get("/who")
    def who(grant: GrantClaims = Depends(current_grant)) -> dict:  # noqa: B008
        return {"name": grant.user_name}

    client = TestClient(app)
    auth = {"Authorization": f"Bearer {issuer.mint('user-1', TENANT)}"}
    assert client.get("/who", headers=auth).json()["error"]["code"] == "missing_grant"
    res = client.get(
        "/who", headers={**auth, "X-Access-Grant": issue_grant(signer, grant_claims())}
    )
    assert res.json() == {"name": "Ada Lovelace"}


# Public API keys (011 T2; plan A3): a key's grant names its actor kind, is checked without a
# sign-in token, and is never accepted where a person's grant is expected.


def key_claims(**over) -> GrantClaims:
    return grant_claims(
        sub=A,
        user_id=A,
        user_name="API key: BI export",
        licence="API",
        actor_kind="api_key",
        **over,
    )


def test_a_person_grant_has_no_actor_kind_on_the_wire(signer):
    body = issue_grant(signer, grant_claims()).split(".")[1]
    payload = json.loads(base64.urlsafe_b64decode(body + "=="))
    assert "ak" not in payload


def test_a_key_grant_round_trips_without_a_sign_in(signer, verifier):
    got = verifier.verify_api_key(issue_grant(signer, key_claims()))
    assert got.actor_kind == "api_key"
    assert (got.sub, got.tenant_id, got.user_name) == (A, TENANT, "API key: BI export")


def test_a_person_grant_is_refused_as_a_key_grant(signer, verifier):
    err = error_of(lambda: verifier.verify_api_key(issue_grant(signer, grant_claims())))
    assert (err.status, err.code) == (401, "grant_invalid")


def test_a_key_grant_is_refused_where_a_person_is_expected(signer, verifier):
    token = issue_grant(signer, key_claims())
    err = error_of(lambda: verifier.verify(token, token_claims(sub=A)))
    assert (err.status, err.code) == (403, "grant_mismatch")


def test_a_key_grant_checks_expiry_and_audience(signer, verifier):
    old = issue_grant(signer, key_claims(), now=int(time.time()) - 600)
    assert error_of(lambda: verifier.verify_api_key(old)).code == "grant_expired"
    other = issue_grant(signer, key_claims(service="audits"))
    assert error_of(lambda: verifier.verify_api_key(other)).code == "grant_invalid"


# 010 T7 (research R10): a grant forwarded to another service's internal function.


def test_a_forwarded_grant_is_checked_for_its_tenant(signer, verifier):
    token = issue_grant(signer, grant_claims())
    assert verifier.verify_forwarded(token, TENANT).user_id == "1" * 32
    err = error_of(lambda: verifier.verify_forwarded(token, OTHER_TENANT))
    assert (err.status, err.code) == (403, "grant_mismatch")


def test_a_forwarded_grant_must_be_a_persons(signer, verifier):
    key = issue_grant(signer, grant_claims(actor_kind="api_key"))
    assert error_of(lambda: verifier.verify_forwarded(key, TENANT)).code == "grant_mismatch"
    other = issue_grant(signer, grant_claims(service="audits"))
    assert error_of(lambda: verifier.verify_forwarded(other, TENANT)).code == "grant_invalid"
    old = issue_grant(signer, grant_claims(), now=int(time.time()) - 600)
    assert error_of(lambda: verifier.verify_forwarded(old, TENANT)).code == "grant_expired"
