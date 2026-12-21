"""004 T15 (plan AWS resources, A1): the `schedules` stack and its daily extension."""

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
    return assertions.Template.from_stack(app.node.find_child("getaudits-dev-schedules"))


@pytest.fixture(scope="module")
def base(app) -> assertions.Template:
    return assertions.Template.from_stack(app.node.find_child("getaudits-dev-base"))


def functions(template: assertions.Template) -> dict[str, dict]:
    found = template.find_resources("AWS::Lambda::Function")
    return {r["Properties"]["FunctionName"]: r["Properties"] for r in found.values()}


def test_schedules_image_tag_is_required() -> None:
    context = {k: v for k, v in CONTEXT.items() if k != "schedules_image_tag"}
    with pytest.raises(ValueError, match="schedules_image_tag"):
        build_app(context)


def test_api_migration_and_extend_functions_run_the_schedules_image(
    template: assertions.Template,
) -> None:
    found = functions(template)
    assert set(found) == {
        "getaudits-dev-schedules-api",
        "getaudits-dev-schedules-migrate",
        "getaudits-dev-schedules-extend",
        "getaudits-dev-schedules-relay",  # 005 T17
        "getaudits-dev-schedules-consumer",
        "getaudits-dev-schedules-internal",  # 007 T22: occurrence counts for analytics
    }
    for props in found.values():
        assert props["PackageType"] == "Image"
        assert props["VpcConfig"]["SubnetIds"]
        assert "schedules-tag" in json.dumps(props["Code"])
    migrate = found["getaudits-dev-schedules-migrate"]["ImageConfig"]["Command"]
    assert "getaudits_schedules.migrate_app:app" in migrate
    extend = found["getaudits-dev-schedules-extend"]["ImageConfig"]["Command"]
    assert "getaudits_schedules.extend_app:app" in extend


def test_extend_connects_as_schedules_app_through_the_proxy(template: assertions.Template) -> None:
    found = functions(template)
    env = found["getaudits-dev-schedules-extend"]["Environment"]["Variables"]
    url = json.dumps(env["GETAUDITS_DATABASE_URL"])
    assert "schedules_app" in url
    assert "postgres:" not in url, "the job never uses the owner connection"
    assert "sslmode=require" in url
    assert env["AWS_LWA_READINESS_CHECK_PATH"] == "/health"
    assert found["getaudits-dev-schedules-extend"]["Timeout"] == 900
    template.has_resource_properties(
        "AWS::EC2::SecurityGroupIngress",
        {"FromPort": 5432, "Description": "schedules extend to postgres"},
    )


def test_api_verifies_platform_grants(template: assertions.Template) -> None:
    env = functions(template)["getaudits-dev-schedules-api"]["Environment"]["Variables"]
    assert "/api/platform/access-keys.json" in json.dumps(env["GETAUDITS_ACCESS_JWKS_URL"])
    assert "schedules_app" in json.dumps(env["GETAUDITS_DATABASE_URL"])


def test_daily_rule_runs_the_extend_function_at_two_utc(template: assertions.Template) -> None:
    rules = template.find_resources("AWS::Events::Rule")
    daily = [r for r in rules.values() if "Extend" in json.dumps(r["Properties"]["Targets"])]
    assert len(daily) == 1
    props = daily[0]["Properties"]
    assert props["ScheduleExpression"] == "cron(0 2 * * ? *)"
    assert props["State"] == "ENABLED"
    assert "ExtendFunction" in json.dumps(props["Targets"])
    template.has_resource_properties(
        "AWS::Lambda::Permission",
        {"Action": "lambda:InvokeFunction", "Principal": "events.amazonaws.com"},
    )


def test_extend_failures_raise_an_alarm(template: assertions.Template) -> None:
    template.has_resource_properties(
        "AWS::Logs::MetricFilter", {"FilterPattern": '"extension failed"'}
    )
    alarms = [a["Properties"] for a in template.find_resources("AWS::CloudWatch::Alarm").values()]
    names = {a.get("MetricName") for a in alarms}
    assert {"DatabaseConnectionsCurrentlySessionPinned", "Errors", "ExtendFailures"} <= names
    for alarm in alarms:
        if alarm.get("MetricName") in {"Errors", "ExtendFailures"}:
            assert alarm["Threshold"] == 0
            assert alarm["ComparisonOperator"] == "GreaterThanThreshold"


def test_http_api_routes_only_the_schedules_prefix(template: assertions.Template) -> None:
    template.has_resource_properties(
        "AWS::ApiGatewayV2::Route", {"RouteKey": "ANY /api/schedules/{proxy+}"}
    )
    template.resource_count_is("AWS::ApiGatewayV2::Route", 1)


def test_no_kms_or_cognito_permissions(template: assertions.Template) -> None:
    for policy in template.find_resources("AWS::IAM::Policy").values():
        text = json.dumps(policy["Properties"]["PolicyDocument"])
        assert "kms:" not in text
        assert "cognito-idp:" not in text


def test_repository_and_proxy_group_are_in_base(template: assertions.Template, base) -> None:
    template.resource_count_is("AWS::ECR::Repository", 0)
    base.has_resource_properties(
        "AWS::ECR::Repository",
        {
            "RepositoryName": "getaudits-dev-schedules",
            "ImageScanningConfiguration": {"ScanOnPush": True},
        },
    )
    base.has_resource_properties(
        "AWS::EC2::SecurityGroupIngress", {"Description": "schedules proxy to database"}
    )


def test_cloudfront_routes_schedules_only_when_its_api_is_known() -> None:
    def behaviours(**extra: str) -> dict[str, dict]:
        app = build_app({**CONTEXT, **extra})
        base = assertions.Template.from_stack(app.node.find_child("getaudits-dev-base"))
        dist = next(iter(base.find_resources("AWS::CloudFront::Distribution").values()))
        return {
            b["PathPattern"]: b
            for b in dist["Properties"]["DistributionConfig"].get("CacheBehaviors", [])
        }

    assert "/api/schedules/*" not in behaviours()
    api = behaviours(schedules_api_domain="ghi789.execute-api.example.test")["/api/schedules/*"]
    assert "POST" in api["AllowedMethods"]
