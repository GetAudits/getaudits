"""`email` stack: outgoing email of one stage (006 T28; plan A19; FR-006-37; BR-006-07).

The SES configuration set every GetAudits email is sent with, and the SNS topic its events go to
(delivery, bounce, complaint, reject, rendering failure); the notifications stack reads that
topic through a queue into its SES events function (`ses_app.py`), which updates the delivery
log and suppresses bounced addresses for 30 days.

The sender comes from context `email_sender` (an address in a domain the product owner
controls). With it, the stack adds the SES email identity; SES then mails a confirmation link to
that address, and the account must leave the SES sandbox before mail reaches other people
(runbook). Without it there is no identity, the services get no sender setting and run with
email not configured: notices still reach the in-app inbox and the delivery log records the
email as not sent.

A separate stack because both the actions service (third-party codes) and the notifications
service send email, and neither should depend on the other's stack.
"""

from __future__ import annotations

from aws_cdk import CfnOutput, Stack
from aws_cdk import aws_ses as ses
from aws_cdk import aws_sns as sns
from constructs import Construct

EVENTS = [
    ses.EmailSendingEvent.DELIVERY,
    ses.EmailSendingEvent.BOUNCE,
    ses.EmailSendingEvent.COMPLAINT,
    ses.EmailSendingEvent.REJECT,
    ses.EmailSendingEvent.RENDERING_FAILURE,
]


class EmailStack(Stack):
    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        stage: str,
        sender: str | None = None,
        **kwargs,
    ) -> None:
        super().__init__(scope, construct_id, **kwargs)
        self.sender = sender or None
        self.events_topic = sns.Topic(
            self,
            "EventsTopic",
            topic_name=f"getaudits-{stage}-email-events",
            display_name="GetAudits email events",
            enforce_ssl=True,
        )
        self.configuration_set = ses.ConfigurationSet(
            self,
            "ConfigurationSet",
            configuration_set_name=f"getaudits-{stage}",
            tls_policy=ses.ConfigurationSetTlsPolicy.REQUIRE,
        )
        self.configuration_set.add_event_destination(
            "ToTopic",
            destination=ses.EventDestination.sns_topic(self.events_topic),
            events=EVENTS,
        )
        self.configuration_set_name = self.configuration_set.configuration_set_name
        self.configuration_set_arn = self.format_arn(
            service="ses",
            resource="configuration-set",
            resource_name=self.configuration_set_name,
        )
        self.identity_arn = ""
        if self.sender:
            ses.EmailIdentity(
                self,
                "Sender",
                identity=ses.Identity.email(self.sender),
                configuration_set=self.configuration_set,
            )
            self.identity_arn = self.format_arn(
                service="ses", resource="identity", resource_name=self.sender
            )
        CfnOutput(self, "ConfigurationSetName", value=self.configuration_set_name)
        CfnOutput(self, "EventsTopicArn", value=self.events_topic.topic_arn)
