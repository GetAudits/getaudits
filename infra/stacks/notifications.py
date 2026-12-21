"""`notifications` stack: the notifications service of one stage (006 T24, T28; plan A13, A18
to A20).

Built from the shared ServiceStack, with a consumer for `report.ready`, `action.changed`,
`occurrence.changed` and `audit.submitted`, and a relay whose events feed the audit trail (009
T16). It adds:

- the SES events function (`ses_app.py`): the email stack's events topic feeds a queue here
  (dead-letter queue after 5 receives, with an alarm), and the function updates the delivery log
  and suppresses bounced addresses (FR-006-37; BR-006-07);
- the sweeper, every 15 minutes (`sweeper_app.py`; plan A13): old in-app items, overdue and
  escalation notices;
- the webhook sweeper, every minute (`webhooks_app.py`; 009 plan A15), and the generated key
  that seals webhook secrets, for it and the API;
- invoke on the platform internal function for the API, consumer and both sweepers (recipients
  are resolved at send time; plan A20), email from the one sender for the same four, and the
  site address that links in emails start with.
"""

from __future__ import annotations

from aws_cdk import CfnOutput, Duration
from aws_cdk import aws_cloudwatch as cloudwatch
from aws_cdk import aws_lambda_event_sources as event_sources
from aws_cdk import aws_secretsmanager as secretsmanager
from aws_cdk import aws_sns_subscriptions as subscriptions
from aws_cdk import aws_sqs as sqs
from constructs import Construct

from stacks.base import BaseStack
from stacks.email import EmailStack
from stacks.events import CONSUMER_TIMEOUT, MAX_RECEIVES, EventsStack
from stacks.platform import PlatformStack
from stacks.service import ServiceStack


class NotificationsStack(ServiceStack):
    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        base: BaseStack,
        platform: PlatformStack,
        events: EventsStack,
        email: EmailStack,
        stage: str,
        image_tag: str,
        **kwargs,
    ) -> None:
        super().__init__(
            scope,
            construct_id,
            base=base,
            stage=stage,
            service="notifications",
            image_tag=image_tag,
            repository=base.notifications_repository,
            proxy_group=base.notifications_proxy_group,
            api_environment={"GETAUDITS_ACCESS_JWKS_URL": platform.access_keys_url},
            **kwargs,
        )
        site = {"GETAUDITS_PUBLIC_ORIGIN": f"https://{base.distribution.distribution_domain_name}"}
        consumer = self.add_consumer(events.queues["notifications"])
        # 009 T16: its activity log feeds the audit trail through its outbox.
        self.add_relay(events.topic)
        for name, value in site.items():
            consumer.add_environment(name, value)
        sweeper = self.add_sweeper("sweeper", "sweeper_app", site)
        # 009 T25, T27: webhook secrets are sealed under this key; the webhook sweeper sends due
        # deliveries every minute through the NAT, so each first try comes within a minute.
        key = secretsmanager.Secret(
            self,
            "WebhookKey",
            secret_name=f"getaudits-{stage}-notifications-webhook-key",
            description="AES key for webhook secrets, 64 hex characters (009 plan A15)",
            generate_secret_string=secretsmanager.SecretStringGenerator(
                password_length=64,
                exclude_uppercase=True,
                exclude_punctuation=True,
                include_space=False,
                exclude_characters="ghijklmnopqrstuvwxyz",
            ),
        )
        webhook_key = {"GETAUDITS_WEBHOOK_KEY": key.secret_value.unsafe_unwrap()}
        webhooks = self.add_sweeper("webhooks", "webhooks_app", {**site, **webhook_key}, minutes=1)
        self.api_function.add_environment(
            "GETAUDITS_WEBHOOK_KEY", webhook_key["GETAUDITS_WEBHOOK_KEY"]
        )
        senders = [self.api_function, consumer, sweeper, webhooks]
        self.use_internal(platform.internal_function, "GETAUDITS_PLATFORM_FUNCTION", senders)
        self.use_email(email, senders)

        dead = sqs.Queue(
            self,
            "SesEventsDeadLetters",
            queue_name=f"getaudits-{stage}-notifications-ses-dead",
            encryption=sqs.QueueEncryption.SQS_MANAGED,
            enforce_ssl=True,
            retention_period=Duration.days(14),
        )
        queue = sqs.Queue(
            self,
            "SesEventsQueue",
            queue_name=f"getaudits-{stage}-notifications-ses",
            encryption=sqs.QueueEncryption.SQS_MANAGED,
            enforce_ssl=True,
            visibility_timeout=Duration.seconds(CONSUMER_TIMEOUT.to_seconds() * 6),
            retention_period=Duration.days(4),
            dead_letter_queue=sqs.DeadLetterQueue(queue=dead, max_receive_count=MAX_RECEIVES),
        )
        email.events_topic.add_subscription(
            subscriptions.SqsSubscription(queue, raw_message_delivery=True)
        )
        ses_function = self._event_function("Ses", "ses", "ses_app", {})
        ses_function.add_event_source(
            event_sources.SqsEventSource(queue, batch_size=10, report_batch_item_failures=True)
        )
        cloudwatch.Alarm(
            self,
            "SesEventsDeadLetterAlarm",
            alarm_description=(
                f"Email events reached the dead-letter queue after {MAX_RECEIVES} tries; see the "
                "notifications ses function's log, fix the cause, then move them back."
            ),
            metric=dead.metric_approximate_number_of_messages_visible(
                period=Duration.minutes(5), statistic="Maximum"
            ),
            threshold=0,
            evaluation_periods=1,
            comparison_operator=cloudwatch.ComparisonOperator.GREATER_THAN_THRESHOLD,
            treat_missing_data=cloudwatch.TreatMissingData.NOT_BREACHING,
        )
        CfnOutput(self, "SesEventsDeadLetterQueueUrl", value=dead.queue_url)
