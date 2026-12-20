"""`notifications` stack: the notifications service of one stage (006 T24; plan A18 to A20).

Built from the shared ServiceStack, with a consumer for `report.ready`, `action.changed`,
`occurrence.changed` and `audit.submitted`. Moved forward from T28 so the events stack's
notifications queue always has a reader. The service sends no events of its own, so it has no
relay. T28 adds the SES identity and configuration set, the SES events queue and its function
(`ses_app.py`), the sweeper, the invoke permission on the platform internal function and the
sender, public origin and platform function settings (plan A19, A20).
"""

from __future__ import annotations

from constructs import Construct

from stacks.base import BaseStack
from stacks.events import EventsStack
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
        self.add_consumer(events.queues["notifications"])
