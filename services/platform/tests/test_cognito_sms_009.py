"""009 T29 (plan A17; research R14): the Cognito calls for a code sign-in and a password change,
and the SNS message with the DLT ids. Stub clients, no AWS."""

from typing import Any

import pytest
from botocore.exceptions import ClientError
from getaudits_platform.identity import CognitoIdentity, IdentityError
from getaudits_platform.sms import SmsError, SnsSms


class Stub:
    def __init__(self, **answers: Any) -> None:
        self.answers = answers
        self.calls: list[tuple[str, dict[str, Any]]] = []

    def __getattr__(self, name: str):
        def call(**params: Any) -> Any:
            self.calls.append((name, params))
            answer = self.answers.get(name, {})
            if isinstance(answer, Exception):
                raise answer
            return answer

        return call


def refused(code: str) -> ClientError:
    return ClientError({"Error": {"Code": code, "Message": "no"}}, "op")


def test_a_code_sign_in_answers_the_custom_challenge_with_the_proof():
    stub = Stub(
        admin_initiate_auth={"ChallengeName": "CUSTOM_CHALLENGE", "Session": "s1"},
        admin_respond_to_auth_challenge={
            "AuthenticationResult": {
                "IdToken": "id",
                "AccessToken": "access",
                "RefreshToken": "refresh",
                "ExpiresIn": 3600,
            }
        },
    )
    tokens = CognitoIdentity(stub, "pool").sign_in_with_proof(
        email="ana@example.com", subject="sub", proof="f" * 32, client_id="client"
    )
    assert (tokens.access_token, tokens.refresh_token, tokens.expires_in) == (
        "access",
        "refresh",
        3600,
    )
    (start, started), (respond, answered) = stub.calls
    assert start == "admin_initiate_auth"
    assert started["AuthFlow"] == "CUSTOM_AUTH"
    assert started["ClientMetadata"] == {"flow": "mobile"}
    assert started["UserPoolId"] == "pool"
    assert respond == "admin_respond_to_auth_challenge"
    assert answered["Session"] == "s1"
    assert answered["ChallengeResponses"] == {"USERNAME": "ana@example.com", "ANSWER": "f" * 32}


def test_a_refused_proof_or_password_maps_to_identity_refused():
    stub = Stub(
        admin_initiate_auth={"ChallengeName": "CUSTOM_CHALLENGE", "Session": "s1"},
        admin_respond_to_auth_challenge=refused("NotAuthorizedException"),
    )
    with pytest.raises(IdentityError) as caught:
        CognitoIdentity(stub, "pool").sign_in_with_proof(
            email="a@example.com", subject="s", proof="0" * 32, client_id="c"
        )
    assert caught.value.code == "identity_refused"
    weak = Stub(change_password=refused("InvalidPasswordException"))
    with pytest.raises(IdentityError) as caught:
        CognitoIdentity(weak, "pool").change_password(
            access_token="t", previous="old-password", proposed="new"
        )
    assert caught.value.code == "identity_weak_password"


def test_a_password_change_uses_the_person_s_own_token():
    stub = Stub()
    CognitoIdentity(stub, "pool").change_password(
        access_token="t", previous="old-password", proposed="new-password-1"
    )
    assert stub.calls == [
        (
            "change_password",
            {
                "AccessToken": "t",
                "PreviousPassword": "old-password",
                "ProposedPassword": "new-password-1",
            },
        )
    ]


def test_sms_is_transactional_with_the_sender_and_dlt_ids():
    stub = Stub()
    SnsSms(stub, sender_id="GETADT", entity_id="1101", template_id="1107").send(
        phone="+919876543210", message="123456 is your code"
    )
    ((name, params),) = stub.calls
    assert name == "publish"
    assert params["PhoneNumber"] == "+919876543210"
    attributes = {k: v["StringValue"] for k, v in params["MessageAttributes"].items()}
    assert attributes == {
        "AWS.SNS.SMS.SMSType": "Transactional",
        "AWS.SNS.SMS.SenderID": "GETADT",
        "AWS.MM.SMS.EntityId": "1101",
        "AWS.MM.SMS.TemplateId": "1107",
    }
    with pytest.raises(SmsError):
        SnsSms(Stub(publish=refused("Throttling"))).send(phone="+919876543210", message="x")


def test_the_verify_message_carries_its_own_dlt_template():
    """Each registered DLT template has one id; the verify text is a second template."""
    stub = Stub()
    sender = SnsSms(stub, entity_id="1101", template_id="1107", verify_template_id="1108")
    sender.send(phone="+919876543210", message="123456 is your code")
    sender.send(phone="+919876543210", message="654321 verifies", kind="verify")
    templates = [
        c[1]["MessageAttributes"]["AWS.MM.SMS.TemplateId"]["StringValue"] for c in stub.calls
    ]
    assert templates == ["1107", "1108"]
    # Without a second id, the verify message uses the one template.
    one = Stub()
    SnsSms(one, template_id="1107").send(phone="+919876543210", message="x", kind="verify")
    assert one.calls[0][1]["MessageAttributes"]["AWS.MM.SMS.TemplateId"]["StringValue"] == "1107"
