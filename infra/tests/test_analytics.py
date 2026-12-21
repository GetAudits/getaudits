"""007 T22 (plan, AWS resources): the `analytics` stack, moved forward into T8 so the events
stack's analytics queue always has a consumer. Synth only, never deployed."""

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


def template_of(app, name: str) -> assertions.Template:
    return assertions.Template.from_stack(app.node.find_child(f"getaudits-dev-{name}"))


@pytest.fixture(scope="module")
def template(app) -> assertions.Template:
    return template_of(app, "analytics")


def functions(template: assertions.Template) -> dict[str, dict]:
    found = template.find_resources("AWS::Lambda::Function")
    return {r["Properties"]["FunctionName"]: r["Properties"] for r in found.values()}


def test_analytics_image_tag_is_required() -> None:
    context = {k: v for k, v in CONTEXT.items() if k != "analytics_image_tag"}
    with pytest.raises(ValueError, match="analytics_image_tag"):
        build_app(context)


def test_api_migration_and_consumer_run_the_analytics_image(template) -> None:
    found = functions(template)
    assert set(found) == {
        "getaudits-dev-analytics-api",
        "getaudits-dev-analytics-migrate",
        "getaudits-dev-analytics-consumer",
        "getaudits-dev-analytics-relay",  # 009 T16: the audit trail feed
        "getaudits-dev-analytics-internal",  # 010 T10: Copilot's read tools
    }
    for props in found.values():
        assert "analytics-tag" in json.dumps(props["Code"])
        assert props["VpcConfig"]["SubnetIds"]


def test_consumer_reads_the_analytics_queue(template) -> None:
    mappings = template.find_resources("AWS::Lambda::EventSourceMapping")
    assert len(mappings) == 1
    props = next(iter(mappings.values()))["Properties"]
    assert props["BatchSize"] == 10
    assert props["FunctionResponseTypes"] == ["ReportBatchItemFailures"]


def test_api_checks_access_grants_and_knows_each_internal_function(template) -> None:
    found = functions(template)
    api = found["getaudits-dev-analytics-api"]["Environment"]["Variables"]
    assert "GETAUDITS_ACCESS_JWKS_URL" in api
    for setting in (
        "GETAUDITS_AUDITS_FUNCTION",
        "GETAUDITS_ACTIONS_FUNCTION",
        "GETAUDITS_SCHEDULES_FUNCTION",
        "GETAUDITS_PLATFORM_FUNCTION",
        "GETAUDITS_FORMS_FUNCTION",  # configuration health (009 T12)
    ):
        assert setting in api
    consumer = found["getaudits-dev-analytics-consumer"]["Environment"]["Variables"]
    assert "GETAUDITS_AUDITS_FUNCTION" in consumer


def test_schedules_and_actions_have_internal_functions(app) -> None:
    assert "getaudits-dev-schedules-internal" in functions(template_of(app, "schedules"))
    assert "getaudits-dev-actions-internal" in functions(template_of(app, "actions"))
    # 009 T12: forms lists published checklists for configuration health.
    assert "getaudits-dev-forms-internal" in functions(template_of(app, "forms"))


def test_base_routes_analytics_api_once_its_domain_is_known() -> None:
    app = build_app(
        {**CONTEXT, "analytics_api_domain": "xyz.execute-api.test-region-1.amazonaws.com"}
    )
    base = assertions.Template.from_stack(app.node.find_child("getaudits-dev-base"))
    dist = json.dumps(base.find_resources("AWS::CloudFront::Distribution"))
    assert "/api/analytics/*" in dist
    assert "xyz.execute-api.test-region-1.amazonaws.com" in dist
    repos = base.find_resources("AWS::ECR::Repository")
    assert "getaudits-dev-analytics" in {r["Properties"]["RepositoryName"] for r in repos.values()}


def test_migration_function_can_run_the_backfill(template) -> None:
    """007 T15, plan A15: `{"op": "backfill"}` runs as the app role through the proxy and reads
    the audits and actions internal functions; the owner connection stays for migrations."""
    migrate = functions(template)["getaudits-dev-analytics-migrate"]["Environment"]["Variables"]
    for setting in (
        "GETAUDITS_MIGRATION_DATABASE_URL",
        "GETAUDITS_DATABASE_URL",
        "GETAUDITS_AUDITS_FUNCTION",
        "GETAUDITS_ACTIONS_FUNCTION",
    ):
        assert setting in migrate
    rules = template.find_resources("AWS::EC2::SecurityGroupIngress")
    assert any(
        "analytics backfill" in r["Properties"].get("Description", "") for r in rules.values()
    )
