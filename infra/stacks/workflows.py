"""`workflows` stack: the workflows service of one stage (009 T6; plan A1, A5, A6, AWS resources).

Built from the shared ServiceStack, with:

- a relay for `approval.started` and `approval.decided` (plan A2);
- a consumer for `audit.submitted`, `audit.reopened`, `audit.archived` and `action.changed`,
  which starts and cancels approvals (plan A2, A4);
- the overdue sweeper, every 15 minutes (plan A6);
- the private signatures bucket: the browser posts each signature straight to it with a
  presigned form from the API (5-minute links to read them back; plan A5), so CORS allows POST
  from the site's own origin only. Signatures are kept with their approval: nothing expires
  but incomplete uploads, cleaned after a day.

The API and the consumer invoke the platform internal function for the submitter and the
approvers of a level (plan A4).
"""

from __future__ import annotations

from aws_cdk import CfnOutput, Duration, RemovalPolicy
from aws_cdk import aws_s3 as s3
from constructs import Construct

from stacks.base import BaseStack
from stacks.events import EventsStack
from stacks.platform import PlatformStack
from stacks.service import ServiceStack


class WorkflowsStack(ServiceStack):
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
            service="workflows",
            image_tag=image_tag,
            repository=base.workflows_repository,
            proxy_group=base.workflows_proxy_group,
            api_environment={"GETAUDITS_ACCESS_JWKS_URL": platform.access_keys_url},
            **kwargs,
        )
        self.signatures_bucket = s3.Bucket(
            self,
            "SignaturesBucket",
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
                    id="incomplete-uploads",
                    abort_incomplete_multipart_upload_after=Duration.days(1),
                ),
            ],
        )
        self.api_function.add_environment(
            "GETAUDITS_WORKFLOW_FILES_BUCKET", self.signatures_bucket.bucket_name
        )
        # Presigned POST and links are signed with the API's own role: put, and read for the
        # decision's check of the uploaded signature and for links. Nothing is deleted.
        self.signatures_bucket.grant_put(self.api_function)
        self.signatures_bucket.grant_read(self.api_function)

        self.add_relay(events.topic)
        consumer = self.add_consumer(events.queues["workflows"])
        self.add_sweeper("sweeper", "sweeper_app")
        self.use_internal(
            platform.internal_function,
            "GETAUDITS_PLATFORM_FUNCTION",
            [self.api_function, consumer],
        )
        CfnOutput(self, "SignaturesBucketName", value=self.signatures_bucket.bucket_name)
