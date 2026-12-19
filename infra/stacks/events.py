"""`events` stack: the event backbone of one stage (005 T17; plan A1, A3, A4; ADR-002 rule 2).

One SNS topic, `getaudits-<stage>-events`, that every producing service's relay publishes to with
the event kind as a message attribute. Per consuming service an SQS queue with a dead-letter queue
(after 5 receives) and a subscription whose filter policy is built from
`getaudits_shared.events.ROUTES`, the same table the local relay uses, so the two cannot drift.
A message on a dead-letter queue raises an alarm. Delivery is at least once; each consumer
records event ids in its inbox, so a repeat does nothing.
"""

from __future__ import annotations

from aws_cdk import CfnOutput, Duration, Stack
from aws_cdk import aws_cloudwatch as cloudwatch
from aws_cdk import aws_sns as sns
from aws_cdk import aws_sns_subscriptions as subscriptions
from aws_cdk import aws_sqs as sqs
from constructs import Construct
from getaudits_shared.events import SERVICES, kinds_for

# The consumer function's timeout; a queue's visibility timeout is six times it (AWS guidance
# for Lambda event sources), so a message is not handed out again while a batch still runs.
CONSUMER_TIMEOUT = Duration.seconds(60)
MAX_RECEIVES = 5


class EventsStack(Stack):
    def __init__(self, scope: Construct, construct_id: str, *, stage: str, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)
        self.topic = sns.Topic(
            self,
            "Topic",
            topic_name=f"getaudits-{stage}-events",
            display_name="GetAudits events",
            enforce_ssl=True,
        )
        self.queues: dict[str, sqs.Queue] = {}
        for service in SERVICES:
            title = service.capitalize()
            dead = sqs.Queue(
                self,
                f"{title}DeadLetters",
                queue_name=f"getaudits-{stage}-{service}-events-dead",
                encryption=sqs.QueueEncryption.SQS_MANAGED,
                enforce_ssl=True,
                retention_period=Duration.days(14),
            )
            queue = sqs.Queue(
                self,
                f"{title}Queue",
                queue_name=f"getaudits-{stage}-{service}-events",
                encryption=sqs.QueueEncryption.SQS_MANAGED,
                enforce_ssl=True,
                visibility_timeout=Duration.seconds(CONSUMER_TIMEOUT.to_seconds() * 6),
                retention_period=Duration.days(4),
                dead_letter_queue=sqs.DeadLetterQueue(queue=dead, max_receive_count=MAX_RECEIVES),
            )
            self.topic.add_subscription(
                subscriptions.SqsSubscription(
                    queue,
                    raw_message_delivery=True,
                    filter_policy={
                        "kind": sns.SubscriptionFilter.string_filter(allowlist=kinds_for(service))
                    },
                )
            )
            cloudwatch.Alarm(
                self,
                f"{title}DeadLetterAlarm",
                alarm_description=(
                    f"Events for {service} reached the dead-letter queue after {MAX_RECEIVES} "
                    "tries; see the consumer function's log, fix the cause, then move them back."
                ),
                metric=dead.metric_approximate_number_of_messages_visible(
                    period=Duration.minutes(5), statistic="Maximum"
                ),
                threshold=0,
                evaluation_periods=1,
                comparison_operator=cloudwatch.ComparisonOperator.GREATER_THAN_THRESHOLD,
                treat_missing_data=cloudwatch.TreatMissingData.NOT_BREACHING,
            )
            self.queues[service] = queue
            CfnOutput(self, f"{title}DeadLetterQueueUrl", value=dead.queue_url)
        CfnOutput(self, "TopicArn", value=self.topic.topic_arn)
