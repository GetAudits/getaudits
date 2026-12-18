"""Task T27: the pre token generation Lambda copies the user's tenant into the tokens (plan A2)."""

from lambdas.pre_token.handler import handler

TENANT = "0123456789abcdef0123456789abcdef"


def event(attributes: dict[str, str]) -> dict:
    return {
        "version": "2",
        "triggerSource": "TokenGeneration_Authentication",
        "request": {"userAttributes": attributes},
        "response": {},
    }


def test_tenant_claim_goes_into_access_and_id_tokens() -> None:
    out = handler(event({"sub": "u1", "custom:tenant_id": TENANT}), None)
    details = out["response"]["claimsAndScopeOverrideDetails"]
    assert details["accessTokenGeneration"]["claimsToAddOrOverride"] == {"tenant_id": TENANT}
    assert details["idTokenGeneration"]["claimsToAddOrOverride"] == {"tenant_id": TENANT}


def test_user_without_a_tenant_gets_no_claim() -> None:
    out = handler(event({"sub": "u1"}), None)
    assert out["response"] == {}


def test_malformed_tenant_is_not_copied() -> None:
    out = handler(event({"sub": "u1", "custom:tenant_id": "x'; drop table"}), None)
    assert out["response"] == {}
