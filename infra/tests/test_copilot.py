"""010 T10 (plan A2, A8, A13, AWS resources): the `copilot` stack and the analytics internal
function for Copilot's read tools. Synth only, never deployed."""

from __future__ import annotations

import json

import pytest
from app import build_app
from aws_cdk import assertions

from .test_analytics import CONTEXT

AI_REGION = "test-region-2"


@pytest.fixture(scope="module")
def app():
    return build_app({**CONTEXT, "ai_region": AI_REGION, "ai_monthly_tokens": "500000"})


@pytest.fixture(scope="module")
def template(app) -> assertions.Template:
    return assertions.Template.from_stack(app.node.find_child("getaudits-dev-copilot"))


def functions(template: assertions.Template) -> dict[str, dict]:
    found = template.find_resources("AWS::Lambda::Function")
    return {r["Properties"]["FunctionName"]: r["Properties"] for r in found.values()}


def api_env(template: assertions.Template) -> dict:
    return functions(template)["getaudits-dev-copilot-api"]["Environment"]["Variables"]


def test_copilot_image_tag_is_required() -> None:
    context = {k: v for k, v in CONTEXT.items() if k != "copilot_image_tag"}
    with pytest.raises(ValueError, match="copilot_image_tag"):
        build_app(context)


def test_every_function_runs_the_copilot_image(template) -> None:
    found = functions(template)
    assert set(found) == {
        "getaudits-dev-copilot-api",
        "getaudits-dev-copilot-migrate",
        "getaudits-dev-copilot-relay",
        "getaudits-dev-copilot-sweeper",
    }
    for props in found.values():
        assert "copilot-tag" in json.dumps(props["Code"])
        assert props["VpcConfig"]["SubnetIds"]


def test_api_streams_through_a_function_url_with_room_for_a_model_call(template) -> None:
    props = functions(template)["getaudits-dev-copilot-api"]
    assert props["Timeout"] == 300
    assert props["Environment"]["Variables"]["AWS_LWA_INVOKE_MODE"] == "response_stream"
    [url] = template.find_resources("AWS::Lambda::Url").values()
    assert url["Properties"]["InvokeMode"] == "RESPONSE_STREAM"
    # The app checks every token itself, as behind the other services' HTTP APIs.
    assert url["Properties"]["AuthType"] == "NONE"
    assert not template.find_resources("AWS::ApiGatewayV2::Api")


def test_api_runs_the_model_from_context_and_reads_analytics(template) -> None:
    env = api_env(template)
    assert env["GETAUDITS_AI_BACKEND"] == "bedrock"
    assert env["GETAUDITS_AI_REGION"] == AI_REGION
    assert env["GETAUDITS_AI_MONTHLY_TOKENS"] == "500000"
    assert "GETAUDITS_AI_MODEL" not in env  # the service's default model
    for setting in (
        "GETAUDITS_ACCESS_JWKS_URL",
        "GETAUDITS_ANALYTICS_FUNCTION",
        "GETAUDITS_UPLOADS_BUCKET",
    ):
        assert setting in env, setting


def test_without_ai_region_the_model_runs_in_the_stage_region() -> None:
    app = build_app(CONTEXT)
    template = assertions.Template.from_stack(app.node.find_child("getaudits-dev-copilot"))
    assert "GETAUDITS_AI_REGION" not in api_env(template)
    policies = json.dumps(template.find_resources("AWS::IAM::Policy"))
    assert ":bedrock-mantle:test-region-1:" in policies


def test_model_access_is_inference_in_the_ai_region_only_and_never_by_api_key(template) -> None:
    statements = [
        s
        for policy in template.find_resources("AWS::IAM::Policy").values()
        for s in policy["Properties"]["PolicyDocument"]["Statement"]
        if "bedrock-mantle" in json.dumps(s["Action"])
    ]
    allow = [s for s in statements if s["Effect"] == "Allow"]
    deny = [s for s in statements if s["Effect"] == "Deny"]
    assert [s["Action"] for s in allow] == ["bedrock-mantle:CreateInference"]
    assert f":bedrock-mantle:{AI_REGION}:" in json.dumps(allow[0]["Resource"])
    assert [s["Action"] for s in deny] == ["bedrock-mantle:CallWithBearerToken"]
    assert deny[0]["Resource"] == "*"


