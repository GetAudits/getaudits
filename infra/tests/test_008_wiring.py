"""008 T11 (plan A4 to A7, AWS resources): the forms service's template requests bucket, support
email, email sending and platform invoke. Synth only, never deployed."""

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
SUPPORT = "support@example.com"


def forms(context: dict[str, str]) -> assertions.Template:
    app = build_app({**CONTEXT, **context})
    return assertions.Template.from_stack(app.node.find_child("getaudits-dev-forms"))


@pytest.fixture(scope="module")
def template() -> assertions.Template:
    return forms({"email_sender": SENDER, "support_email": SUPPORT})


def env(template: assertions.Template, name: str) -> dict:
    found = template.find_resources("AWS::Lambda::Function")
    by_name = {r["Properties"]["FunctionName"]: r["Properties"] for r in found.values()}
    return by_name[f"getaudits-dev-forms-{name}"]["Environment"]["Variables"]


def test_requests_bucket_is_private_encrypted_and_takes_posts_from_the_site_only(template):
    template.resource_count_is("AWS::S3::Bucket", 1)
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
    # TLS only (BR-008-03: files are private to the tenant and support).
    policy = json.dumps(template.find_resources("AWS::S3::BucketPolicy"))
    assert "aws:SecureTransport" in policy


def test_only_the_api_knows_the_bucket_and_may_use_it(template):
    assert "GETAUDITS_TEMPLATE_REQUESTS_BUCKET" in env(template, "api")
    for other in ("migrate", "relay"):
        assert "GETAUDITS_TEMPLATE_REQUESTS_BUCKET" not in env(template, other)
    policies = json.dumps(template.find_resources("AWS::IAM::Policy"))
    for action in ("s3:PutObject", "s3:GetObject", "s3:DeleteObject"):
        assert action in policies


def test_support_email_reaches_the_api_and_the_support_command(template):
    for name in ("api", "migrate"):
        assert env(template, name)["GETAUDITS_SUPPORT_EMAIL"] == SUPPORT


def test_without_a_support_email_requests_are_saved_and_no_email_is_set():
    template = forms({"email_sender": SENDER})
    for name in ("api", "migrate"):
        assert "GETAUDITS_SUPPORT_EMAIL" not in env(template, name)


def test_api_and_support_command_send_email_from_the_one_sender(template):
    for name in ("api", "migrate"):
        variables = env(template, name)
        assert variables["GETAUDITS_SES_SENDER"] == SENDER
        assert "GETAUDITS_SES_CONFIGURATION_SET" in variables
    policies = json.dumps(template.find_resources("AWS::IAM::Policy"))
    assert "ses:SendEmail" in policies and "ses:FromAddress" in policies


def test_api_may_invoke_the_platform_function_to_mark_get_started_done(template):
    assert "GETAUDITS_PLATFORM_FUNCTION" in env(template, "api")
    assert "GETAUDITS_PLATFORM_FUNCTION" not in env(template, "relay")
    assert "lambda:InvokeFunction" in json.dumps(template.find_resources("AWS::IAM::Policy"))


def test_bucket_name_is_an_output_for_the_runbook(template):
    outputs = template.find_outputs("*")
    assert any("RequestsBucket" in key for key in outputs)
