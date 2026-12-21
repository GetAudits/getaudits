"""`copilot` stack: the copilot service of one stage (010 T10; plan A2, A8, A13, AWS resources).

Built from the shared ServiceStack, with:

- the API on a function URL that streams its responses, so answers show as they are written and
  a model call may take longer than an HTTP API's 30 seconds (plan change in T10);
- a relay for its outbox: `ai.setting_changed` (the platform keeps the switch for the menu),
  `ai.allowance_warning` (the notifications service sends the email) and the activity log;
- the private uploads bucket for Convert document: the browser posts to it from the site only,
  and anything left under `uploads/` expires after a day (plan A8);
- a sweeper once a day: conversations untouched for 90 days, and the files of expired
  conversions (010 T8);
- invoke on the analytics internal function for Copilot's read tools (plan A13);
- `bedrock-mantle:CreateInference` in the AI region only, and an explicit deny on calls with a
  Bedrock API key (`bedrock-mantle:CallWithBearerToken`), so only the function's role is used.

Context: `ai_region` (where the model runs; default the stack's region), `ai_model` and
`ai_monthly_tokens` (the tenant allowance). No region or model is written here.
"""

from __future__ import annotations

from aws_cdk import CfnOutput, Duration, RemovalPolicy
from aws_cdk import aws_iam as iam
from aws_cdk import aws_s3 as s3
from constructs import Construct

from stacks.analytics import AnalyticsStack
from stacks.base import BaseStack
from stacks.events import EventsStack
from stacks.platform import PlatformStack
from stacks.service import ServiceStack

UPLOADS_PREFIX = "uploads/"
SWEEP_MINUTES = 24 * 60


class CopilotStack(ServiceStack):
    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        base: BaseStack,
        platform: PlatformStack,
        analytics: AnalyticsStack,
        events: EventsStack,
        stage: str,
        image_tag: str,
        ai_region: str | None = None,
        ai_model: str | None = None,
        ai_monthly_tokens: str | None = None,
        **kwargs,
    ) -> None:
        ai = {
            "GETAUDITS_AI_BACKEND": "bedrock",
            **({"GETAUDITS_AI_REGION": ai_region} if ai_region else {}),
            **({"GETAUDITS_AI_MODEL": ai_model} if ai_model else {}),
            **({"GETAUDITS_AI_MONTHLY_TOKENS": ai_monthly_tokens} if ai_monthly_tokens else {}),
        }
        super().__init__(
            scope,
            construct_id,
            base=base,
            stage=stage,
            service="copilot",
            image_tag=image_tag,
            repository=base.copilot_repository,
            proxy_group=base.copilot_proxy_group,
            api_environment={"GETAUDITS_ACCESS_JWKS_URL": platform.access_keys_url, **ai},
            streaming=True,
            **kwargs,
        )
        site = f"https://{base.distribution.distribution_domain_name}"
        self.uploads_bucket = s3.Bucket(
            self,
            "UploadsBucket",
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
                    id="copilot-uploads", prefix=UPLOADS_PREFIX, expiration=Duration.days(1)
                ),
                s3.LifecycleRule(
                    id="incomplete-uploads",
                    abort_incomplete_multipart_upload_after=Duration.days(1),
                ),
            ],
        )
        bucket = {"GETAUDITS_UPLOADS_BUCKET": self.uploads_bucket.bucket_name}
        api = self.api_function
        api.add_environment("GETAUDITS_UPLOADS_BUCKET", self.uploads_bucket.bucket_name)
        # The API signs the browser's upload form, reads the file to convert it and deletes it
        # once the conversion is done (plan A8).
        self.uploads_bucket.grant_put(api)
        self.uploads_bucket.grant_read(api)
        self.uploads_bucket.grant_delete(api)

        self.add_relay(events.topic)
        sweeper = self.add_sweeper("sweeper", "sweeper_app", bucket, minutes=SWEEP_MINUTES)
        self.uploads_bucket.grant_delete(sweeper)

        self.use_internal(analytics.internal_function, "GETAUDITS_ANALYTICS_FUNCTION", [api])

        # Model calls: the role may run inference in the AI region only. The service's model
        # ARN format is not in the AWS pages read for T1 (research R3), so the statement is
        # scoped to the region and account; the runbook checks it before AI is turned on.
        api.add_to_role_policy(
            iam.PolicyStatement(
                actions=["bedrock-mantle:CreateInference"],
                resources=[
                    self.format_arn(
                        service="bedrock-mantle", region=ai_region or self.region, resource="*"
                    )
                ],
            )
        )
        api.add_to_role_policy(
            iam.PolicyStatement(
                effect=iam.Effect.DENY,
                actions=["bedrock-mantle:CallWithBearerToken"],
                resources=["*"],
            )
        )
        CfnOutput(self, "UploadsBucketName", value=self.uploads_bucket.bucket_name)
