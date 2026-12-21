"""005 T17 (plan A10, AWS resources): the `audits` stack and its attachments bucket."""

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


@pytest.fixture(scope="module")
def app():
    return build_app(CONTEXT)


@pytest.fixture(scope="module")
def template(app) -> assertions.Template:
    return assertions.Template.from_stack(app.node.find_child("getaudits-dev-audits"))


def functions(template: assertions.Template) -> dict[str, dict]:
    found = template.find_resources("AWS::Lambda::Function")
    return {r["Properties"]["FunctionName"]: r["Properties"] for r in found.values()}


def test_audits_image_tag_is_required() -> None:
    context = {k: v for k, v in CONTEXT.items() if k != "audits_image_tag"}
    with pytest.raises(ValueError, match="audits_image_tag"):
        build_app(context)


def test_api_migration_relay_and_consumer_run_the_audits_image(template) -> None:
    found = functions(template)
    assert set(found) == {
        "getaudits-dev-audits-api",
        "getaudits-dev-audits-migrate",
        "getaudits-dev-audits-relay",
        "getaudits-dev-audits-consumer",
        "getaudits-dev-audits-internal",  # 006 T28
    }
    for props in found.values():
        assert "audits-tag" in json.dumps(props["Code"])
        assert props["VpcConfig"]["SubnetIds"]


def test_attachments_bucket_is_private_encrypted_and_tls_only(template) -> None:
    template.has_resource_properties(
        "AWS::S3::Bucket",
        {
            "PublicAccessBlockConfiguration": {
                "BlockPublicAcls": True,
                "BlockPublicPolicy": True,
                "IgnorePublicAcls": True,
                "RestrictPublicBuckets": True,
            },
            "BucketEncryption": {
                "ServerSideEncryptionConfiguration": [
                    {"ServerSideEncryptionByDefault": {"SSEAlgorithm": "AES256"}}
                ]
            },
        },
    )
    policy = json.dumps(template.find_resources("AWS::S3::BucketPolicy"))
    assert "aws:SecureTransport" in policy


def test_removed_files_expire_after_thirty_days(template) -> None:
    bucket = next(iter(template.find_resources("AWS::S3::Bucket").values()))["Properties"]
    rules = bucket["LifecycleConfiguration"]["Rules"]
    removed = next(r for r in rules if r.get("TagFilters"))
    assert removed["TagFilters"] == [{"Key": "state", "Value": "removed"}]
    assert removed["ExpirationInDays"] == 30
    assert any(r.get("AbortIncompleteMultipartUpload") for r in rules)


def test_browser_may_post_uploads_only_from_the_site(template, app) -> None:
    bucket = next(iter(template.find_resources("AWS::S3::Bucket").values()))["Properties"]
    (rule,) = bucket["CorsConfiguration"]["CorsRules"]
    assert rule["AllowedMethods"] == ["POST"]
    origin = json.dumps(rule["AllowedOrigins"])
    assert "*" not in origin.replace('"*"', "")
    assert "DomainName" in origin  # the base stack's CloudFront domain, not a wildcard


def test_api_knows_the_bucket_and_may_read_write_and_tag(template) -> None:
    api = functions(template)["getaudits-dev-audits-api"]
    env = api["Environment"]["Variables"]
    assert "GETAUDITS_AUDIT_FILES_BUCKET" in env
    assert "GETAUDITS_ACCESS_JWKS_URL" in env
    assert "GETAUDITS_LOCAL_BLOBS_DIR" not in env
    policies = json.dumps(template.find_resources("AWS::IAM::Policy"))
    for action in ("s3:PutObject", "s3:GetObject*", "s3:DeleteObject*", "s3:PutObjectTagging"):
        assert action in policies


def test_base_routes_audits_api_once_its_domain_is_known() -> None:
    app = build_app({**CONTEXT, "audits_api_domain": "abc.execute-api.test-region-1.amazonaws.com"})
    base = assertions.Template.from_stack(app.node.find_child("getaudits-dev-base"))
    dist = json.dumps(base.find_resources("AWS::CloudFront::Distribution"))
    assert "/api/audits/*" in dist
    assert "abc.execute-api.test-region-1.amazonaws.com" in dist
    repos = base.find_resources("AWS::ECR::Repository")
    assert "getaudits-dev-audits" in {r["Properties"]["RepositoryName"] for r in repos.values()}


def reads_files(template: assertions.Template, function_name: str) -> bool:
    """009 T7: the function's own role may read the files bucket (it signs links to them)."""
    found = template.find_resources("AWS::Lambda::Function")
    [props] = [
        r["Properties"] for r in found.values() if r["Properties"]["FunctionName"] == function_name
    ]
    role = props["Role"]["Fn::GetAtt"][0]
    policies = template.find_resources("AWS::IAM::Policy").values()
    return any(
        {"Ref": role} in p["Properties"]["Roles"] and "s3:GetObject*" in json.dumps(p)
        for p in policies
    )


def test_api_reads_governance_from_the_platform_internal_function(template) -> None:
    """009 T15 (plan A10): only the API calls the platform's `governance`."""
    api = functions(template)["getaudits-dev-audits-api"]
    assert "GETAUDITS_PLATFORM_FUNCTION" in api["Environment"]["Variables"]
    relay = functions(template)["getaudits-dev-audits-relay"]
    assert "GETAUDITS_PLATFORM_FUNCTION" not in relay["Environment"]["Variables"]


def test_internal_function_signs_links_to_the_files_for_the_gallery(template) -> None:
    internal = functions(template)["getaudits-dev-audits-internal"]
    assert "GETAUDITS_AUDIT_FILES_BUCKET" in internal["Environment"]["Variables"]
    assert reads_files(template, "getaudits-dev-audits-internal")
