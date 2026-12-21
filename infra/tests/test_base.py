"""Task T27 (FR-001-16): the CDK app and the `base` stack, checked with template assertions.

The region below is a made-up name: tests never use a real region, and the app takes the region
only from context (plan A5).
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from app import build_app
from aws_cdk import assertions

REGION = "test-region-1"


def base_template(stage: str = "dev", **context: str) -> assertions.Template:
    app = build_app(
        {
            "stage": stage,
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
            **context,
        }
    )
    return assertions.Template.from_stack(app.node.find_child(f"getaudits-{stage}-base"))


@pytest.fixture(scope="module")
def template() -> assertions.Template:
    return base_template()


def test_both_stages_synthesise() -> None:
    for stage in ("dev", "pilot"):
        assembly = build_app(
            {
                "stage": stage,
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
        ).synth()
        assert assembly.get_stack_by_name(f"getaudits-{stage}-base").template


def test_region_comes_only_from_context() -> None:
    with pytest.raises(ValueError, match="region"):
        build_app(
            {
                "stage": "dev",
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
        )


def test_unknown_stage_is_refused() -> None:
    with pytest.raises(ValueError, match="stage"):
        build_app(
            {
                "stage": "prod",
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
        )


def test_base_stack_has_termination_protection() -> None:
    app = build_app(
        {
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
    )
    stack = app.node.find_child("getaudits-dev-base")
    assert stack.termination_protection is True
    assert stack.region == REGION


def test_vpc_has_one_nat_gateway(template: assertions.Template) -> None:
    template.resource_count_is("AWS::EC2::NatGateway", 1)


def test_aurora_is_serverless_v2_from_half_an_acu(template: assertions.Template) -> None:
    template.has_resource_properties(
        "AWS::RDS::DBCluster",
        {
            "Engine": "aurora-postgresql",
            "StorageEncrypted": True,
            "ServerlessV2ScalingConfiguration": {"MinCapacity": 0.5},
        },
    )
    template.has_resource("AWS::RDS::DBCluster", {"DeletionPolicy": "Snapshot"})


def test_cognito_client_uses_code_flow_with_pkce_and_no_secret(
    template: assertions.Template,
) -> None:
    template.has_resource_properties(
        "AWS::Cognito::UserPoolClient",
        {
            "GenerateSecret": False,
            "AllowedOAuthFlows": ["code"],
            "AllowedOAuthFlowsUserPoolClient": True,
        },
    )
    template.has_resource_properties(
        "AWS::Cognito::UserPool",
        {"AdminCreateUserConfig": {"AllowAdminCreateUserOnly": True}},
    )


def test_invitation_email_and_seven_day_temporary_password(template: assertions.Template) -> None:
    """002 T11 (FR-002-07): invited people get a GetAudits email; the password lasts 7 days."""
    pool = next(iter(template.find_resources("AWS::Cognito::UserPool").values()))["Properties"]
    assert pool["Policies"]["PasswordPolicy"]["TemporaryPasswordValidityDays"] == 7
    invite = pool["AdminCreateUserConfig"]
    assert invite["AllowAdminCreateUserOnly"] is True
    template_text = invite["InviteMessageTemplate"]
    assert "GetAudits" in template_text["EmailSubject"]
    assert "{username}" in template_text["EmailMessage"]
    assert "{####}" in template_text["EmailMessage"]
    assert "7 days" in template_text["EmailMessage"]


def test_pre_token_trigger_adds_the_tenant_claim(template: assertions.Template) -> None:
    template.has_resource_properties(
        "AWS::Cognito::UserPool",
        {
            "LambdaConfig": {
                "PreTokenGenerationConfig": {"LambdaVersion": "V2_0"},
            },
            "Schema": assertions.Match.array_with(
                [assertions.Match.object_like({"Name": "tenant_id", "Mutable": False})]
            ),
        },
    )


def test_web_bucket_is_private_behind_origin_access_control(
    template: assertions.Template,
) -> None:
    template.has_resource_properties(
        "AWS::S3::Bucket",
        {
            "PublicAccessBlockConfiguration": {
                "BlockPublicAcls": True,
                "BlockPublicPolicy": True,
                "IgnorePublicAcls": True,
                "RestrictPublicBuckets": True,
            }
        },
    )
    template.resource_count_is("AWS::CloudFront::OriginAccessControl", 1)


def _behaviours(template: assertions.Template) -> dict[str, dict]:
    dist = next(iter(template.find_resources("AWS::CloudFront::Distribution").values()))
    config = dist["Properties"]["DistributionConfig"]
    return {b["PathPattern"]: b for b in config.get("CacheBehaviors", [])}


def _cache_policy(template: assertions.Template, behaviour: dict) -> dict:
    ref = behaviour["CachePolicyId"]
    if isinstance(ref, dict) and "Ref" in ref:
        return template.find_resources("AWS::CloudFront::CachePolicy")[ref["Ref"]]["Properties"]
    return {"Managed": ref}


def test_remotes_json_is_never_cached_long(template: assertions.Template) -> None:
    behaviours = _behaviours(template)
    policy = _cache_policy(template, behaviours["/remotes.json"])["CachePolicyConfig"]
    assert policy["MinTTL"] == 0
    assert policy["DefaultTTL"] == 0


def test_versioned_remote_files_cache_long(template: assertions.Template) -> None:
    behaviours = _behaviours(template)
    policy = _cache_policy(template, behaviours["/remotes/*"])
    # Managed "CachingOptimized" policy id.
    assert policy == {"Managed": "658327ea-f89d-4fab-a63d-7e88639e58f6"}


def test_api_behaviour_only_when_the_platform_api_is_known() -> None:
    assert "/api/platform/*" not in _behaviours(base_template())
    with_api = _behaviours(base_template(platform_api_domain="abc123.execute-api.example.test"))
    api = with_api["/api/platform/*"]
    # Managed "CachingDisabled" policy id; every method allowed.
    assert api["CachePolicyId"] == "4135ea2d-6df8-44a3-9df3-4b5a84be39ad"
    assert "POST" in api["AllowedMethods"]


def test_app_routes_fall_back_to_the_page_shell(template: assertions.Template) -> None:
    template.resource_count_is("AWS::CloudFront::Function", 1)


# Any real AWS region name, for example the London one, written here without the literal.
REGION_LITERAL = re.compile(
    r"\b(us|eu|ap|sa|ca|me|af|il|mx)-(north|south|east|west|central|northeast|southeast|"
    r"northwest|southwest)-\d\b"
)


def test_no_region_literal_in_infra_or_services() -> None:
    root = Path(__file__).resolve().parents[2]
    found = []
    for folder in ("infra", "services"):
        for path in (root / folder).rglob("*.py"):
            if ".venv" in path.parts or "cdk.out" in path.parts:
                continue
            rel = path.relative_to(root)
            text = path.read_text(encoding="utf-8")
            found += [f"{rel}: {m.group(0)}" for m in REGION_LITERAL.finditer(text)]
    assert not found, found
