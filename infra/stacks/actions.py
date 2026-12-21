"""`actions` stack: the actions service of one stage (006 T7, T28; plan A1, A3, A10 to A13).

Built from the shared ServiceStack, with a relay for `action.*` events and a consumer for
`audit.submitted`, `audit.reopened` and `audit.archived`. It adds:

- the private evidence bucket: the browser posts files straight to it with a presigned form
  from the API, so CORS allows POST from the site's own origin only; files the API marks removed
  are tagged `state=removed` and expire 30 days later (plan A11);
- the reminders sweeper, every 15 minutes (`reminders_app.py`; plan A13);
- the action schedules sweeper, every 15 minutes (`schedules_app.py`; 009 plan A14);
- the HMAC key for third-party sign-in codes, a generated secret resolved into the API's
  environment at deploy time like the database password (plan A12; 001 plan A28);
- invoke on the platform internal function for the API, the consumer (places, people and custom
  fields; plan A3) and the action schedules sweeper (009 plan A14), and email from the one sender
  for the API (third-party codes; plan A19).
"""

from __future__ import annotations

from aws_cdk import CfnOutput, Duration, RemovalPolicy
from aws_cdk import aws_s3 as s3
from aws_cdk import aws_secretsmanager as secretsmanager
from constructs import Construct

from stacks.base import BaseStack
from stacks.email import EmailStack
from stacks.events import EventsStack
from stacks.platform import PlatformStack
from stacks.service import ServiceStack


def private_upload_bucket(scope: Construct, construct_id: str, site: str) -> s3.Bucket:
    """A private, encrypted, TLS-only bucket the browser posts to from the site only."""
    return s3.Bucket(
        scope,
        construct_id,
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
                id="removed-files",
                tag_filters={"state": "removed"},
                expiration=Duration.days(30),
            ),
            s3.LifecycleRule(
                id="incomplete-uploads",
                abort_incomplete_multipart_upload_after=Duration.days(1),
            ),
        ],
    )


def generated_key(scope: Construct, construct_id: str, name: str, description: str):
    """A random 64-character key in Secrets Manager; returns the secret and its value reference."""
    secret = secretsmanager.Secret(
        scope,
        construct_id,
        secret_name=name,
        description=description,
        generate_secret_string=secretsmanager.SecretStringGenerator(
            exclude_punctuation=True, password_length=64
        ),
    )
    return secret, secret.secret_value.unsafe_unwrap()


class ActionsStack(ServiceStack):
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
        site = f"https://{base.distribution.distribution_domain_name}"
        super().__init__(
            scope,
            construct_id,
            base=base,
            stage=stage,
            service="actions",
            image_tag=image_tag,
            repository=base.actions_repository,
            proxy_group=base.actions_proxy_group,
            api_environment={"GETAUDITS_ACCESS_JWKS_URL": platform.access_keys_url},
            **kwargs,
        )
        self.add_relay(events.topic)
        consumer = self.add_consumer(events.queues["actions"])
        self.add_sweeper("reminders", "reminders_app")
        schedules = self.add_sweeper("schedules", "schedules_app")
        # The snapshot that replays every action into analytics (007 T4, T22).
        self.add_internal()

        self.files_bucket = private_upload_bucket(self, "EvidenceBucket", site)
        self.api_function.add_environment(
            "GETAUDITS_ACTION_FILES_BUCKET", self.files_bucket.bucket_name
        )
        self.files_bucket.grant_put(self.api_function)
        self.files_bucket.grant_read(self.api_function)
        self.files_bucket.grant_delete(self.api_function)
        # The media gallery's links to evidence (`media_link`, 009 T7) are signed by the internal
        # function's own role.
        self.internal_function.add_environment(
            "GETAUDITS_ACTION_FILES_BUCKET", self.files_bucket.bucket_name
        )
        self.files_bucket.grant_read(self.internal_function)

        _, third_party = generated_key(
            self,
            "ThirdPartySecret",
            f"getaudits-{stage}-actions-third-party",
            "HMAC key for third-party sign-in codes (006 plan A12)",
        )
        self.api_function.add_environment("GETAUDITS_THIRD_PARTY_SECRET", third_party)

        self.use_internal(
            platform.internal_function,
            "GETAUDITS_PLATFORM_FUNCTION",
            [self.api_function, consumer, schedules],
        )
        self.use_email(email, [self.api_function])
        CfnOutput(self, "EvidenceBucketName", value=self.files_bucket.bucket_name)
