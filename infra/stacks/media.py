"""`media` stack: the media service of one stage (009 T10; plan A1, A7, A8, AWS resources).

Built from the shared ServiceStack, with:

- a relay for `media.report_requested` (plan A8);
- a consumer for `media.added`, `media.removed` and `media.report_requested`: it keeps the
  gallery index and makes media reports (plan A7, A8);
- the private media reports bucket: report PDFs expire after 30 days (lifecycle rule, plan A8;
  the report row stays and shows as expired). Links to them are 5 minute presigned GETs signed
  by the API's role; the bucket takes no uploads from browsers, so it has no CORS rule.

The API and the consumer invoke the audits and actions internal functions for short links to
their files (`media_link`); this service never reads their buckets (plan A7).
"""

from __future__ import annotations

from aws_cdk import CfnOutput, Duration, RemovalPolicy
from aws_cdk import aws_s3 as s3
from constructs import Construct

from stacks.actions import ActionsStack
from stacks.audits import AuditsStack
from stacks.base import BaseStack
from stacks.events import EventsStack
from stacks.platform import PlatformStack
from stacks.service import ServiceStack

REPORT_DAYS = 30


class MediaStack(ServiceStack):
    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        base: BaseStack,
        platform: PlatformStack,
        audits: AuditsStack,
        actions: ActionsStack,
        events: EventsStack,
        stage: str,
        image_tag: str,
        **kwargs,
    ) -> None:
        super().__init__(
            scope,
            construct_id,
            base=base,
            stage=stage,
            service="media",
            image_tag=image_tag,
            repository=base.media_repository,
            proxy_group=base.media_proxy_group,
            api_environment={"GETAUDITS_ACCESS_JWKS_URL": platform.access_keys_url},
            **kwargs,
        )
        self.reports_bucket = s3.Bucket(
            self,
            "ReportsBucket",
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
            encryption=s3.BucketEncryption.S3_MANAGED,
            enforce_ssl=True,
            removal_policy=RemovalPolicy.RETAIN,
            lifecycle_rules=[
                s3.LifecycleRule(id="media-reports", expiration=Duration.days(REPORT_DAYS)),
                s3.LifecycleRule(
                    id="incomplete-uploads",
                    abort_incomplete_multipart_upload_after=Duration.days(1),
                ),
            ],
        )
        self.add_relay(events.topic)
        consumer = self.add_consumer(events.queues["media"])
        for function in (self.api_function, consumer):
            function.add_environment(
                "GETAUDITS_MEDIA_FILES_BUCKET", self.reports_bucket.bucket_name
            )
        # The consumer writes report PDFs; the API reads them for links. Nothing is deleted
        # by either: the lifecycle rule removes old reports.
        self.reports_bucket.grant_put(consumer)
        self.reports_bucket.grant_read(self.api_function)
        callers = [self.api_function, consumer]
        self.use_internal(audits.internal_function, "GETAUDITS_AUDITS_FUNCTION", callers)
        self.use_internal(actions.internal_function, "GETAUDITS_ACTIONS_FUNCTION", callers)
        CfnOutput(self, "ReportsBucketName", value=self.reports_bucket.bucket_name)
