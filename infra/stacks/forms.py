"""`forms` stack: the forms service of one stage (003 T16, plan A11; 008 T11).

Built from the shared ServiceStack, with a relay that publishes its outbox (005 T17). The API
verifies the platform's access grants with the public keys the platform API publishes (ADR-005);
it never signs grants and never calls Cognito.

For template requests (008 plan A4 to A7) it adds:

- the private requests bucket: the browser posts a request's file straight to it with a
  presigned form from the API, so CORS allows POST from the site's own origin only; only the API
  knows the bucket and may put, read (first bytes, 5 minute links) and delete files;
- the support address from context `support_email` for the API (new request emails) and the
  migration function, which runs the support command (status emails); without it requests are
  saved and no email is sent;
- email from the one sender for the same two functions (006 plan A19);
- invoke on the platform internal function for the API, which marks get started done.

Its internal function (009 T12) lists published checklists for analytics configuration health.
"""

from __future__ import annotations

from aws_cdk import CfnOutput
from constructs import Construct

from stacks.actions import private_upload_bucket
from stacks.base import BaseStack
from stacks.email import EmailStack
from stacks.events import EventsStack
from stacks.platform import PlatformStack
from stacks.service import ServiceStack


class FormsStack(ServiceStack):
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
        support_email: str | None = None,
        **kwargs,
    ) -> None:
        site = f"https://{base.distribution.distribution_domain_name}"
        super().__init__(
            scope,
            construct_id,
            base=base,
            stage=stage,
            service="forms",
            image_tag=image_tag,
            repository=base.forms_repository,
            proxy_group=base.forms_proxy_group,
            api_environment={"GETAUDITS_ACCESS_JWKS_URL": platform.access_keys_url},
            **kwargs,
        )
        # Forms publishes `checklist.changed` (005 plan A6).
        self.add_relay(events.topic)
        # Published checklists for configuration health (009 T12, plan A9).
        self.add_internal()

        self.requests_bucket = private_upload_bucket(self, "RequestsBucket", site)
        self.api_function.add_environment(
            "GETAUDITS_TEMPLATE_REQUESTS_BUCKET", self.requests_bucket.bucket_name
        )
        self.requests_bucket.grant_put(self.api_function)
        self.requests_bucket.grant_read(self.api_function)
        self.requests_bucket.grant_delete(self.api_function)

        senders = [self.api_function, self.migrate_function]
        if support_email:
            for fn in senders:
                fn.add_environment("GETAUDITS_SUPPORT_EMAIL", support_email)
        self.use_email(email, senders)
        self.use_internal(
            platform.internal_function, "GETAUDITS_PLATFORM_FUNCTION", [self.api_function]
        )
        CfnOutput(self, "RequestsBucketName", value=self.requests_bucket.bucket_name)
