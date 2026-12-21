"""006 T28 (plan A3, A4, A11 to A20, AWS resources): the internal functions, buckets, sweepers,
secrets and email that the actions, reports and notifications services need. Synth only, never
deployed."""

from __future__ import annotations

import json

import pytest
from app import build_app
from aws_cdk import assertions

CONTEXT = {
    "stage": "dev",
    "region": "test-region-1",
    "platform_image_tag": "platform-tag",
    "forms_image_tag": "forms-tag",
    "schedules_image_tag": "schedules-tag",
    "audits_image_tag": "audits-tag",
    "actions_image_tag": "actions-tag",
    "reports_image_tag": "reports-tag",
    "notifications_image_tag": "notifications-tag",
    "analytics_image_tag": "analytics-tag",
    "workflows_image_tag": "workflows-tag",
    "media_image_tag": "media-tag",
    "copilot_image_tag": "copilot-tag",
}
SENDER = "notices@example.com"


@pytest.fixture(scope="module")
def app():
    return build_app({**CONTEXT, "email_sender": SENDER})


def stack(app, name: str) -> assertions.Template:
    return assertions.Template.from_stack(app.node.find_child(f"getaudits-dev-{name}"))


def functions(template: assertions.Template) -> dict[str, dict]:
    found = template.find_resources("AWS::Lambda::Function")
    return {r["Properties"]["FunctionName"]: r["Properties"] for r in found.values()}


def env(template: assertions.Template, name: str) -> dict:
    return functions(template)[f"getaudits-dev-{name}"]["Environment"]["Variables"]


def policies_of(template: assertions.Template) -> str:
    return json.dumps(template.find_resources("AWS::IAM::Policy"))


def rules(template: assertions.Template) -> list[dict]:
    found = template.find_resources("AWS::Events::Rule")
    return [r["Properties"] for r in found.values()]


# Internal functions (plan A3, A4) -------------------------------------------------------------


@pytest.mark.parametrize("service", ["platform", "audits"])
def test_internal_function_runs_the_internal_app_and_takes_invokes_on_invoke(app, service):
    found = functions(stack(app, service))
    internal = found[f"getaudits-dev-{service}-internal"]
    assert internal["ImageConfig"]["Command"][1] == f"getaudits_{service}.internal_app:app"
    assert internal["Environment"]["Variables"]["AWS_LWA_PASS_THROUGH_PATH"] == "/invoke"
    assert internal["VpcConfig"]["SubnetIds"]


def test_internal_functions_have_no_http_route(app):
    for service in ("platform", "audits"):
        apis = json.dumps(stack(app, service).find_resources("AWS::ApiGatewayV2::Integration"))
        assert f"{service}-internal" not in apis


def test_only_named_callers_may_invoke_the_platform_function(app):
    callers = {
        "actions": ("api", "consumer"),
        "reports": ("api", "consumer"),
        "notifications": ("api", "consumer", "sweeper"),
    }
    for service, functions_ in callers.items():
        template = stack(app, service)
        policies = policies_of(template)
        assert "lambda:InvokeFunction" in policies
        for suffix in functions_:
            assert "GETAUDITS_PLATFORM_FUNCTION" in env(template, f"{service}-{suffix}")
    # Forms is a caller too since 008 T11 (get started done); see test_008_wiring.py, and
    # audits since 009 T15 (governance at start and submit); see test_audits.py.
    assert "lambda:InvokeFunction" not in policies_of(stack(app, "schedules"))


def test_reports_may_invoke_the_audits_function(app):
    template = stack(app, "reports")
    for suffix in ("api", "consumer"):
        assert "GETAUDITS_AUDITS_FUNCTION" in env(template, f"reports-{suffix}")


# Actions: evidence bucket, reminders, third-party key (plan A10 to A13) ------------------------


def test_actions_evidence_bucket_is_private_and_site_only(app):
    template = stack(app, "actions")
    template.has_resource_properties(
        "AWS::S3::Bucket",
        {
            "PublicAccessBlockConfiguration": {
                "BlockPublicAcls": True,
                "BlockPublicPolicy": True,
                "IgnorePublicAcls": True,
                "RestrictPublicBuckets": True,
            },
            "BucketEncryption": assertions.Match.any_value(),
            "CorsConfiguration": {
                "CorsRules": [assertions.Match.object_like({"AllowedMethods": ["POST"]})]
            },
        },
    )
    assert "GETAUDITS_ACTION_FILES_BUCKET" in env(template, "actions-api")


def test_actions_reminders_sweeper_runs_every_fifteen_minutes(app):
    template = stack(app, "actions")
    sweeper = functions(template)["getaudits-dev-actions-reminders"]
    assert sweeper["ImageConfig"]["Command"][1] == "getaudits_actions.reminders_app:app"
    assert any(r["ScheduleExpression"] == "rate(15 minutes)" for r in rules(template))


