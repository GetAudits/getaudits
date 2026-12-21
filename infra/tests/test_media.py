"""009 T10 (plan A1, A7, A8, AWS resources): the `media` stack. Synth only, never deployed."""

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
    return assertions.Template.from_stack(app.node.find_child("getaudits-dev-media"))


def functions(template: assertions.Template) -> dict[str, dict]:
    found = template.find_resources("AWS::Lambda::Function")
    return {r["Properties"]["FunctionName"]: r["Properties"] for r in found.values()}


def test_media_image_tag_is_required() -> None:
    context = {k: v for k, v in CONTEXT.items() if k != "media_image_tag"}
    with pytest.raises(ValueError, match="media_image_tag"):
        build_app(context)


def test_every_function_runs_the_media_image(template) -> None:
    found = functions(template)
    assert set(found) == {
        "getaudits-dev-media-api",
        "getaudits-dev-media-migrate",
        "getaudits-dev-media-relay",
        "getaudits-dev-media-consumer",
    }
    for props in found.values():
        assert "media-tag" in json.dumps(props["Code"])
        assert props["VpcConfig"]["SubnetIds"]


def test_consumer_reads_the_media_queue_and_the_relay_runs_every_minute(template) -> None:
    mappings = template.find_resources("AWS::Lambda::EventSourceMapping")
    assert len(mappings) == 1
    props = next(iter(mappings.values()))["Properties"]
    assert props["FunctionResponseTypes"] == ["ReportBatchItemFailures"]
    rules = {
        r["Properties"]["ScheduleExpression"]
        for r in template.find_resources("AWS::Events::Rule").values()
    }
    assert rules == {"rate(1 minute)"}


def test_api_and_consumer_reach_audits_and_actions_and_the_reports_bucket(template) -> None:
    found = functions(template)
    for name in ("getaudits-dev-media-api", "getaudits-dev-media-consumer"):
        env = found[name]["Environment"]["Variables"]
        for setting in (
            "GETAUDITS_AUDITS_FUNCTION",
            "GETAUDITS_ACTIONS_FUNCTION",
            "GETAUDITS_MEDIA_FILES_BUCKET",
        ):
            assert setting in env, (name, setting)
    assert (
        "GETAUDITS_ACCESS_JWKS_URL" in found["getaudits-dev-media-api"]["Environment"]["Variables"]
    )
    policies = json.dumps(template.find_resources("AWS::IAM::Policy"))
    assert "lambda:InvokeFunction" in policies
    assert "s3:PutObject" in policies
    assert "s3:DeleteObject" not in policies


def test_reports_bucket_is_private_and_drops_reports_after_30_days(template) -> None:
    [bucket] = template.find_resources("AWS::S3::Bucket").values()
    props = bucket["Properties"]
    assert props["PublicAccessBlockConfiguration"]["BlockPublicAcls"] is True
    assert "CorsConfiguration" not in props
    rules = {r["Id"]: r for r in props["LifecycleConfiguration"]["Rules"]}
    assert rules["media-reports"]["ExpirationInDays"] == 30
    assert rules["incomplete-uploads"]["AbortIncompleteMultipartUpload"]["DaysAfterInitiation"] == 1
    assert bucket["DeletionPolicy"] == "Retain"


def test_base_routes_media_api_once_its_domain_is_known() -> None:
    app = build_app({**CONTEXT, "media_api_domain": "mdx.execute-api.test-region-1.amazonaws.com"})
    base = assertions.Template.from_stack(app.node.find_child("getaudits-dev-base"))
    dist = json.dumps(base.find_resources("AWS::CloudFront::Distribution"))
    assert "/api/media/*" in dist
    assert "mdx.execute-api.test-region-1.amazonaws.com" in dist
    repos = base.find_resources("AWS::ECR::Repository")
    assert "getaudits-dev-media" in {r["Properties"]["RepositoryName"] for r in repos.values()}
