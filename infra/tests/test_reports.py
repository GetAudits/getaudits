"""006 T18 (plan A1, A14, AWS resources): the `reports` stack, moved forward from T28 so the
events stack's reports queue always has a consumer. Synth only, never deployed."""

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
    return assertions.Template.from_stack(app.node.find_child("getaudits-dev-reports"))


def functions(template: assertions.Template) -> dict[str, dict]:
    found = template.find_resources("AWS::Lambda::Function")
    return {r["Properties"]["FunctionName"]: r["Properties"] for r in found.values()}


def test_reports_image_tag_is_required() -> None:
    context = {k: v for k, v in CONTEXT.items() if k != "reports_image_tag"}
    with pytest.raises(ValueError, match="reports_image_tag"):
        build_app(context)


def test_api_migration_relay_and_consumer_run_the_reports_image(template) -> None:
    found = functions(template)
    assert set(found) == {
        "getaudits-dev-reports-api",
        "getaudits-dev-reports-migrate",
        "getaudits-dev-reports-relay",
        "getaudits-dev-reports-consumer",
    }
    for props in found.values():
        assert "reports-tag" in json.dumps(props["Code"])
        assert props["VpcConfig"]["SubnetIds"]


def test_consumer_reads_the_reports_queue(template) -> None:
    mappings = template.find_resources("AWS::Lambda::EventSourceMapping")
    assert len(mappings) == 1
    props = next(iter(mappings.values()))["Properties"]
    assert props["BatchSize"] == 10
    assert props["FunctionResponseTypes"] == ["ReportBatchItemFailures"]


def test_api_checks_access_grants_with_platform_keys(template) -> None:
    api = functions(template)["getaudits-dev-reports-api"]
    assert "GETAUDITS_ACCESS_JWKS_URL" in api["Environment"]["Variables"]


def test_base_routes_reports_api_once_its_domain_is_known() -> None:
    app = build_app(
        {**CONTEXT, "reports_api_domain": "xyz.execute-api.test-region-1.amazonaws.com"}
    )
    base = assertions.Template.from_stack(app.node.find_child("getaudits-dev-base"))
    dist = json.dumps(base.find_resources("AWS::CloudFront::Distribution"))
    assert "/api/reports/*" in dist
    assert "xyz.execute-api.test-region-1.amazonaws.com" in dist
    repos = base.find_resources("AWS::ECR::Repository")
    assert "getaudits-dev-reports" in {r["Properties"]["RepositoryName"] for r in repos.values()}