def test_uploads_bucket_is_private_takes_posts_from_the_site_and_drops_files_after_a_day(
    template,
) -> None:
    [bucket] = template.find_resources("AWS::S3::Bucket").values()
    props = bucket["Properties"]
    assert props["PublicAccessBlockConfiguration"]["BlockPublicAcls"] is True
    [cors] = props["CorsConfiguration"]["CorsRules"]
    assert cors["AllowedMethods"] == ["POST"]
    assert "*" not in cors["AllowedOrigins"]
    rules = {r["Id"]: r for r in props["LifecycleConfiguration"]["Rules"]}
    assert rules["copilot-uploads"]["Prefix"] == "uploads/"
    assert rules["copilot-uploads"]["ExpirationInDays"] == 1
    assert rules["incomplete-uploads"]["AbortIncompleteMultipartUpload"]["DaysAfterInitiation"] == 1
    assert bucket["DeletionPolicy"] == "Retain"


def test_sweeper_runs_once_a_day_and_the_relay_every_minute(template) -> None:
    rules = {
        r["Properties"]["ScheduleExpression"]
        for r in template.find_resources("AWS::Events::Rule").values()
    }
    assert rules == {"rate(1 minute)", "rate(1 day)"}
    env = functions(template)["getaudits-dev-copilot-sweeper"]["Environment"]["Variables"]
    assert "GETAUDITS_UPLOADS_BUCKET" in env
    assert not template.find_resources("AWS::Lambda::EventSourceMapping")


def test_analytics_internal_function_checks_grants_and_only_copilot_invokes_it(app) -> None:
    analytics = assertions.Template.from_stack(app.node.find_child("getaudits-dev-analytics"))
    found = {
        r["Properties"]["FunctionName"]: r["Properties"]
        for r in analytics.find_resources("AWS::Lambda::Function").values()
    }
    env = found["getaudits-dev-analytics-internal"]["Environment"]["Variables"]
    for setting in (
        "GETAUDITS_ACCESS_JWKS_URL",
        "GETAUDITS_PLATFORM_FUNCTION",
        "GETAUDITS_SCHEDULES_FUNCTION",
    ):
        assert setting in env, setting
    assert env["AWS_LWA_PASS_THROUGH_PATH"] == "/invoke"
    # Invoke on it is granted to the copilot API's role only.
    callers = []
    for name in ("analytics", "copilot", "media", "reports", "public-api"):
        stack = assertions.Template.from_stack(app.node.find_child(f"getaudits-dev-{name}"))
        for policy in stack.find_resources("AWS::IAM::Policy").values():
            text = json.dumps(policy["Properties"]["PolicyDocument"])
            # Another stack reaches the function through the analytics stack's exports.
            if (
                "lambda:InvokeFunction" in text
                and "getaudits-dev-analytics:" in text
                and ("InternalFunction" in text)
            ):
                callers.append(name)
    assert callers == ["copilot"]


def test_base_routes_copilot_once_its_domain_is_known_and_waits_longer() -> None:
    domain = "abc.lambda-url.test-region-1.on.aws"
    app = build_app({**CONTEXT, "copilot_api_domain": domain})
    base = assertions.Template.from_stack(app.node.find_child("getaudits-dev-base"))
    [dist] = base.find_resources("AWS::CloudFront::Distribution").values()
    config = dist["Properties"]["DistributionConfig"]
    paths = {b["PathPattern"] for b in config["CacheBehaviors"]}
    assert "/api/copilot/*" in paths
    origins = {o["DomainName"]: o for o in config["Origins"] if isinstance(o["DomainName"], str)}
    assert origins[domain]["CustomOriginConfig"]["OriginReadTimeout"] == 60
    repos = base.find_resources("AWS::ECR::Repository")
    assert "getaudits-dev-copilot" in {r["Properties"]["RepositoryName"] for r in repos.values()}
