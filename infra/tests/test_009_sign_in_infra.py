"""009 T31 (plan A17, A19): the Cognito sign-in triggers and web client, and what the platform
needs to finish mobile code sign-ins, send SMS and read the Razorpay secret. Synth only."""

from __future__ import annotations

import json

from app import build_app
from aws_cdk import assertions
from tests.test_platform import CONTEXT


def stack(name: str, **context: str) -> assertions.Template:
    app = build_app({**CONTEXT, **context})
    return assertions.Template.from_stack(app.node.find_child(f"getaudits-dev-{name}"))


def platform_api(template: assertions.Template) -> dict:
    return next(
        r["Properties"]
        for r in template.find_resources("AWS::Lambda::Function").values()
        if r["Properties"].get("FunctionName") == "getaudits-dev-platform-api"
    )


def policy_text(template: assertions.Template) -> str:
    return json.dumps(template.find_resources("AWS::IAM::Policy"))


def test_one_function_answers_pre_authentication_and_the_custom_challenge():
    base = stack("base")
    pool = next(iter(base.find_resources("AWS::Cognito::UserPool").values()))["Properties"]
    config = pool["LambdaConfig"]
    for trigger in (
        "PreAuthentication",
        "DefineAuthChallenge",
        "CreateAuthChallenge",
        "VerifyAuthChallengeResponse",
    ):
        assert trigger in config, trigger
    targets = {json.dumps(config[t]) for t in ("PreAuthentication", "VerifyAuthChallengeResponse")}
    assert len(targets) == 1  # the same function
    sign_in = next(
        r["Properties"]
        for r in base.find_resources("AWS::Lambda::Function").values()
        if r["Properties"].get("Handler") == "handler.handler"
        and "GETAUDITS_PLATFORM_FUNCTION" in json.dumps(r["Properties"])
    )
    assert sign_in["Environment"]["Variables"]["GETAUDITS_PLATFORM_FUNCTION"] == (
        "getaudits-dev-platform-internal"
    )
    assert sign_in["Timeout"] == 5
    assert "getaudits-dev-platform-internal" in policy_text(base)


def test_web_client_allows_custom_auth_and_matches_the_host():
    base = stack("base")
    client = next(iter(base.find_resources("AWS::Cognito::UserPoolClient").values()))["Properties"]
    assert "ALLOW_CUSTOM_AUTH" in client["ExplicitAuthFlows"]
    assert "ALLOW_ADMIN_USER_PASSWORD_AUTH" in client["ExplicitAuthFlows"]
    assert "ALLOW_USER_SRP_AUTH" not in client["ExplicitAuthFlows"]
    assert "ALLOW_USER_PASSWORD_AUTH" not in client["ExplicitAuthFlows"]
    assert client["AuthSessionValidity"] == 3
    assert set(client["AllowedOAuthScopes"]) == {
        "openid",
        "email",
        "profile",
        "aws.cognito.signin.user.admin",
    }
    assert json.dumps(client["CallbackURLs"]).endswith('/auth/callback"]]}]')
    assert json.dumps(client["LogoutURLs"]).endswith('/login"]]}]')


def test_platform_finishes_code_sign_ins_and_reads_the_razorpay_secret():
    platform = stack("platform")
    policies = policy_text(platform)
    for action in ("cognito-idp:AdminInitiateAuth", "cognito-idp:AdminRespondToAuthChallenge"):
        assert action in policies
    assert "getaudits-dev-razorpay-*" in policies
    settings = platform_api(platform)["Environment"]["Variables"]
    assert settings["GETAUDITS_RAZORPAY_SECRET_NAME"] == "getaudits-dev-razorpay"
    # SMS stays off until the runbook's steps are done.
    assert "GETAUDITS_SMS" not in settings
    assert "sns:Publish" not in policies


def test_sms_is_on_with_the_dlt_ids_once_enabled():
    platform = stack(
        "platform",
        sms_enabled="true",
        sms_sender_id="GETADT",
        sms_entity_id="1101",
        sms_template_id="1107",
        sms_verify_template_id="1108",
    )
    settings = platform_api(platform)["Environment"]["Variables"]
    assert settings["GETAUDITS_SMS"] == "sns"
    assert settings["GETAUDITS_SMS_SENDER_ID"] == "GETADT"
    assert settings["GETAUDITS_SMS_ENTITY_ID"] == "1101"
    assert settings["GETAUDITS_SMS_TEMPLATE_ID"] == "1107"
    assert settings["GETAUDITS_SMS_VERIFY_TEMPLATE_ID"] == "1108"
    assert "sns:Publish" in policy_text(platform)
