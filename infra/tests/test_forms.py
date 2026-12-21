"""003 T16 (plan A4, A11): the `forms` stack, built from the shared ServiceStack."""

from __future__ import annotations

import json

import pytest
from app import build_app
from aws_cdk import assertions

REGION = "test-region-1"
CONTEXT = {
    "stage": "dev",
    "region": REGION,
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


@pytest.fixture(scope="module")
def app():
    return build_app(CONTEXT)


@pytest.fixture(scope="module")
def template(app) -> assertions.Template:
    return assertions.Template.from_stack(app.node.find_child("getaudits-dev-forms"))


@pytest.fixture(scope="module")
def base(app) -> assertions.Template:
    return assertions.Template.from_stack(app.node.find_child("getaudits-dev-base"))


def functions(template: assertions.Template) -> dict[str, dict]:
    found = template.find_resources("AWS::Lambda::Function")
    return {r["Properties"]["FunctionName"]: r["Properties"] for r in found.values()}


def test_forms_image_tag_is_required() -> None:
    context = {k: v for k, v in CONTEXT.items() if k != "forms_image_tag"}
    with pytest.raises(ValueError, match="forms_image_tag"):
        build_app(context)


def test_api_and_migration_functions_run_the_forms_image(template: assertions.Template) -> None:
    found = functions(template)
    assert set(found) == {
        "getaudits-dev-forms-api",
        "getaudits-dev-forms-migrate",
        "getaudits-dev-forms-relay",  # 005 T17
        "getaudits-dev-forms-internal",  # 009 T12
    }
    for props in found.values():
        assert props["PackageType"] == "Image"
        assert props["VpcConfig"]["SubnetIds"]
        code = json.dumps(props["Code"])
        assert "forms-tag" in code
        assert "platform-tag" not in code
    command = found["getaudits-dev-forms-migrate"]["ImageConfig"]["Command"]
    assert "getaudits_forms.migrate_app:app" in command


def test_proxy_uses_the_forms_app_secret_with_tls(template: assertions.Template) -> None:
    template.has_resource_properties("AWS::RDS::DBProxy", {"RequireTLS": True})
    template.has_resource_properties(
        "AWS::SecretsManager::Secret",
        {
            "GenerateSecretString": assertions.Match.object_like(
                {"SecretStringTemplate": '{"username":"forms_app"}', "ExcludePunctuation": True}
            )
        },
    )


def test_api_connects_as_forms_app_and_verifies_platform_grants(
    template: assertions.Template,
) -> None:
    env = functions(template)["getaudits-dev-forms-api"]["Environment"]["Variables"]
    url = json.dumps(env["GETAUDITS_DATABASE_URL"])
    assert "forms_app" in url
    assert "resolve:secretsmanager" in url
    assert "sslmode=require" in url
    for key in (
        "GETAUDITS_REGION",
        "GETAUDITS_COGNITO_ISSUER",
        "GETAUDITS_COGNITO_CLIENT_ID",
        "GETAUDITS_JWKS_URL",
    ):
        assert key in env
    # The platform publishes the grant signer's public keys (ADR-005).
    assert "/api/platform/access-keys.json" in json.dumps(env["GETAUDITS_ACCESS_JWKS_URL"])
    # The forms service never signs grants and never calls Cognito admin actions.
    assert "GETAUDITS_ACCESS_SIGNER" not in env
    assert "GETAUDITS_USER_POOL_ID" not in env


def test_forms_functions_have_no_kms_or_cognito_permissions(
    template: assertions.Template,
) -> None:
    for policy in template.find_resources("AWS::IAM::Policy").values():
        text = json.dumps(policy["Properties"]["PolicyDocument"])
        assert "kms:" not in text
        assert "cognito-idp:" not in text


def test_http_api_routes_only_the_forms_prefix(template: assertions.Template) -> None:
    template.resource_count_is("AWS::ApiGatewayV2::Api", 1)
    template.has_resource_properties(
        "AWS::ApiGatewayV2::Route", {"RouteKey": "ANY /api/forms/{proxy+}"}
    )
    template.resource_count_is("AWS::ApiGatewayV2::Route", 1)


def test_network_paths_to_postgres(template: assertions.Template, base) -> None:
    base.has_resource_properties(
        "AWS::EC2::SecurityGroupIngress",
        {
            "Description": "forms proxy to database",
            "SourceSecurityGroupId": {
                "Fn::GetAtt": [assertions.Match.string_like_regexp("FormsProxyGroup"), "GroupId"]
            },
        },
    )
    for who in ("forms api to postgres", "forms migration to postgres"):
        template.has_resource_properties(
            "AWS::EC2::SecurityGroupIngress", {"FromPort": 5432, "Description": who}
        )


def test_pinned_connection_alarm_watches_the_forms_proxy(template: assertions.Template) -> None:
    template.has_resource_properties(
        "AWS::CloudWatch::Alarm",
        {"MetricName": "DatabaseConnectionsCurrentlySessionPinned", "Threshold": 0},
    )


def test_forms_image_repository_is_in_base(template: assertions.Template, base) -> None:
    template.resource_count_is("AWS::ECR::Repository", 0)
    base.has_resource_properties(
        "AWS::ECR::Repository",
        {
            "RepositoryName": "getaudits-dev-forms",
            "ImageScanningConfiguration": {"ScanOnPush": True},
        },
    )


def test_cloudfront_routes_forms_only_when_its_api_is_known() -> None:
    def behaviours(**extra: str) -> dict[str, dict]:
        app = build_app({**CONTEXT, **extra})
        base = assertions.Template.from_stack(app.node.find_child("getaudits-dev-base"))
        dist = next(iter(base.find_resources("AWS::CloudFront::Distribution").values()))
        return {
            b["PathPattern"]: b
            for b in dist["Properties"]["DistributionConfig"].get("CacheBehaviors", [])
        }

    assert "/api/forms/*" not in behaviours()
    api = behaviours(forms_api_domain="def456.execute-api.example.test")["/api/forms/*"]
    assert api["CachePolicyId"] == "4135ea2d-6df8-44a3-9df3-4b5a84be39ad"
    assert "POST" in api["AllowedMethods"]
