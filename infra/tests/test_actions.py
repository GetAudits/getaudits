"""006 T7 (plan A1, A3, AWS resources): the `actions` stack, moved forward from T28 so the
events stack's actions queue always has a consumer. Synth only, never deployed."""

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
    return assertions.Template.from_stack(app.node.find_child("getaudits-dev-actions"))


def functions(template: assertions.Template) -> dict[str, dict]:
    found = template.find_resources("AWS::Lambda::Function")
    return {r["Properties"]["FunctionName"]: r["Properties"] for r in found.values()}


def test_actions_image_tag_is_required() -> None:
    context = {k: v for k, v in CONTEXT.items() if k != "actions_image_tag"}
    with pytest.raises(ValueError, match="actions_image_tag"):
        build_app(context)


def test_api_migration_relay_and_consumer_run_the_actions_image(template) -> None:
    found = functions(template)
    assert set(found) == {
        "getaudits-dev-actions-api",
        "getaudits-dev-actions-migrate",
        "getaudits-dev-actions-relay",
        "getaudits-dev-actions-consumer",
        "getaudits-dev-actions-reminders",  # 006 T28
        "getaudits-dev-actions-internal",  # 007 T22: the snapshot for the analytics backfill
        "getaudits-dev-actions-schedules",  # 009 T27: action schedules
    }
    for props in found.values():
        assert "actions-tag" in json.dumps(props["Code"])
        assert props["VpcConfig"]["SubnetIds"]


def test_consumer_reads_the_actions_queue(template) -> None:
    mappings = template.find_resources("AWS::Lambda::EventSourceMapping")
    assert len(mappings) == 1
    props = next(iter(mappings.values()))["Properties"]
    assert props["BatchSize"] == 10
    assert props["FunctionResponseTypes"] == ["ReportBatchItemFailures"]


def test_api_checks_access_grants_with_platform_keys(template) -> None:
    api = functions(template)["getaudits-dev-actions-api"]
    assert "GETAUDITS_ACCESS_JWKS_URL" in api["Environment"]["Variables"]


def test_base_routes_actions_api_once_its_domain_is_known() -> None:
    app = build_app(
        {**CONTEXT, "actions_api_domain": "xyz.execute-api.test-region-1.amazonaws.com"}
    )
    base = assertions.Template.from_stack(app.node.find_child("getaudits-dev-base"))
    dist = json.dumps(base.find_resources("AWS::CloudFront::Distribution"))
    assert "/api/actions/*" in dist
    assert "xyz.execute-api.test-region-1.amazonaws.com" in dist
    repos = base.find_resources("AWS::ECR::Repository")
    assert "getaudits-dev-actions" in {r["Properties"]["RepositoryName"] for r in repos.values()}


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


def test_internal_function_signs_links_to_the_files_for_the_gallery(template) -> None:
    internal = functions(template)["getaudits-dev-actions-internal"]
    assert "GETAUDITS_ACTION_FILES_BUCKET" in internal["Environment"]["Variables"]
    assert reads_files(template, "getaudits-dev-actions-internal")
