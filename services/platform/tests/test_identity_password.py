"""013 T9: CognitoIdentity's password sign-in against a stubbed boto3 client."""

import pytest
from botocore.exceptions import ClientError
from getaudits_platform.identity import CognitoIdentity, IdentityError, PasswordChallenge

RESULT = {"IdToken": "i", "AccessToken": "a", "RefreshToken": "r", "ExpiresIn": 3600}


class Client:
    def __init__(self, answer=None, error=None):
        self.calls = []
        self._answer = answer
        self._error = error

    def _reply(self, name, params):
        self.calls.append((name, params))
        if self._error:
            raise ClientError({"Error": self._error}, name)
        return self._answer

    def admin_initiate_auth(self, **params):
        return self._reply("admin_initiate_auth", params)

    def admin_respond_to_auth_challenge(self, **params):
        return self._reply("admin_respond_to_auth_challenge", params)


def sign_in(client):
    return CognitoIdentity(client, "pool").sign_in_with_password(
        email="a@example.test", password="pw", client_id="web"
    )


def test_uses_the_admin_password_flow_and_returns_tokens():
    client = Client(answer={"AuthenticationResult": RESULT})
    tokens = sign_in(client)
    assert tokens.access_token == "a" and tokens.expires_in == 3600
    name, params = client.calls[0]
    assert name == "admin_initiate_auth"
    assert params["AuthFlow"] == "ADMIN_USER_PASSWORD_AUTH"
    assert params == {
        "UserPoolId": "pool",
        "ClientId": "web",
        "AuthFlow": "ADMIN_USER_PASSWORD_AUTH",
        "AuthParameters": {"USERNAME": "a@example.test", "PASSWORD": "pw"},
    }


def test_a_temporary_password_becomes_a_challenge_and_is_answered():
    challenge = sign_in(Client(answer={"ChallengeName": "NEW_PASSWORD_REQUIRED", "Session": "s"}))
    assert challenge == PasswordChallenge(session="s")
    client = Client(answer={"AuthenticationResult": RESULT})
    tokens = CognitoIdentity(client, "pool").set_new_password(
        email="a@example.test", session="s", proposed="new", client_id="web"
    )
    assert tokens.refresh_token == "r"
    assert client.calls[0][1]["ChallengeResponses"] == {
        "USERNAME": "a@example.test",
        "NEW_PASSWORD": "new",
    }


@pytest.mark.parametrize(
    ("error", "code"),
    [
        ({"Code": "NotAuthorizedException", "Message": "Incorrect"}, "identity_refused"),
        ({"Code": "UserNotFoundException", "Message": "No user"}, "identity_refused"),
        ({"Code": "PasswordResetRequiredException", "Message": "Reset"}, "identity_reset_required"),
        ({"Code": "TooManyRequestsException", "Message": "Slow"}, "identity_busy"),
    ],
)
def test_errors_map_to_identity_codes(error, code):
    with pytest.raises(IdentityError) as caught:
        sign_in(Client(error=error))
    assert caught.value.code == code


def test_the_trigger_refusal_keeps_only_its_own_words():
    error = {
        "Code": "UserLambdaValidationException",
        "Message": "PreAuthentication failed with error This organisation signs in by mobile.",
    }
    with pytest.raises(IdentityError) as caught:
        sign_in(Client(error=error))
    assert caught.value.code == "identity_blocked"
    assert str(caught.value) == "This organisation signs in by mobile."
