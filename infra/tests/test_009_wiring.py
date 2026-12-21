"""009 T27 (plan A14, A15, AWS resources): the action schedules sweeper, the webhook sweeper and
the key that seals webhook secrets. Synth only, never deployed."""

from __future__ import annotations

import json

import pytest
from app import build_app
from aws_cdk import assertions
from tests.test_006_wiring import CONTEXT, SENDER, env, functions, rules


@pytest.fixture(scope="module")
def app():
    return build_app({**CONTEXT, "email_sender": SENDER})


def stack(app, name: str) -> assertions.Template:
    return assertions.Template.from_stack(app.node.find_child(f"getaudits-dev-{name}"))


def schedule_of(template: assertions.Template, function_name: str) -> str:
    """The rate of the rule that targets the named function."""
    logical = next(
        k
        for k, r in template.find_resources("AWS::Lambda::Function").items()
        if r["Properties"]["FunctionName"] == function_name
    )
    found = [r for r in rules(template) if logical in json.dumps(r["Targets"])]
    assert len(found) == 1
    return found[0]["ScheduleExpression"]


def test_action_schedules_sweeper_runs_every_fifteen_minutes_and_may_read_the_platform(app):
    template = stack(app, "actions")
    sweeper = functions(template)["getaudits-dev-actions-schedules"]
    assert sweeper["ImageConfig"]["Command"][1] == "getaudits_actions.schedules_app:app"
    assert schedule_of(template, "getaudits-dev-actions-schedules") == "rate(15 minutes)"
    assert "GETAUDITS_PLATFORM_FUNCTION" in env(template, "actions-schedules")


def test_webhook_sweeper_runs_every_minute_with_the_key_platform_and_email(app):
    template = stack(app, "notifications")
    sweeper = functions(template)["getaudits-dev-notifications-webhooks"]
    assert sweeper["ImageConfig"]["Command"][1] == "getaudits_notifications.webhooks_app:app"
    assert schedule_of(template, "getaudits-dev-notifications-webhooks") == "rate(1 minute)"
    settings = env(template, "notifications-webhooks")
    for name in (
        "GETAUDITS_WEBHOOK_KEY",
        "GETAUDITS_PLATFORM_FUNCTION",
        "GETAUDITS_PUBLIC_ORIGIN",
        "GETAUDITS_SES_SENDER",
    ):
        assert name in settings, name
    # It posts to receivers on the internet, so it runs in the subnets with egress.
    assert sweeper["VpcConfig"]["SubnetIds"]


def test_webhook_key_is_a_generated_64_hex_character_secret_for_the_api_and_sweeper(app):
    template = stack(app, "notifications")
    secrets = [
        s["Properties"]
        for s in template.find_resources("AWS::SecretsManager::Secret").values()
        if "webhook-key" in json.dumps(s)
    ]
    assert len(secrets) == 1
    generator = secrets[0]["GenerateSecretString"]
    assert generator["PasswordLength"] == 64
    assert generator["ExcludeUppercase"] is True
    assert generator["ExcludePunctuation"] is True
    allowed = set("0123456789abcdefghijklmnopqrstuvwxyz") - set(generator["ExcludeCharacters"])
    assert allowed == set("0123456789abcdef")
    for name in ("notifications-api", "notifications-webhooks"):
        assert "resolve:secretsmanager" in json.dumps(env(template, name)["GETAUDITS_WEBHOOK_KEY"])
    # No other function of the stack (consumer, relay, sweepers, migrate) gets the key.
    others = [
        name.removeprefix("getaudits-dev-")
        for name in functions(template)
        if name.startswith("getaudits-dev-notifications-")
        and name not in ("getaudits-dev-notifications-api", "getaudits-dev-notifications-webhooks")
    ]
    assert "notifications-consumer" in others
    for name in others:
        assert "GETAUDITS_WEBHOOK_KEY" not in env(template, name), name


def may_invoke(template: assertions.Template, function_name: str) -> bool:
    """Whether a policy on the named function's own role allows lambda:InvokeFunction."""
    props = functions(template)[function_name]
    role = props["Role"]["Fn::GetAtt"][0]
    for policy in template.find_resources("AWS::IAM::Policy").values():
        attached = json.dumps(policy["Properties"].get("Roles", []))
        if f'"{role}"' in attached and "lambda:InvokeFunction" in json.dumps(policy):
            return True
    return False


def test_new_sweepers_have_errors_alarms_and_may_invoke_the_platform(app):
    for service, suffix in (("actions", "schedules"), ("notifications", "webhooks")):
        template = stack(app, service)
        alarms = json.dumps(template.find_resources("AWS::CloudWatch::Alarm"))
        assert f"{service} {suffix} function" in alarms
        assert may_invoke(template, f"getaudits-dev-{service}-{suffix}")
