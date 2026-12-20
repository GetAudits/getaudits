"""009 T6 (plan A1, A5, A6, AWS resources): the `workflows` stack. Synth only, never deployed."""

from __future__ import annotations

import json

import pytest
from app import build_app
from aws_cdk import assertions

from .test_analytics import CONTEXT


@pytest.fixture(scope="module")
def app():
    return build_app(CONTEXT)


@pytest.fixture(scope="module")
def template(app) -> assertions.Template:
    return assertions.Template.from_stack(app.node.find_child("getaudits-dev-workflows"))


def functions(template: assertions.Template) -> dict[str, dict]:
    found = template.find_resources("AWS::Lambda::Function")
    return {r["Properties"]["FunctionName"]: r["Properties"] for r in found.values()}


def test_workflows_image_tag_is_required() -> None:
    context = {k: v for k, v in CONTEXT.items() if k != "workflows_image_tag"}
    with pytest.raises(ValueError, match="workflows_image_tag"):
        build_app(context)


def test_every_function_runs_the_workflows_image(template) -> None:
    found = functions(template)
    assert set(found) == {
        "getaudits-dev-workflows-api",
        "getaudits-dev-workflows-migrate",
        "getaudits-dev-workflows-relay",
        "getaudits-dev-workflows-consumer",
        "getaudits-dev-workflows-sweeper",
    }
    for props in found.values():
        assert "workflows-tag" in json.dumps(props["Code"])
        assert props["VpcConfig"]["SubnetIds"]
    sweeper = json.dumps(found["getaudits-dev-workflows-sweeper"]["ImageConfig"])
    assert "getaudits_workflows.sweeper_app:app" in sweeper


def test_consumer_reads_the_workflows_queue_and_relay_and_sweeper_run_on_a_schedule(
    template,
) -> None:
    mappings = template.find_resources("AWS::Lambda::EventSourceMapping")
    assert len(mappings) == 1
    props = next(iter(mappings.values()))["Properties"]
    assert props["FunctionResponseTypes"] == ["ReportBatchItemFailures"]
    rules = {
        r["Properties"]["ScheduleExpression"]
        for r in template.find_resources("AWS::Events::Rule").values()
    }
    assert rules == {"rate(1 minute)", "rate(15 minutes)"}


def test_api_and_consumer_reach_the_platform_and_the_api_signs_signature_uploads(template) -> None:
    found = functions(template)
    api = found["getaudits-dev-workflows-api"]["Environment"]["Variables"]
    for setting in (
        "GETAUDITS_ACCESS_JWKS_URL",
        "GETAUDITS_PLATFORM_FUNCTION",
        "GETAUDITS_WORKFLOW_FILES_BUCKET",
    ):
        assert setting in api
    consumer = found["getaudits-dev-workflows-consumer"]["Environment"]["Variables"]
    assert "GETAUDITS_PLATFORM_FUNCTION" in consumer


def test_signatures_bucket_is_private_takes_posts_from_the_site_only_and_keeps_signatures(
    template,
) -> None:
    [bucket] = template.find_resources("AWS::S3::Bucket").values()
    props = bucket["Properties"]
    assert props["PublicAccessBlockConfiguration"]["BlockPublicAcls"] is True
    [cors] = props["CorsConfiguration"]["CorsRules"]
    assert cors["AllowedMethods"] == ["POST"]
    assert "Fn::Join" in json.dumps(cors["AllowedOrigins"]) or cors["AllowedOrigins"] != ["*"]
    [rule] = props["LifecycleConfiguration"]["Rules"]
    assert "ExpirationInDays" not in rule
    assert rule["AbortIncompleteMultipartUpload"]["DaysAfterInitiation"] == 1
    assert bucket["DeletionPolicy"] == "Retain"


def test_base_routes_workflows_api_once_its_domain_is_known() -> None:
    app = build_app(
        {**CONTEXT, "workflows_api_domain": "wfx.execute-api.test-region-1.amazonaws.com"}
    )
    base = assertions.Template.from_stack(app.node.find_child("getaudits-dev-base"))
    dist = json.dumps(base.find_resources("AWS::CloudFront::Distribution"))
    assert "/api/workflows/*" in dist
    assert "wfx.execute-api.test-region-1.amazonaws.com" in dist
    repos = base.find_resources("AWS::ECR::Repository")
    assert "getaudits-dev-workflows" in {r["Properties"]["RepositoryName"] for r in repos.values()}
