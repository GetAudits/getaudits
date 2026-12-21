"""006 T24 (plan A18 to A20, AWS resources): the `notifications` stack, moved forward from T28
so the events stack's notifications queue always has a consumer. Synth only, never deployed."""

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
    return assertions.Template.from_stack(app.node.find_child("getaudits-dev-notifications"))


def functions(template: assertions.Template) -> dict[str, dict]:
    found = template.find_resources("AWS::Lambda::Function")
    return {r["Properties"]["FunctionName"]: r["Properties"] for r in found.values()}


def test_notifications_image_tag_is_required() -> None:
    context = {k: v for k, v in CONTEXT.items() if k != "notifications_image_tag"}
    with pytest.raises(ValueError, match="notifications_image_tag"):
        build_app(context)


def test_api_migration_and_consumer_run_the_notifications_image(template) -> None:
    found = functions(template)
    assert set(found) == {
        "getaudits-dev-notifications-api",
        "getaudits-dev-notifications-migrate",
        "getaudits-dev-notifications-consumer",
        "getaudits-dev-notifications-sweeper",  # 006 T28
        "getaudits-dev-notifications-ses",
        "getaudits-dev-notifications-relay",  # 009 T16: the audit trail feed
        "getaudits-dev-notifications-webhooks",  # 009 T27: webhook deliveries
    }
    for props in found.values():
        assert "notifications-tag" in json.dumps(props["Code"])
        assert props["VpcConfig"]["SubnetIds"]
    consumer = found["getaudits-dev-notifications-consumer"]
    assert consumer["ImageConfig"]["Command"][1] == "getaudits_notifications.consumer_app:app"


def test_consumer_reads_the_notifications_queue(template) -> None:
    mappings = template.find_resources("AWS::Lambda::EventSourceMapping")
    assert len(mappings) == 2  # domain events and, since T28, SES events
    for mapping in mappings.values():
        assert mapping["Properties"]["FunctionResponseTypes"] == ["ReportBatchItemFailures"]


def test_api_checks_access_grants_with_platform_keys(template) -> None:
    api = functions(template)["getaudits-dev-notifications-api"]
    assert "GETAUDITS_ACCESS_JWKS_URL" in api["Environment"]["Variables"]


def test_base_routes_notifications_api_once_its_domain_is_known() -> None:
    domain = "abc.execute-api.test-region-1.amazonaws.com"
    app = build_app({**CONTEXT, "notifications_api_domain": domain})
    base = assertions.Template.from_stack(app.node.find_child("getaudits-dev-base"))
    dist = json.dumps(base.find_resources("AWS::CloudFront::Distribution"))
    assert "/api/notifications/*" in dist and domain in dist
    repos = json.dumps(base.find_resources("AWS::ECR::Repository"))
    assert "getaudits-dev-notifications" in repos
