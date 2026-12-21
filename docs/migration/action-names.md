# Action names: recorded system to GetAudits

Input for the data migration feature (feature 002, plan A4). The recorded system names its permission keys after each feature (`departments`, `tags`) and gives each key the verbs `read`, `write`, `create`, `archive` and `delete`. GetAudits keeps the recorded feature names with a `feat:` prefix and uses the 001 action style `<entity>:portal:<verb>`.

Sources: the live portal's entitlement response and New Permission screen, and the demo portal's permission notes (research R1 in [specs/features/002-configuration-access/research.md](../../specs/features/002-configuration-access/research.md)). Only names and verbs were taken; no recorded values. The catalogue in `services/platform/src/getaudits_platform/features.py` is the source of truth, and `tools/tests/test_docs.py` fails if this file misses one of its rows or actions.

## Verbs

| Recorded verb | GetAudits action verb | Notes |
|---|---|---|
| `read` | `view` | |
| `write` | `edit` | |
| `create` | `create` | |
| `archive` | `archive` | Restore needs the same action. |
| `delete` | none | GetAudits never deletes records (constitution Article 4, spec decision Q2). Migrate a `delete` grant as `archive`. |

Other recorded verbs (`execute`, `submit`, `skip`, `lock`, `unlock`, `missed_status`) and the per-capsule `flags` belong to audits, schedules and tasks. Each of those modules maps its own verbs when it ships and adds them here.

## Levels

A permission set grants each row one level, a fixed bundle of actions:

| Level | Actions |
|---|---|
| Off | none |
| Read only | `view` |
| Edit | `view`, `create`, `edit` |
| Full | `view`, `create`, `edit`, `archive` |

When migrating a recorded grant, pick the lowest level that holds every migrated verb (for example, `read` and `write` become Edit). The licence tier still caps the result; a grant above the cap is lowered and reported.

## Rows

