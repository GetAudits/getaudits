"""`actions` stack: the actions service of one stage (006 T7; plan A1, A3, AWS resources).

Built from the shared ServiceStack, with a relay for `action.*` events and a consumer for
`audit.submitted`, `audit.reopened` and `audit.archived`. Moved forward from T28 so the events
stack's actions queue always has a reader. T28 adds the evidence bucket and the invoke
permission on the platform internal function (plan A3, A4).
"""

from __future__ import annotations

from constructs import Construct

from stacks.base import BaseStack
from stacks.events import EventsStack
from stacks.platform import PlatformStack
from stacks.service import ServiceStack


class ActionsStack(ServiceStack):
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
            service="actions",
            image_tag=image_tag,
            repository=base.actions_repository,
            proxy_group=base.actions_proxy_group,
            api_environment={"GETAUDITS_ACCESS_JWKS_URL": platform.access_keys_url},
            **kwargs,
        )
        self.add_relay(events.topic)
        self.add_consumer(events.queues["actions"])
