"""Task T28 (FR-001-16, 20): the `platform` stack, checked with template assertions."""

from __future__ import annotations

import json

import pytest
from app import build_app
from aws_cdk import assertions

REGION = "test-region-1"
CONTEXT = {
    "stage": "dev",
    "region": REGION,
    "platform_image_tag": "test-tag",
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
def template() -> assertions.Template:
    app = build_app(CONTEXT)
    return assertions.Template.from_stack(app.node.find_child("getaudits-dev-platform"))


def functions(template: assertions.Template) -> dict[str, dict]:
    found = template.find_resources("AWS::Lambda::Function")
    return {r["Properties"]["FunctionName"]: r["Properties"] for r in found.values()}


def test_image_tag_is_required() -> None:
    context = {k: v for k, v in CONTEXT.items() if k != "platform_image_tag"}
    with pytest.raises(ValueError, match="platform_image_tag"):
        build_app(context)


def test_proxy_requires_tls_and_uses_the_app_secret(template: assertions.Template) -> None:
    template.has_resource_properties(
        "AWS::RDS::DBProxy",
        {"RequireTLS": True, "EngineFamily": "POSTGRESQL"},
    )
    template.has_resource_properties(
        "AWS::SecretsManager::Secret",
        {
            "GenerateSecretString": assertions.Match.object_like(
                {"SecretStringTemplate": '{"username":"platform_app"}', "ExcludePunctuation": True}
            )
        },
    )


def test_network_paths_to_postgres(template: assertions.Template) -> None:
    # Proxy to database: in the base stack, next to the database and the proxy's group.
    app = build_app(CONTEXT)
    base = assertions.Template.from_stack(app.node.find_child("getaudits-dev-base"))
    # The port is the cluster's own port attribute here, not a number.
    base.has_resource_properties(
        "AWS::EC2::SecurityGroupIngress",
        {
            "Description": "platform proxy to database",
            "SourceSecurityGroupId": {
                "Fn::GetAtt": [assertions.Match.string_like_regexp("PlatformProxyGroup"), "GroupId"]
            },
        },
    )
    # API to proxy and migration to database: owned by the platform stack.
    for who in ("platform api to postgres", "platform migration to postgres"):
        template.has_resource_properties(
            "AWS::EC2::SecurityGroupIngress", {"FromPort": 5432, "Description": who}
        )


def test_api_and_migration_functions_run_the_image_in_private_subnets(
    template: assertions.Template,
) -> None:
    found = functions(template)
    assert set(found) == {
        "getaudits-dev-platform-api",
        "getaudits-dev-platform-migrate",
        "getaudits-dev-platform-internal",  # 006 T28
        "getaudits-dev-platform-consumer",  # 009 T16: the audit trail
    }
    for props in found.values():
        assert props["PackageType"] == "Image"
        assert props["VpcConfig"]["SubnetIds"]
        assert "test-tag" in json.dumps(props["Code"])


def test_migration_function_runs_the_migration_app(template: assertions.Template) -> None:
    migrate = functions(template)["getaudits-dev-platform-migrate"]
    command = migrate["ImageConfig"]["Command"]
    assert "getaudits_platform.migrate_app:app" in command
    env = migrate["Environment"]["Variables"]
    assert env["GETAUDITS_MIGRATIONS_DIR"] == "/app/migrations"
    assert env["AWS_LWA_READINESS_CHECK_PATH"] == "/health"
    assert migrate["Timeout"] >= 300


def test_credentials_come_from_secrets_not_plain_text(template: assertions.Template) -> None:
    found = functions(template)
    api_url = json.dumps(found["getaudits-dev-platform-api"]["Environment"]["Variables"])
    migrate_env = json.dumps(found["getaudits-dev-platform-migrate"]["Environment"]["Variables"])
    for text in (api_url, migrate_env):
        assert "resolve:secretsmanager" in text
    assert "GETAUDITS_DATABASE_URL" in api_url
    assert "sslmode=require" in api_url


def test_api_function_knows_its_region_and_issuer(template: assertions.Template) -> None:
    env = functions(template)["getaudits-dev-platform-api"]["Environment"]["Variables"]
    for key in (
        "GETAUDITS_REGION",
        "GETAUDITS_COGNITO_ISSUER",
        "GETAUDITS_COGNITO_CLIENT_ID",
        "GETAUDITS_JWKS_URL",
    ):
        assert key in env


def test_api_function_reaches_the_user_pool(template: assertions.Template) -> None:
    """002 T11 (FR-002-07, 10): the users API invites, disables and enables people in Cognito."""
    env = functions(template)["getaudits-dev-platform-api"]["Environment"]["Variables"]
    assert "GETAUDITS_USER_POOL_ID" in env
    assert env["GETAUDITS_IDENTITY"] == "cognito"


def test_api_may_call_only_three_cognito_admin_actions_on_the_pool(
    template: assertions.Template,
) -> None:
    """002 T11: least privilege, no wildcard actions or resources for cognito-idp."""
    cognito = []
    for policy in template.find_resources("AWS::IAM::Policy").values():
        for statement in policy["Properties"]["PolicyDocument"]["Statement"]:
            actions = statement["Action"]
            actions = actions if isinstance(actions, list) else [actions]
            if any(str(a).startswith("cognito-idp:") for a in actions):
                cognito.append(statement)
    assert len(cognito) == 1
    statement = cognito[0]
    assert sorted(statement["Action"]) == [
        "cognito-idp:AdminCreateUser",
        "cognito-idp:AdminDisableUser",
        "cognito-idp:AdminEnableUser",
        # 009 T31: finishing a mobile code sign-in.
        "cognito-idp:AdminInitiateAuth",
        "cognito-idp:AdminRespondToAuthChallenge",
    ]
    resource = json.dumps(statement["Resource"])
    assert "*" not in resource
    assert "UserPool" in resource


def test_http_api_routes_the_platform_prefix(template: assertions.Template) -> None:
    template.resource_count_is("AWS::ApiGatewayV2::Api", 1)
    template.has_resource_properties(
        "AWS::ApiGatewayV2::Route", {"RouteKey": "ANY /api/platform/{proxy+}"}
    )


def test_pinned_connection_alarm_exists(template: assertions.Template) -> None:
    template.has_resource_properties(
        "AWS::CloudWatch::Alarm",
        {
            "MetricName": "DatabaseConnectionsCurrentlySessionPinned",
            "Namespace": "AWS/RDS",
            "Threshold": 0,
            "ComparisonOperator": "GreaterThanThreshold",
        },
    )


def test_image_repository_is_in_base_and_scans_on_push(template: assertions.Template) -> None:
    # In base, so the first image can be pushed before the platform functions exist.
    template.resource_count_is("AWS::ECR::Repository", 0)
    app = build_app(CONTEXT)
    base = assertions.Template.from_stack(app.node.find_child("getaudits-dev-base"))
    base.has_resource_properties(
        "AWS::ECR::Repository",
        {
            "RepositoryName": "getaudits-dev-platform",
            "ImageScanningConfiguration": {"ScanOnPush": True},
        },
    )


def test_master_password_is_url_safe() -> None:
    app = build_app(CONTEXT)
    base = assertions.Template.from_stack(app.node.find_child("getaudits-dev-base"))
    secret = next(iter(base.find_resources("AWS::SecretsManager::Secret").values()))
    generate = secret["Properties"]["GenerateSecretString"]
    assert generate.get("ExcludePunctuation") is True


def test_access_grant_signing_key_is_an_ec_p256_sign_key(template: assertions.Template) -> None:
    """003 T16 (plan A4): grants are signed with ES256 by a KMS key in this stack."""
    template.resource_count_is("AWS::KMS::Key", 1)
    template.has_resource_properties(
        "AWS::KMS::Key", {"KeySpec": "ECC_NIST_P256", "KeyUsage": "SIGN_VERIFY"}
    )
    env = functions(template)["getaudits-dev-platform-api"]["Environment"]["Variables"]
    assert env["GETAUDITS_ACCESS_SIGNER"] == "kms"
    assert "GETAUDITS_ACCESS_KMS_KEY_ID" in env


def test_api_may_only_sign_and_read_the_public_key_of_its_own_key(
    template: assertions.Template,
) -> None:
    kms = []
    for policy in template.find_resources("AWS::IAM::Policy").values():
        for statement in policy["Properties"]["PolicyDocument"]["Statement"]:
            actions = statement["Action"]
            actions = actions if isinstance(actions, list) else [actions]
            if any(str(a).startswith("kms:") for a in actions):
                kms.append(statement)
    assert len(kms) == 1
    assert sorted(kms[0]["Action"]) == ["kms:GetPublicKey", "kms:Sign"]
    resource = json.dumps(kms[0]["Resource"])
    assert "*" not in resource
    assert "AccessGrantKey" in resource
