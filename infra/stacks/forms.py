"""`forms` stack: the forms service of one stage (003 T16, plan A11).

Built from the shared ServiceStack, with a relay that publishes its outbox (005 T17). The API
verifies the platform's access grants with the public keys the platform API publishes (ADR-005);
it never signs grants and never calls Cognito.
"""

from __future__ import annotations

from constructs import Construct

from stacks.base import BaseStack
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
        stage: str,
        image_tag: str,
        **kwargs,
    ) -> None:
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
