"""`analytics` stack: the analytics service of one stage (007 T8, T22; plan AWS resources).

Built from the shared ServiceStack, with a consumer for `audit.started`, `audit.submitted`,
`audit.reopened`, `audit.archived` and `action.changed` (plan A2). Analytics publishes no
events, so it has no relay. It adds invoke on the other services' internal functions:

- audits (`submitted_audit`, `submitted_ids`) for the consumer and the backfill (plan A4, A8);
- schedules (`occurrence_counts`, `upcoming`) and actions (`snapshot`) for the API (plan A5);
- platform (`locations`) for the API's location filters (plan A6);
- its own internal function for Copilot's read tools (010 T7, T10), which reads platform and
  schedules;
- for the management view and configuration health (009 T11, T12): platform (`team`,
  `users_without_role`), actions (`assignee_gaps`, `configuration_gaps`), schedules
  (`unscheduled`, `unassigned`) and forms (`published_checklists`).
"""

from __future__ import annotations

from constructs import Construct

from stacks.actions import ActionsStack
from stacks.audits import AuditsStack
from stacks.base import BaseStack
from stacks.events import EventsStack
from stacks.forms import FormsStack
from stacks.platform import PlatformStack
from stacks.schedules import SchedulesStack
from stacks.service import ServiceStack


class AnalyticsStack(ServiceStack):
    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        base: BaseStack,
        platform: PlatformStack,
        audits: AuditsStack,
        schedules: SchedulesStack,
        actions: ActionsStack,
        forms: FormsStack,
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
            service="analytics",
            image_tag=image_tag,
            repository=base.analytics_repository,
            proxy_group=base.analytics_proxy_group,
            api_environment={"GETAUDITS_ACCESS_JWKS_URL": platform.access_keys_url},
            **kwargs,
        )
        consumer = self.add_consumer(events.queues["analytics"])
        # 009 T16: its activity log feeds the audit trail through its outbox.
        self.add_relay(events.topic)
        api = [self.api_function]
        self.use_internal(audits.internal_function, "GETAUDITS_AUDITS_FUNCTION", [*api, consumer])
        self.use_internal(schedules.internal_function, "GETAUDITS_SCHEDULES_FUNCTION", api)
        self.use_internal(actions.internal_function, "GETAUDITS_ACTIONS_FUNCTION", api)
        self.use_internal(platform.internal_function, "GETAUDITS_PLATFORM_FUNCTION", api)
        self.use_internal(forms.internal_function, "GETAUDITS_FORMS_FUNCTION", api)

        # 010 T7, T10 (plan A13): Copilot's read tools. Only the copilot stack is granted invoke;
        # the function checks the forwarded grant against the platform's access keys.
        internal = self.add_internal()
        internal.add_environment("GETAUDITS_ACCESS_JWKS_URL", platform.access_keys_url)
        self.use_internal(platform.internal_function, "GETAUDITS_PLATFORM_FUNCTION", [internal])
        self.use_internal(schedules.internal_function, "GETAUDITS_SCHEDULES_FUNCTION", [internal])

        # Backfill (007 T15, plan A15): `{"op": "backfill"}` on the migration function runs as
        # the app role through the proxy and reads the audits and actions internal functions.
        self.migrate_function.add_environment("GETAUDITS_DATABASE_URL", self._app_database_url())
        self._allow_into(
            self._proxy_group, self.migrate_function.connections, "Backfill", "analytics backfill"
        )
        backfill = [self.migrate_function]
        self.use_internal(audits.internal_function, "GETAUDITS_AUDITS_FUNCTION", backfill)
        self.use_internal(actions.internal_function, "GETAUDITS_ACTIONS_FUNCTION", backfill)
