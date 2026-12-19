"""`reports` stack: the reports service of one stage (006 T18; plan A1, A14, AWS resources).

Built from the shared ServiceStack, with a relay for `report.ready` and a consumer for
`audit.submitted`, `audit.reopened`, `audit.archived` and `action.changed`. Moved forward from T28
so the events stack's reports queue always has a reader. T28 adds the reports bucket, the link
key secret and the invoke permission on the audits internal function (plan A16, A17).
"""

from __future__ import annotations

from constructs import Construct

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
            service="reports",
            image_tag=image_tag,
            repository=base.reports_repository,
            proxy_group=base.reports_proxy_group,
            api_environment={"GETAUDITS_ACCESS_JWKS_URL": platform.access_keys_url},
            **kwargs,
        )
        self.add_relay(events.topic)
        self.add_consumer(events.queues["reports"])