| Row | Recorded key(s) | New key | New actions | Status |
|---|---|---|---|---|
| Companies | `business_units` | `feat:companies` | `company:portal:view`, `company:portal:create`, `company:portal:edit`, `company:portal:archive` | Built (feature 001, extended in 002) |
| Locations | `locations` | `feat:locations` | `location:portal:view`, `location:portal:create`, `location:portal:edit`, `location:portal:archive` | Built (feature 001, extended in 002) |
| Departments | `departments` | `feat:departments` | `department:portal:view`, `department:portal:create`, `department:portal:edit`, `department:portal:archive` | Built (feature 002) |
| Tags and categories | `tags` | `feat:tags` | `tag:portal:view`, `tag:portal:create`, `tag:portal:edit`, `tag:portal:archive` | Built (feature 002) |
| Associations | `associations` | `feat:associations` | `association:portal:view`, `association:portal:create`, `association:portal:edit`, `association:portal:archive` | Built (002 T19, T20) |
| Hierarchy | `hierarchy_nodes` | `feat:hierarchy_nodes` | `hierarchy_node:portal:view`, `hierarchy_node:portal:create`, `hierarchy_node:portal:edit`, `hierarchy_node:portal:archive` | Built (feature 002) |
| Custom fields | `custom_fields` | `feat:custom_fields` | `custom_field:portal:view`, `custom_field:portal:create`, `custom_field:portal:edit`, `custom_field:portal:archive` | Built (feature 002) |
| Users | `users` | `feat:users` | `user:portal:view`, `user:portal:create`, `user:portal:edit`, `user:portal:archive` | Built (feature 002) |
| Roles | `roles` | `feat:roles` | `role:portal:view`, `role:portal:create`, `role:portal:edit`, `role:portal:archive` | Built (feature 002) |
| Permissions | `policies` | `feat:policies` | `policy:portal:view`, `policy:portal:create`, `policy:portal:edit`, `policy:portal:archive` | Built (feature 002) |
| Checklists and audits | `checklists` | `feat:checklists` | `checklist:portal:view`, `checklist:portal:create`, `checklist:portal:edit`, `checklist:portal:archive` | Built (feature 003: Template builder and Checklists; Full users build, Lite and Guest read; feature 005 adds running audits) |
| Audit types | none (flags `audits.allowScheduled`, `audits.allowAdhoc`) | `feat:audit_types` | `audit_type:portal:view`, `audit_type:portal:create`, `audit_type:portal:edit`, `audit_type:portal:archive` | Coming soon |
| Message templates | `message_templates`, `email_templates` | `feat:message_templates` | `message_template:portal:view`, `message_template:portal:create`, `message_template:portal:edit`, `message_template:portal:archive` | Coming soon |
| Report distribution | `distribution_list` | `feat:distribution` | `distribution:portal:view`, `distribution:portal:create`, `distribution:portal:edit`, `distribution:portal:archive` | Built (feature 006; Full only) |
| Report styles | `report_styles` | `feat:report_styles` | `report_style:portal:view`, `report_style:portal:create`, `report_style:portal:edit`, `report_style:portal:archive` | Coming soon |
| Reports | `reports` | `feat:reports` | `report:portal:view`, `report:portal:create`, `report:portal:edit`, `report:portal:archive` | Built (feature 006; everyone reads, Full holds report settings at full) |
| Analytics (was Dashboards) | `dashboards` | `feat:analytics` | `analytics:portal:view`, `analytics:portal:create`, `analytics:portal:edit`, `analytics:portal:archive`, extra `analytics:portal:export` | Built (feature 007; everyone reads, Full holds settings at full and export) |
| Actions | `tasks` and its `tasks_*` keys | `feat:actions` | `action:portal:view`, `action:portal:create`, `action:portal:edit`, `action:portal:archive` | Built (feature 006; extras `action:portal:others`, `review`, `reopen`, `approve_extension`) |
| Action settings | `action_settings` | `feat:action_settings` | `action_setting:portal:view`, `action_setting:portal:create`, `action_setting:portal:edit`, `action_setting:portal:archive` | Built (feature 006; Full only) |
| Notification settings | the notification settings keys | `feat:notifications_admin` | `notification_setting:portal:view`, `notification_setting:portal:create`, `notification_setting:portal:edit`, `notification_setting:portal:archive` | Built (feature 006; Full only) |
| Schedules | `schedules`, `schedules_others`, `schedules_calendar` and the `schedules_*` action keys | `feat:schedules` | `schedule:portal:view`, `schedule:portal:create`, `schedule:portal:edit`, `schedule:portal:archive` | Built (feature 004; extras `schedule:portal:skip`, `lock`, `reassign`, `others`) |
| Audits | the recorded `audit:portal:*` actions (`read` maps to view; `execute` and `submit` map to edit) | `feat:audits` | `audit:portal:view`, `audit:portal:create`, `audit:portal:edit`, `audit:portal:archive` | Built (feature 005; extras `audit:portal:others` and `audit:portal:reopen`) |
| Workflows | none (new in GetAudits) | `feat:workflows` | `workflow:portal:view`, `workflow:portal:create`, `workflow:portal:edit`, `workflow:portal:archive` | In progress (feature 009; Full only: set up approval workflows) |
| Approvals | none (new in GetAudits) | `feat:approvals` | `approval:portal:view`, `approval:portal:create`, `approval:portal:edit`, `approval:portal:archive` | In progress (feature 009; Full and Lite decide approvals a level names them on, Guest off) |
| Media gallery | none (new in GetAudits) | `feat:media` | `media:portal:view`, `media:portal:create`, `media:portal:edit`, `media:portal:archive` | In progress (feature 009; Full browse and make media reports, Lite browse, Guest off) |
| Governance | none (part of the recorded `settings` screen) | `feat:governance` | `governance:portal:view`, `governance:portal:create`, `governance:portal:edit`, `governance:portal:archive` | In progress (feature 009; Full only: view reads the settings, edit saves and resets them) |
| People seen | Person Seen (older admin recording) | `feat:people_seen` | `person_seen:portal:view`, `person_seen:portal:create`, `person_seen:portal:edit`, `person_seen:portal:archive` | In progress (feature 009; Full only: set up the list; recording a person at audit start needs only the audits row) |
| Group audits | Group Audit (older admin recording) | `feat:group_audits` | `group_audit:portal:view`, `group_audit:portal:create`, `group_audit:portal:edit`, `group_audit:portal:archive` | In progress (feature 009; Full only: set up groups; starting one needs only the audits row) |
| Action schedules | Schedules (demo Tasks and actions recording, research R8) | `feat:action_schedules` | `action_schedule:portal:view`, `action_schedule:portal:create`, `action_schedule:portal:edit`, `action_schedule:portal:archive` | In progress (feature 009; Full sets them up, Lite reads them) |
| Audit trail | none (new in GetAudits) | `feat:audit_trail` | `audit_trail:portal:view`, `audit_trail:portal:create`, `audit_trail:portal:edit`, `audit_trail:portal:archive` | In progress (feature 009; Full only: view reads and exports the trail of every module; nothing in it changes) |
| AI settings | none (new in GetAudits) | `feat:ai_settings` | `ai_setting:portal:view`, `ai_setting:portal:create`, `ai_setting:portal:edit`, `ai_setting:portal:archive` | In progress (feature 010; Full only: edit turns AI on with the accepted notice, or off) |
| Copilot | `/copilot` (recorded page, no actions recorded) | `feat:copilot` | `copilot:portal:view`, `copilot:portal:create`, `copilot:portal:edit`, `copilot:portal:archive` | In progress (feature 010; view asks Copilot; Full, Lite and Guest; answers limited by the person's analytics scope) |
| API keys | none (new in GetAudits) | `feat:api_keys` | `api_key:portal:view`, `api_key:portal:create`, `api_key:portal:edit`, `api_key:portal:archive` | Built (feature 011; Full only: view lists keys, create makes one, edit rotates, archive revokes) |
| Settings | `settings` | `feat:settings` | `setting:portal:view`, `setting:portal:create`, `setting:portal:edit`, `setting:portal:archive` | Coming soon |

The recorded `assets` key has no row in the live New Permission screen and no GetAudits row yet (research R1, not verified).

## Data access

Recorded permission sets also carry data selections. They map one to one onto the permission set payload: companies to `entityIds`, locations to `locationIds`, location tags to `locationTags`, hierarchy nodes to `hierarchyNodeIds`, departments to `departmentIds` and checklists to `checklistIds`. An empty list means no restriction on that dimension (plan A6).
