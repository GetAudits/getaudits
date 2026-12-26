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
    assert lines[0].pop("writer")  # which process wrote it (033 T3)
    assert lines == [
        {"event": "invite", "email": "p@example.test", "sub": sub, "tenant_id": TENANT}
    ]


def test_two_fakes_with_one_log_share_accounts_and_passwords(tmp_path):
    """033 T3: the internal app makes the account, the API signs the person in."""
    log = tmp_path / "accounts.jsonl"
    internal, api = FakeIdentity(log_path=log), FakeIdentity(log_path=log)
    assert api.account_tenant(email="new@example.test") is None
    internal.create(
        email="new@example.test",
        first_name="New",
        last_name="Person",
        tenant_id="t" * 32,
        password="Orchard-Lamp-42",
    )
    assert api.account_tenant(email="new@example.test") == "t" * 32
    tokens = api.sign_in_with_password(
        email="new@example.test", password="Orchard-Lamp-42", client_id="c"
    )
    assert tokens.refresh_token
    log.write_text("", encoding="utf-8")  # a fresh stack
    internal.invite(email="b@example.test", first_name="B", last_name="B", tenant_id="u" * 32)
    assert api.account_tenant(email="b@example.test") == "u" * 32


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
    stub.add_client_error("admin_disable_user", service_error_code="InternalErrorException")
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


def _user(tenant_id: str) -> dict:
    return {
        "Username": "p@example.test",
        "UserAttributes": [
            {"Name": "sub", "Value": "sub-1"},
            {"Name": "custom:tenant_id", "Value": tenant_id},
        ],
    }


def _create(ident, tenant_id=TENANT):
    return ident.create(
        email="p@example.test",
        first_name="P",
        last_name="Q",
        tenant_id=tenant_id,
        password="Harbour-lamp-42",
    )


def test_an_account_with_a_chosen_password_sends_no_email(cognito):
    """033 FR-033-16: no temporary password is ever sent."""
    ident, stub = cognito
    asked = {"UserPoolId": POOL, "Username": "p@example.test"}
    stub.add_client_error("admin_get_user", "UserNotFoundException", expected_params=asked)
    stub.add_response(
        "admin_create_user",
        {"User": {"Attributes": [{"Name": "sub", "Value": "sub-1"}]}},
        {
            **asked,
            "UserAttributes": [
                {"Name": "email", "Value": "p@example.test"},
                {"Name": "email_verified", "Value": "true"},
                {"Name": "given_name", "Value": "P"},
                {"Name": "family_name", "Value": "Q"},
                {"Name": "custom:tenant_id", "Value": TENANT},
            ],
            "MessageAction": "SUPPRESS",
        },
    )
    stub.add_response(
        "admin_set_user_password", {}, {**asked, "Password": "Harbour-lamp-42", "Permanent": True}
    )
    assert _create(ident) == "sub-1"


def test_an_account_left_by_a_failure_is_taken_up_but_never_another_organisations(cognito):
    ident, stub = cognito
    stub.add_response("admin_get_user", _user(TENANT))
    stub.add_response("admin_set_user_password", {})
    assert _create(ident) == "sub-1"
    stub.add_response("admin_get_user", _user("b" * 32))
    with pytest.raises(IdentityError) as err:
        _create(ident)
    assert err.value.code == "identity_exists"
