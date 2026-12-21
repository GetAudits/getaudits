"""005 T17 (plan A3, A4, AWS resources): the events stack, relays and consumers."""

from __future__ import annotations

import json

import pytest
from app import build_app
from aws_cdk import assertions
from getaudits_shared.events import SERVICES, kinds_for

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


def stack(app, name: str) -> assertions.Template:
    return assertions.Template.from_stack(app.node.find_child(f"getaudits-dev-{name}"))


def functions(template: assertions.Template) -> dict[str, dict]:
    found = template.find_resources("AWS::Lambda::Function")
    return {r["Properties"]["FunctionName"]: r["Properties"] for r in found.values()}


def test_one_topic_and_a_queue_with_dead_letter_queue_per_consumer(app) -> None:
    events = stack(app, "events")
    events.resource_count_is("AWS::SNS::Topic", 1)
    events.has_resource_properties("AWS::SNS::Topic", {"TopicName": "getaudits-dev-events"})
    queues = events.find_resources("AWS::SQS::Queue")
    names = {q["Properties"]["QueueName"] for q in queues.values()}
    assert names == {f"getaudits-dev-{s}-events" for s in SERVICES} | {
        f"getaudits-dev-{s}-events-dead" for s in SERVICES
    }
    for q in queues.values():
        props = q["Properties"]
        assert props["SqsManagedSseEnabled"] is True
        if not props["QueueName"].endswith("-dead"):
            assert props["RedrivePolicy"]["maxReceiveCount"] == 5
            # Six times the consumer's 60-second timeout (AWS guidance for event sources).
            assert props["VisibilityTimeout"] == 360


def test_each_subscription_filters_to_the_kinds_its_service_consumes(app) -> None:
    events = stack(app, "events")
    subs = events.find_resources("AWS::SNS::Subscription")
    assert len(subs) == len(SERVICES)
    policies = sorted(
        (json.dumps(s["Properties"]["FilterPolicy"], sort_keys=True), s["Properties"])
        for s in subs.values()
    )
    expected = sorted(json.dumps({"kind": kinds_for(s)}, sort_keys=True) for s in SERVICES)
    assert [p for p, _ in policies] == expected
    for _, props in policies:
        assert props["Protocol"] == "sqs"
        assert props["RawMessageDelivery"] is True


def test_dead_letter_queues_raise_an_alarm(app) -> None:
    events = stack(app, "events")
    alarms = events.find_resources("AWS::CloudWatch::Alarm")
    dead = [a for a in alarms.values() if "dead-letter" in a["Properties"]["AlarmDescription"]]
    assert len(dead) == len(SERVICES)
    for a in dead:
        assert a["Properties"]["MetricName"] == "ApproximateNumberOfMessagesVisible"
        assert a["Properties"]["Threshold"] == 0


@pytest.mark.parametrize("service", ["forms", "schedules", "audits"])
def test_every_producer_runs_its_relay_every_minute_with_publish_rights(app, service) -> None:
    template = stack(app, service)
    relay = functions(template)[f"getaudits-dev-{service}-relay"]
    assert relay["ImageConfig"]["Command"][1] == f"getaudits_{service}.relay_app:app"
    env = relay["Environment"]["Variables"]
    assert "GETAUDITS_EVENTS_TOPIC_ARN" in env
    assert env["AWS_LWA_PASS_THROUGH_PATH"] == "/events"
    assert f"{service}_app:" in json.dumps(env["GETAUDITS_DATABASE_URL"])
    template.has_resource_properties("AWS::Events::Rule", {"ScheduleExpression": "rate(1 minute)"})
    policies = json.dumps(template.find_resources("AWS::IAM::Policy"))
    assert "sns:Publish" in policies


@pytest.mark.parametrize("service", SERVICES)
def test_every_consumer_reads_its_queue_with_partial_batch_responses(app, service) -> None:
    template = stack(app, service)
    consumer = functions(template)[f"getaudits-dev-{service}-consumer"]
    assert consumer["ImageConfig"]["Command"][1] == f"getaudits_{service}.consumer_app:app"
    assert consumer["Timeout"] == 60
    assert consumer["Environment"]["Variables"]["AWS_LWA_PASS_THROUGH_PATH"] == "/events"
    template.has_resource_properties(
        "AWS::Lambda::EventSourceMapping",
        {"BatchSize": 10, "FunctionResponseTypes": ["ReportBatchItemFailures"]},
    )


def test_forms_produces_but_does_not_consume(app) -> None:
    names = set(functions(stack(app, "forms")))
    assert "getaudits-dev-forms-relay" in names
    assert "getaudits-dev-forms-consumer" not in names