def test_actions_third_party_key_comes_from_a_generated_secret(app):
    template = stack(app, "actions")
    secrets = template.find_resources("AWS::SecretsManager::Secret")
    assert any("third-party" in json.dumps(s) for s in secrets.values())
    value = json.dumps(env(template, "actions-api")["GETAUDITS_THIRD_PARTY_SECRET"])
    assert "resolve:secretsmanager" in value


# Reports: bucket and link key (plan A16, A17) ------------------------------------------------


def test_reports_bucket_is_private_and_both_functions_know_it(app):
    template = stack(app, "reports")
    template.has_resource_properties(
        "AWS::S3::Bucket",
        {
            "PublicAccessBlockConfiguration": assertions.Match.object_like(
                {"BlockPublicAcls": True, "RestrictPublicBuckets": True}
            ),
            "CorsConfiguration": {
                "CorsRules": [assertions.Match.object_like({"AllowedMethods": ["POST"]})]
            },
        },
    )
    for suffix in ("api", "consumer"):
        variables = env(template, f"reports-{suffix}")
        assert "GETAUDITS_REPORT_FILES_BUCKET" in variables
        assert "resolve:secretsmanager" in json.dumps(variables["GETAUDITS_REPORT_LINK_KEY"])


# Notifications and email (plan A18 to A20) ---------------------------------------------------


def test_email_stack_has_the_identity_configuration_set_and_events_topic(app):
    template = stack(app, "email")
    template.resource_count_is("AWS::SES::EmailIdentity", 1)
    template.has_resource_properties("AWS::SES::EmailIdentity", {"EmailIdentity": SENDER})
    template.resource_count_is("AWS::SES::ConfigurationSet", 1)
    template.has_resource_properties(
        "AWS::SES::ConfigurationSetEventDestination",
        {
            "EventDestination": assertions.Match.object_like(
                {
                    "Enabled": True,
                    "MatchingEventTypes": assertions.Match.array_with(
                        ["delivery", "bounce", "complaint"]
                    ),
                    "SnsDestination": assertions.Match.any_value(),
                }
            )
        },
    )


def test_without_a_sender_there_is_no_identity_and_no_sender_setting():
    app = build_app(CONTEXT)
    stack(app, "email").resource_count_is("AWS::SES::EmailIdentity", 0)
    for service, suffix in (("notifications", "consumer"), ("actions", "api")):
        assert "GETAUDITS_SES_SENDER" not in env(stack(app, service), f"{service}-{suffix}")


def test_senders_know_the_sender_and_may_send_only_from_it(app):
    for service, suffixes in (
        ("notifications", ("api", "consumer", "sweeper")),
        ("actions", ("api",)),
    ):
        template = stack(app, service)
        for suffix in suffixes:
            variables = env(template, f"{service}-{suffix}")
            assert variables["GETAUDITS_SES_SENDER"] == SENDER
            assert "GETAUDITS_SES_CONFIGURATION_SET" in variables
        policies = policies_of(template)
        assert "ses:SendEmail" in policies and "ses:FromAddress" in policies


def test_notifications_email_links_start_with_the_site(app):
    template = stack(app, "notifications")
    for suffix in ("consumer", "sweeper"):
        assert "GETAUDITS_PUBLIC_ORIGIN" in env(template, f"notifications-{suffix}")


def test_notifications_ses_events_reach_the_ses_function_through_a_queue(app):
    template = stack(app, "notifications")
    found = functions(template)
    ses = found["getaudits-dev-notifications-ses"]
    assert ses["ImageConfig"]["Command"][1] == "getaudits_notifications.ses_app:app"
    mappings = template.find_resources("AWS::Lambda::EventSourceMapping")
    assert len(mappings) == 2  # domain events and SES events
    template.has_resource_properties(
        "AWS::SQS::Queue",
        {"RedrivePolicy": assertions.Match.object_like({"maxReceiveCount": 5})},
    )
    template.resource_count_is("AWS::SNS::Subscription", 1)


def test_notifications_sweeper_runs_every_fifteen_minutes(app):
    template = stack(app, "notifications")
    sweeper = functions(template)["getaudits-dev-notifications-sweeper"]
    assert sweeper["ImageConfig"]["Command"][1] == "getaudits_notifications.sweeper_app:app"
    assert any(r["ScheduleExpression"] == "rate(15 minutes)" for r in rules(template))


def test_every_new_function_has_an_errors_alarm(app):
    for service, suffixes in (
        ("platform", ("internal",)),
        ("audits", ("internal",)),
        ("actions", ("reminders",)),
        ("notifications", ("ses", "sweeper")),
    ):
        alarms = json.dumps(stack(app, service).find_resources("AWS::CloudWatch::Alarm"))
        for suffix in suffixes:
            assert f"{service} {suffix} function" in alarms
