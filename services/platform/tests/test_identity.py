"""Identity provider (feature 002 T2, plan A11): fake for local runs and tests, Cognito through
boto3. Cognito calls are checked with botocore's Stubber, so no request leaves the machine."""

import json

import boto3
import pytest
from botocore.stub import Stubber
from getaudits_platform.identity import CognitoIdentity, FakeIdentity, IdentityError

POOL = "pool-id-test"
TENANT = "a" * 32


def test_fake_invite_returns_a_subject_and_records_the_invitation(tmp_path):
    log = tmp_path / "invites.jsonl"
    ident = FakeIdentity(log_path=log)
    sub = ident.invite(email="p@example.test", first_name="P", last_name="Q", tenant_id=TENANT)
    assert sub
    assert ident.users["p@example.test"] == {"sub": sub, "enabled": True, "tenant_id": TENANT}
    lines = [json.loads(x) for x in log.read_text(encoding="utf-8").splitlines()]
    assert lines == [
        {"event": "invite", "email": "p@example.test", "sub": sub, "tenant_id": TENANT}
    ]


def test_fake_refuses_a_second_invite_for_the_same_email():
    ident = FakeIdentity()
    ident.invite(email="p@example.test", first_name="P", last_name="", tenant_id=TENANT)
    with pytest.raises(IdentityError) as err:
        ident.invite(email="p@example.test", first_name="P", last_name="", tenant_id=TENANT)
    assert err.value.code == "identity_exists"


def test_fake_disable_enable_and_resend():
    ident = FakeIdentity()
    ident.invite(email="p@example.test", first_name="P", last_name="", tenant_id=TENANT)
    ident.disable(email="p@example.test")
    assert ident.users["p@example.test"]["enabled"] is False
    ident.enable(email="p@example.test")
    assert ident.users["p@example.test"]["enabled"] is True
    ident.resend(email="p@example.test")
    with pytest.raises(IdentityError) as err:
        ident.resend(email="nobody@example.test")
    assert err.value.code == "identity_not_found"


@pytest.fixture
def cognito():
    client = boto3.client(
        "cognito-idp",
        region_name="test-region-1",  # made up: tests never name a real region
        aws_access_key_id="test",
        aws_secret_access_key="test",
    )
    with Stubber(client) as stub:
        yield CognitoIdentity(client, POOL), stub
        stub.assert_no_pending_responses()


def test_cognito_invite_sends_the_invitation_and_returns_the_sub(cognito):
    ident, stub = cognito
    stub.add_response(
        "admin_create_user",
        {"User": {"Username": "p@example.test", "Attributes": [{"Name": "sub", "Value": "s-1"}]}},
        {
            "UserPoolId": POOL,
            "Username": "p@example.test",
            "UserAttributes": [
                {"Name": "email", "Value": "p@example.test"},
                {"Name": "email_verified", "Value": "true"},
                {"Name": "given_name", "Value": "P"},
                {"Name": "family_name", "Value": "Q"},
                {"Name": "custom:tenant_id", "Value": TENANT},
            ],
            "DesiredDeliveryMediums": ["EMAIL"],
        },
    )
    assert ident.invite(
        email="p@example.test", first_name="P", last_name="Q", tenant_id=TENANT
    ) == ("s-1")


def test_cognito_existing_user_maps_to_identity_exists(cognito):
    ident, stub = cognito
    stub.add_client_error("admin_create_user", service_error_code="UsernameExistsException")
    with pytest.raises(IdentityError) as err:
        ident.invite(email="p@example.test", first_name="P", last_name="", tenant_id=TENANT)
    assert err.value.code == "identity_exists"


def test_cognito_other_errors_map_to_identity_unavailable(cognito):
    ident, stub = cognito
    stub.add_client_error("admin_disable_user", service_error_code="TooManyRequestsException")
    with pytest.raises(IdentityError) as err:
        ident.disable(email="p@example.test")
    assert err.value.code == "identity_unavailable"


def test_cognito_resend_disable_enable_call_the_admin_operations(cognito):
    ident, stub = cognito
    stub.add_response(
        "admin_create_user",
        {"User": {"Username": "p@example.test"}},
        {"UserPoolId": POOL, "Username": "p@example.test", "MessageAction": "RESEND"},
    )
    stub.add_response("admin_disable_user", {}, {"UserPoolId": POOL, "Username": "p@example.test"})
    stub.add_response("admin_enable_user", {}, {"UserPoolId": POOL, "Username": "p@example.test"})
    ident.resend(email="p@example.test")
    ident.disable(email="p@example.test")
    ident.enable(email="p@example.test")
