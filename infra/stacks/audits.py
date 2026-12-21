"""`audits` stack: the audits service of one stage (005 T17; plan A3, A4, A10, AWS resources).

Built from the shared ServiceStack, with a relay for `audit.*` events and a consumer for
`checklist.changed` and `occurrence.link_refused`. It adds the private attachments bucket: the
browser posts files straight to it with a presigned form from the API (5-minute links to read
them back), so CORS allows POST from the site's own origin only. Files the API marks removed are
tagged `state=removed` and expire 30 days later; incomplete uploads are cleaned after a day.
The internal function gives the reports service the submitted audit (006 T28, plan A3, A4).
"""

from __future__ import annotations

from aws_cdk import CfnOutput, Duration, RemovalPolicy
from aws_cdk import aws_s3 as s3
from constructs import Construct

from stacks.base import BaseStack
from stacks.events import EventsStack
from stacks.platform import PlatformStack
from stacks.service import ServiceStack


class AuditsStack(ServiceStack):
    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        base: BaseStack,
        platform: PlatformStack,
        events: EventsStack,
        stage: str,
        image_tag: str,
        **kwargs,
    ) -> None:
        site = f"https://{base.distribution.distribution_domain_name}"
        super().__init__(
            scope,
            construct_id,
            base=base,
            stage=stage,
            service="audits",
            image_tag=image_tag,
            repository=base.audits_repository,
            proxy_group=base.audits_proxy_group,
            api_environment={"GETAUDITS_ACCESS_JWKS_URL": platform.access_keys_url},
            **kwargs,
        )
        self.files_bucket = s3.Bucket(
            self,
            "AttachmentsBucket",
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
            encryption=s3.BucketEncryption.S3_MANAGED,
            enforce_ssl=True,
            removal_policy=RemovalPolicy.RETAIN,
            cors=[
                s3.CorsRule(
                    allowed_methods=[s3.HttpMethods.POST],
                    allowed_origins=[site],
                    allowed_headers=["*"],
                    max_age=3000,
                )
            ],
            lifecycle_rules=[
                s3.LifecycleRule(
                    id="removed-attachments",
                    tag_filters={"state": "removed"},
                    expiration=Duration.days(30),
                ),
                s3.LifecycleRule(
                    id="incomplete-uploads",
                    abort_incomplete_multipart_upload_after=Duration.days(1),
                ),
            ],
        )
        self.api_function.add_environment(
            "GETAUDITS_AUDIT_FILES_BUCKET", self.files_bucket.bucket_name
        )
        # Presigned POST and links are signed with the API's own role: put (with tagging for
        # removal), read for the content check and links, delete for refused files.
        self.files_bucket.grant_put(self.api_function)
        self.files_bucket.grant_read(self.api_function)
        self.files_bucket.grant_delete(self.api_function)

        self.add_relay(events.topic)
        self.add_consumer(events.queues["audits"])
        # The submitted audit a report is built from (006 plan A3, A4); reports may invoke it.
        self.add_internal()
        # Its links to stored files (reports' photos, the media gallery's `media_link`, 009 T7)
        # are signed with its own role, so it reads the bucket too.
        self.internal_function.add_environment(
            "GETAUDITS_AUDIT_FILES_BUCKET", self.files_bucket.bucket_name
        )
        self.files_bucket.grant_read(self.internal_function)
        # 009 T15 (plan A10): the API reads governance's location rules at start and submit.
        self.use_internal(
            platform.internal_function, "GETAUDITS_PLATFORM_FUNCTION", [self.api_function]
        )
        CfnOutput(self, "AttachmentsBucketName", value=self.files_bucket.bucket_name)
