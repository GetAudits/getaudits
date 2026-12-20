"""`reports` stack: the reports service of one stage (006 T18, T28; plan A1, A3, A14 to A17).

Built from the shared ServiceStack, with a relay for `report.ready` and a consumer for
`audit.submitted`, `audit.reopened`, `audit.archived` and `action.changed`. It adds:

- the private reports bucket for PDFs and logos: the browser posts a logo straight to it with a
  presigned form from the API (CORS allows POST from the site only), and the consumer writes
  each PDF there (plan A16);
- the HMAC key for 7-day report links, a generated secret resolved into the API's and
  consumer's environment at deploy time (plan A17; 001 plan A28);
- invoke on the audits internal function (the submitted audit) and the platform internal
  function (the location's address) for the API and consumer (plan A3, A4).
"""

from __future__ import annotations

from aws_cdk import CfnOutput
from constructs import Construct

from stacks.actions import generated_key, private_upload_bucket
from stacks.audits import AuditsStack
from stacks.base import BaseStack
from stacks.events import EventsStack
from stacks.platform import PlatformStack
from stacks.service import ServiceStack


class ReportsStack(ServiceStack):
    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        base: BaseStack,
        platform: PlatformStack,
        audits: AuditsStack,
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
            service="reports",
            image_tag=image_tag,
            repository=base.reports_repository,
            proxy_group=base.reports_proxy_group,
            api_environment={"GETAUDITS_ACCESS_JWKS_URL": platform.access_keys_url},
            **kwargs,
        )
        self.add_relay(events.topic)
        consumer = self.add_consumer(events.queues["reports"])
        both = [self.api_function, consumer]

        self.files_bucket = private_upload_bucket(self, "ReportsBucket", site)
        _, link_key = generated_key(
            self,
            "LinkKey",
            f"getaudits-{stage}-reports-link-key",
            "HMAC key for 7-day report links (006 plan A17)",
        )
        for function in both:
            function.add_environment("GETAUDITS_REPORT_FILES_BUCKET", self.files_bucket.bucket_name)
            function.add_environment("GETAUDITS_REPORT_LINK_KEY", link_key)
            self.files_bucket.grant_put(function)
            self.files_bucket.grant_read(function)
        self.files_bucket.grant_delete(self.api_function)

        self.use_internal(audits.internal_function, "GETAUDITS_AUDITS_FUNCTION", both)
        self.use_internal(platform.internal_function, "GETAUDITS_PLATFORM_FUNCTION", both)
        CfnOutput(self, "ReportsBucketName", value=self.files_bucket.bucket_name)
