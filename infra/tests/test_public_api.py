"""011 T10 (plan A4 to A6, A15; plan AWS resources): the `public-api` stack. Synth only, never
deployed."""

from __future__ import annotations

import json

import pytest
from app import build_app
from aws_cdk import assertions

from .test_analytics import CONTEXT

SERVICES = ("platform", "audits", "actions", "schedules", "analytics")


@pytest.fixture(scope="module")
def app():
    return build_app(CONTEXT)


def template_of(app, name: str) -> assertions.Template:
    return assertions.Template.from_stack(app.node.find_child(f"getaudits-dev-{name}"))


@pytest.fixture(scope="module")
def template(app) -> assertions.Template:
    return template_of(app, "public-api")


def functions(template: assertions.Template) -> dict[str, dict]:
    found = template.find_resources("AWS::Lambda::Function")
    return {r["Properties"]["FunctionName"]: r["Properties"] for r in found.values()}


def test_regional_rest_api_counts_keys_named_by_the_authorizer(template) -> None:
    template.has_resource_properties(
        "AWS::ApiGateway::RestApi",
        {
            "Name": "getaudits-dev-public",
            "ApiKeySourceType": "AUTHORIZER",
            "EndpointConfiguration": {"Types": ["REGIONAL"]},
        },
    )
    template.has_resource_properties(
        "AWS::ApiGateway::Authorizer",
        {
            "Type": "REQUEST",
            "AuthorizerResultTtlInSeconds": 0,
            "IdentitySource": "method.request.header.Authorization",
        },
    )


def test_every_route_needs_a_key_and_the_authorizer(template) -> None:
    resources = template.find_resources("AWS::ApiGateway::Resource")
    reference = next(
        k for k, r in resources.items() if r["Properties"]["PathPart"] == "openapi.json"
    )
    all_methods = template.find_resources("AWS::ApiGateway::Method")
    open_methods = {
        k: m for k, m in all_methods.items() if m["Properties"]["ResourceId"] == {"Ref": reference}
    }
    # Only the reference document is open, and only to GET (FR-011-11).
    assert [m["Properties"]["HttpMethod"] for m in open_methods.values()] == ["GET"]
    assert [m["Properties"]["AuthorizationType"] for m in open_methods.values()] == ["NONE"]
    methods = {k: m for k, m in all_methods.items() if k not in open_methods}
    assert methods
    for method in methods.values():
        props = method["Properties"]
        assert props["AuthorizationType"] == "CUSTOM"
        assert props["ApiKeyRequired"] is True
        assert props["Integration"]["Type"] == "AWS_PROXY"
    parts = {
        r["Properties"]["PathPart"]
        for r in template.find_resources("AWS::ApiGateway::Resource").values()
    }
    assert parts == {
        "v1",
        "{proxy+}",
        "locations",
        "users",
        "departments",
        "audits",
        "actions",
        "schedules",
        "occurrences",
        "reporting",
        "openapi.json",
    }
    # 8 paths with a method on the path and on {proxy+}, except /v1/reporting itself.
    assert len(methods) == 15


def test_default_usage_plan_by_its_fixed_name(template) -> None:
    template.has_resource_properties(
        "AWS::ApiGateway::UsagePlan",
        {
            "UsagePlanName": "getaudits-dev-public",
            "Throttle": {"RateLimit": 10, "BurstLimit": 20},
            "Quota": {"Limit": 100000, "Period": "DAY"},
        },
    )


def test_refusals_use_the_getaudits_error_shape(template) -> None:
    responses = {
        r["Properties"]["ResponseType"]: r["Properties"]
        for r in template.find_resources("AWS::ApiGateway::GatewayResponse").values()
    }
    assert {k: v["StatusCode"] for k, v in responses.items()} == {
        "ACCESS_DENIED": "401",
        "UNAUTHORIZED": "401",
        "THROTTLED": "429",
        "QUOTA_EXCEEDED": "429",
        "DEFAULT_5XX": "502",
    }
    assert {
        k: v.get("ResponseParameters", {}).get("gatewayresponse.header.Retry-After")
        for k, v in responses.items()
        if v["StatusCode"] == "429"
    } == {"THROTTLED": "'1'", "QUOTA_EXCEEDED": "'3600'"}
    denied = responses["ACCESS_DENIED"]["ResponseTemplates"]["application/json"]
    assert json.loads(denied.replace("$context.", "context."))["error"]["code"] == (
        "context.authorizer.reason"
    )


def test_functions_run_each_service_image_as_its_app_role(template) -> None:
    found = functions(template)
    assert set(found) == {
        "getaudits-dev-public-authorizer",
        *(f"getaudits-dev-public-{s}-public" for s in SERVICES),
    }
    for service in SERVICES:
        props = found[f"getaudits-dev-public-{service}-public"]
        code = json.dumps(props["Code"])
        assert f"{service}-tag" in code
        assert props["ImageConfig"]["Command"][1] == f"getaudits_{service}.public_main:app"
        assert props["VpcConfig"]["SubnetIds"]
        database = json.dumps(props["Environment"]["Variables"]["GETAUDITS_DATABASE_URL"])
        assert f"{service}_app" in database
    authorizer = found["getaudits-dev-public-authorizer"]
    assert authorizer["ImageConfig"]["Command"][1] == "getaudits_platform.authorizer_main:app"
    env = authorizer["Environment"]["Variables"]
    assert (env["GETAUDITS_ACCESS_SIGNER"], env["AWS_LWA_PASS_THROUGH_PATH"]) == ("kms", "/events")


def test_resolving_services_are_wired(template) -> None:
    found = functions(template)
    env = {name: props["Environment"]["Variables"] for name, props in found.items()}
    assert "GETAUDITS_PLATFORM_FUNCTION" in env["getaudits-dev-public-actions-public"]
    schedules = env["getaudits-dev-public-schedules-public"]
    assert {"GETAUDITS_PLATFORM_FUNCTION", "GETAUDITS_AUDITS_FUNCTION"} <= set(schedules)
    assert "GETAUDITS_SCHEDULES_FUNCTION" in env["getaudits-dev-public-analytics-public"]
    assert env["getaudits-dev-public-platform-public"]["GETAUDITS_IDENTITY"] == "cognito"
    policies = json.dumps(template.find_resources("AWS::IAM::Policy"))
    assert policies.count("lambda:InvokeFunction") >= 4
    assert "kms:Sign" in policies
    assert "cognito-idp:AdminCreateUser" in policies


def test_alarms_and_access_logs(template) -> None:
    alarms = template.find_resources("AWS::CloudWatch::Alarm")
    metrics = sorted(a["Properties"]["MetricName"] for a in alarms.values())
    assert metrics == ["5XXError"] + ["Throttles"] * 6
    template.has_resource_properties(
        "AWS::ApiGateway::Stage",
        {"StageName": "api", "AccessLogSetting": assertions.Match.object_like({})},
    )


def test_platform_adds_keys_to_the_plan_by_name(app) -> None:
    platform = template_of(app, "platform")
    api = functions(platform)["getaudits-dev-platform-api"]
    assert api["Environment"]["Variables"]["GETAUDITS_PUBLIC_API_USAGE_PLAN"] == (
        "getaudits-dev-public"
    )
    policies = json.dumps(platform.find_resources("AWS::IAM::Policy"))
    for action in ("apigateway:GET", "apigateway:POST", "apigateway:PATCH"):
        assert action in policies
    # No reference from the platform stack to the public-api stack (no cycle).
    assert "public-api" not in json.dumps(platform.to_json()).replace("getaudits-dev-public", "")
