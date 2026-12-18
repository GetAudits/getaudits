# 002. Research

RPI phase 1. Find facts; make no design decisions beyond choosing between documented options. Write "not verified" for anything you could not confirm. Never cite a source you did not read.

| | |
|---|---|
| Status | Approved by product owner 19-12-2026, with the recommended options |
| Spec | Approved 19-12-2026 |

## Inputs read

- spec.md (approved 19-12-2026)
- constitution.md (Articles 2, 3, 4, 5, 10, 11)
- 001 plan.md (A6, A10, A19, A28, API table, data model)
- Code: `services/shared/src/getaudits_shared/entitlement.py`, `services/platform/src/getaudits_platform/entitlements.py`, `services/platform/src/getaudits_platform/context.py`, `services/platform/migrations/versions/0002_tables.py`, `infra/stacks/base.py`
- Recordings (field names and behaviour only): live portal `screens/output-live/mapping/configuration-*.json`, `not-in-menu-*.json` (department add, associations add, roles new, policies new, hierarchy, location add); live API response `screens/output-live/api/get-https-devgd-getaudits-com-scg-platform-users-id-entitlements.json` (feature keys, action names, flag names only); demo portal `screens/output-demo/pages/configuration-*.json` (developer notes and popups); older admin portal `screens/` files named in spec.md
- External (all accessed 19-12-2026):
  - AdminCreateUser, https://docs.aws.amazon.com/cognito-user-identity-pools/latest/APIReference/API_AdminCreateUser.html
  - AdminDisableUser, https://docs.aws.amazon.com/cognito-user-identity-pools/latest/APIReference/API_AdminDisableUser.html
  - AdminEnableUser, https://docs.aws.amazon.com/cognito-user-identity-pools/latest/APIReference/API_AdminEnableUser.html
  - AdminUserGlobalSignOut, https://docs.aws.amazon.com/cognito-user-identity-pools/latest/APIReference/API_AdminUserGlobalSignOut.html
  - Creating user accounts as administrator, https://docs.aws.amazon.com/cognito/latest/developerguide/how-to-create-user-accounts.html
  - Managing users, https://docs.aws.amazon.com/cognito/latest/developerguide/how-to-manage-user-accounts.html
  - Pre authentication trigger, https://docs.aws.amazon.com/cognito/latest/developerguide/user-pool-lambda-pre-authentication.html
  - Post authentication trigger, https://docs.aws.amazon.com/cognito/latest/developerguide/user-pool-lambda-post-authentication.html
  - Lambda triggers, things to know, https://docs.aws.amazon.com/cognito/latest/developerguide/cognito-user-pools-working-with-lambda-triggers.html
  - boto3 on PyPI, https://pypi.org/project/boto3/
  - PostgreSQL 16 GIN built-in operator classes, https://www.postgresql.org/docs/16/gin-builtin-opclasses.html
  - PostgreSQL 16 operator classes, https://www.postgresql.org/docs/16/indexes-opclass.html

The AWS and PyPI pages were read by a fetch agent in this session, which returned quoted sentences with their URLs; the quotes below come from that report.

## Questions to answer

| # | Question | Why it matters (FR / rule) | Answer | Source | Confidence |
|---|---|---|---|---|---|
| R1 | Full Feature access matrix | FR-002-23, FR-002-24 | See "Feature access matrix" below. The recorded system has 51 feature keys with action lists and a per-capsule `flags` object. The live New Permission screen's preview lists the rows and some level words ("Full access", "Read only", "read", "edit", "viewer", "create_edit_archive_delete"). The tier ceiling is recorded only as prose ("Learn about licence tiers"), not per row. | live entitlements response; live `not-in-menu-configuration-policies-new.json`; demo permissions developer notes 16 to 22 | Medium for rows and actions; Low for per-row tier ceilings (gap for the product owner) |
| R2 | How the 001 payload maps to levels and capabilities; migration needed? | FR-002-23, FR-002-26 | The 001 payload already holds per-feature action lists (`policies.<feature>.actionScopes.<action>`) plus `flags`. A level is a named bundle of actions, so levels need no new storage; capabilities such as lock audit date, skip, lock and calendar view are recorded as `flags` (for example `audits.lockAuditDate`, `schedules.canSkip`, `schedules.calendarView`) and as small features (`schedules_skip`, `schedules_lock`). System policies have no payload and take grants from `SYSTEM_GRANTS` in code, so adding configuration features is a code change, not a data migration. Action names differ: 001 chose `company:portal:view|create|edit|archive` (plan A10); the recorded system uses `audit:portal:read|write|create|archive|delete` under each configuration feature key. | `entitlements.py` lines 1 to 40; 001 plan A10, A19; live entitlements response | High |
| R3 | Inviting through Cognito | FR-002-07, AC-002-01, AC-002-03 | `AdminCreateUser` sends the invitation: "If `MessageAction` isn't set, the default is to send a welcome message via email or phone (SMS)", with `EMAIL` in `DesiredDeliveryMediums`. Resend: "Set to `RESEND` to resend the invitation message to a user that already exists, and to reset the temporary-password duration with a new temporary password." The new user is in `FORCE_CHANGE_PASSWORD` and "can't sign in until they set a permanent password in response to a `NEW_PASSWORD_REQUIRED` challenge." Temporary password validity is set on the user pool ("an expiration time limit of up to 90 days for new user accounts"). The status after the challenge is not stated on the pages read (not verified), so Invited to Active should be decided by our own service (first successful `/me`), not by reading Cognito status. The invitation template must keep every placeholder ("All variables in message templates must be included when you customize the message"); the page's default text uses `{userName}` and `{####}`. | AdminCreateUser; how-to-create-user-accounts | High, except status after the challenge (not verified) |
| R4 | Stopping access on archive and expiry | FR-002-10, FR-002-11, AC-002-05 | `AdminDisableUser` "Deactivates a user profile and revokes all access tokens for the user. A deactivated user can't sign in". `AdminEnableUser` "Activates sign-in for a user profile that previously had sign-in access disabled"; revoked tokens "remain non-valid after you enable the user account". `AdminUserGlobalSignOut` says "Other requests might be valid until your user's token expires", so a resource server that checks the signature locally cannot rely on revocation. The platform already refuses every request from a user whose stored status is not active (`context.py` line 49, error `user_inactive`), so archive and expiry take effect on the next request if the check also covers the expiry time. A pre authentication trigger can reject sign-in ("Your function can return an error to reject the sign-in attempt") but must answer within 5 seconds ("You can't change this five-second timeout value") and would need database access. | AdminDisableUser; AdminEnableUser; AdminUserGlobalSignOut; pre authentication; Lambda triggers; `context.py` | High |
| R5 | Recording "Last active" | FR-002-15 | A post authentication trigger runs "after authentication is complete, before a user has received tokens", and an error or missing response fails the sign-in ("If your Lambda function doesn't return the request and response parameters to Amazon Cognito, or returns an error, the authentication event doesn't succeed"), with a fixed 5-second limit. Recording the time on the host's `/me` call needs no new function and cannot block sign-in; it records the first API use rather than the Cognito sign-in, which is what "Last active" shows. | post authentication; Lambda triggers; 001 plan `/me` | High |
| R6 | AWS SDK for the platform service | FR-002-07, CLAUDE.md package rule | `boto3` is the AWS SDK for Python; latest release 1.45.3, "Released: Dec 17, 2026". The same package answers 001 plan A28 (reading secrets at run time), still Pending. One product owner decision covers both. | pypi.org/project/boto3; 001 plan A28 | High |
| R7 | Grant ceiling algorithm | FR-002-27, FR-002-28, AC-002-11, AC-002-12 | See "Grant ceiling" below. The demo developer notes (2 to 7) define the rule: computed "from the viewer's held permission sets with the same per-company, most-permissive-wins resolver"; Owner unrestricted; dynamic selections only "when everything they currently include is inside the viewer's data"; enforced on the server "for every create, edit, assign and import call". They list open points (what happens to sets an admin granted when the admin's own access is later reduced; whether imports and API calls use the same ceiling; activity log entry for a grant). | demo `configuration-permissions.json` developer notes | High for the rule; open points need decisions |
| R8 | Cost of dynamic selections | FR-002-25, AC-002-13 | Locations, users and hierarchy nodes store tags as `text[]` (0002_tables.py). A GIN index with `array_ops` supports `&&`, `@>`, `<@` and `=` on arrays. Hierarchy nodes have a `path`; a prefix match (`LIKE 'path%'`) can use a btree index with `text_pattern_ops` when the database "does not use the standard "C" locale". Tenant data volumes were not measured (not verified). | gin-builtin-opclasses; indexes-opclass; 0002_tables.py | High for index support; volumes not verified |
| R9 | Tags from free text to managed tags | FR-002-34 to FR-002-36 | 001 stores tags as free text arrays on locations, users and hierarchy nodes. The recorded `users/enriched` response has `tags` as an array of strings; the recorded `tags` endpoint returned no items, so its item shape is not verified. The demo shows tags as "Category: Value". Renaming everywhere (FR-002-36) and archive without removal (FR-002-35) are simplest when records hold tag ids. | 0002_tables.py; live `configuration-users.json`; demo `configuration-tags.json` | Medium |
| R10 | Department icons | FR-002-31 | The live Add Department form shows "Change icon", "Choose An Icon", "Upload Image". The built-in icon set was not captured (not verified). The base stack has a web bucket only, no upload bucket (`infra/stacks/base.py`); uploads would need a bucket, signed upload URLs and an SDK (R6). Audit photos (005) need the same upload path. | live `not-in-menu-department-add.json`; `base.py` | Medium |
| R11 | Checklist references before 003 | Q1, Article 11 | The recorded system serves checklists from the platform API (`/scg/platform/checklists/enriched`, fields id, name, description, status, tags, department, departments). In this build Forms owns checklists (product.md). Checklist ids can be stored as 32-character ids without a database foreign key, checked through the form service API once it exists. | live `not-in-menu-department-add.json`; product.md | High |
| R12 | Preview access | FR-002-29 | The demo popup shows "Compare users", "Compare permissions", "Select up to 5 users", "Read-only comparison of effective access. Nothing here is saved." and masking "Outside your access" (developer note 8). Effective access for one user is three queries in `load_user_entitlement`; five users is fifteen small queries. A CSV can be built in the browser with no package (decision Q8). | demo `configuration-users.json`, `configuration-permissions.json`; `entitlements.py` | High |
| R13 | Hierarchy editing | FR-002-44, Q7 | Only the empty state was recorded ("Define your sites, regions and audit-level units", "New Hierarchy"). The recorded hierarchy type has `type`, `name`, `isAnalyticsSpine`, `status`; 001 nodes have `parent_id`, `name`, `code`, `path`, `tags`. Create, move and archive flows were not recorded (not verified). | live `not-in-menu-hierarchy.json`; 001 plan data model | Low |
| R14 | Further evidence on Q1 to Q13 | spec decisions | Business units: the live Companies screen calls `/scg/platform/business-units/enriched`, and the recorded feature list has `business_units` but no `companies`, so business units are companies; spec.md Out of scope corrected. Q3: the recorded entitlement keeps capsules separate (`policyCapsules`, each with its own `flags`), consistent with the decision. Q4: recorded users carry `roleIds` as an array; the decision to allow one role per user narrows this. Q11: the recorded capsules already pair companies, locations and checklists per policy, so no hidden association is needed. No new evidence on the others. | live `configuration-companies.json`; live entitlements response | High |

### Feature access matrix (R1)

Rows from the live New Permission preview, matched to recorded feature keys. "Actions recorded" lists the action verbs found for that key. Tier ceilings per row were not recorded; the column shows what the "Learn about licence tiers" prose implies and needs product owner confirmation.

| Row (live preview) | Recorded feature key(s) | Actions recorded | Ceiling implied by prose (Full / Lite / Guest) |
|---|---|---|---|
| Audits: mobile app, portal execution | `checklists`, flags `audits.canConduct`, `allowScheduled`, `allowAdhoc` | read, write, create, archive, delete, execute, submit | all / run / run |
| Lock audit date | flag `audits.lockAuditDate` | flag | allowed / not verified / not verified |
| Audit types | flags `audits.allowScheduled`, `allowAdhoc` | flags | all / not verified / not verified |
| Message templates | `message_templates`, `email_templates` | read, write, create, archive, delete | all / off / off |
| Distribution list | `distribution_list` | same five | all / off / off |
| Report styles | `report_styles` | same five | all / view, edit / view |
| Departments, Companies, Locations, Tags and categories, Associations, Hierarchy, Custom fields | `departments`, `business_units`, `locations`, `tags`, `associations`, `hierarchy_nodes`, `custom_fields` | same five | all / off / off (configuration) |
| Users, Roles, Permissions | `users`, `roles`, `policies` | same five | all / off / off |
| Reports | `reports` | same five | all / view, edit / view |
| Dashboards | `dashboards` | same five | coming soon (demo note 17) |
| Tasks and actions: assigned to me, created by me, mentioned, other users' | `tasks`, `tasks_assigned`, `tasks_created`, `tasks_mentioned`, `tasks_others` and their `_comment`, `_delete`, `_edit`, `_reassign`, `_reopen`, `_status` keys; flags `tasks.*` | execute, read, write, create, archive, delete, submit, reassign, approve | all / complete, view, edit / complete |
| Action settings | `action_settings` | read, write, create, archive, delete | all / off / off |
| Schedules, other users' schedules, calendar view | `schedules`, `schedules_others`, `schedules_calendar`; flags `schedules.*` | read, write, create, archive, delete, all | all / not verified / view own ("My calendar only") |
| Skip, lock and unlock, change missed status | `schedules_skip`, `schedules_lock`, `schedules_missed_status` | skip, lock, unlock, missed_status | allowed / not verified / not verified |
| Settings | `settings` | read, write | all / off / off |
| Assets | `assets` | same five | no row in the live preview (not verified) |

Level words recorded: "Full access", "full", "Read only", "read", "edit", "viewer", "create_edit_archive_delete", "Off", "Restricted", "Allowed". A proposed level set for the plan: Off (no actions), Read only (read), Edit (read, create, write), Full (read, create, write, archive). The recorded `delete` action is not offered for configuration rows (constitution Article 4, decision Q2).

### Grant ceiling (R7)

Inputs: the caller's usable capsules (their effective access), and the requested change (a permission set, a role's sets, or a user's role and licence).

1. The Owner passes every check.
2. Licence: the requested tier must be at or below the caller's licence tier.
3. Features: for each requested feature action, and for each company in the requested data, at least one caller capsule must grant that action and cover that company (the demo's "per-company, most-permissive-wins resolver"). Locations and checklists are checked the same way inside each company.
4. Dynamic selections: expand to their current members; every member must pass step 3. "All" on a dimension passes only if a caller capsule covering the action is unrestricted on that dimension.
5. Role assignment and user role or licence change: every set in the role must pass steps 2 to 4.
6. Editing an existing set above the caller's ceiling: parts above the ceiling may stay unchanged or be lowered; any raise fails step 3.

Test cases for the plan, from the demo notes: Owner grants anything; one-company admin cannot select a second company; cannot select "all companies" without an unrestricted capsule; cannot raise a level above their own; may lower a level they do not hold; tag selection allowed only while every tagged location is inside their data; assigning a role whose sets exceed their access is refused.

## Compliance rules touched

| Rule ID | Finding | Proposed status | Needs CA sign-off |
|---|---|---|---|
| none | No statutory rule is used. Personal data (names, emails, mobile numbers) is covered by constitution Article 10 and product.md NFR-06: collect mobile numbers only as optional, as recorded. | n/a | no |

## Existing code and reuse

- `getaudits_shared.entitlement`: `Capsule`, `Entitlement`, `allows_action` already judge each capsule on its own (grant and coverage in one capsule), which is decision Q3. The ceiling (R7) reuses it per company.
- `getaudits_platform.entitlements`: `policy_view`, `build_entitlement`, `SYSTEM_GRANTS`, `TIER_RANK`. Adding configuration features means extending `SYSTEM_GRANTS["FULL"]`.
- `getaudits_platform.context`: per-request user status check (`user_inactive`), the place to add the expiry check.
- `getaudits_shared.activity`, `pagination`, `errors`: activity log, pages and error shape for every new endpoint.
- Platform tables from 001: `users`, `roles`, `policies`, `user_roles`, `role_policies`, `hierarchy_types`, `hierarchy_nodes`, `activity_log`.
- Configuration remote: list hook, Companies and Locations screens as the pattern; UI kit data table, filter bar, dialogs, tag field.
- Base stack Cognito pool and pre token function (`infra/stacks/base.py`, `infra/lambdas/pre_token`).

## Options considered

| Decision | Options | Recommendation | Reason |
|---|---|---|---|
| Action names for new configuration features | A: 001 style per entity (`department:portal:view|create|edit|archive`). B: recorded style (`audit:portal:read|write|create|archive` under each feature key). | A, with a recorded-to-new name table kept for the migration feature | Matches 001 and its tests; readable; the recorded prefix `audit:` is wrong for configuration data. |
| Feature keys | A: recorded keys (`feat:departments`, `feat:tags`, `feat:custom_fields`, `feat:associations`, `feat:hierarchy_nodes`, `feat:users`, `feat:roles`, `feat:policies`). B: new names. | A; companies stay `feat:companies` (001) and map to recorded `business_units` | Eases migration. |
| Invited to Active | A: our service on first `/me`. B: read Cognito status. | A | Cognito's status after the password challenge is not stated in the pages read; A needs no extra call. |
| Expiry | A: check `licence_expires_at` on every request, plus Cognito disable when an administrator archives. B: pre authentication trigger. C: scheduled job that disables expired users. | A | Takes effect on the next request, no new function, no 5-second sign-in dependency on the database. |
| Last active | A: update on `/me` (at most every few minutes). B: post authentication trigger. | A | B can fail sign-in and needs database access from a trigger. |
| Tags storage | A: tag ids in the existing `tags` arrays, with categories and tags as tables, and a migration turning existing text values into tags (values written "Category: Value" split into category and tag, others into an "Uncategorised" category). B: keep text and rewrite arrays on rename. | A | Rename and archive without touching every record; GIN index on the arrays (R8). |
| Department icons | A: built-in icons only in 002; image upload added with the shared upload path in 005. B: build uploads now (bucket, signed URLs, boto3). | A, which narrows FR-002-31; needs product owner approval | Upload is shared with audit photos; building it twice wastes work. |
| AWS SDK | boto3 1.45.3 | Approve boto3 for the platform service (covers R3, R4 and 001 A28) | The only maintained AWS SDK for Python. |
| Grant ceiling coverage | A: one caller capsule must cover the whole requested set. B: per company, any caller capsule may cover each action (demo note). | B | Matches the demo rule; A wrongly refuses an admin who holds two sets for two companies. |
| Sets granted by an admin whose access later shrinks | A: leave them (demo prototype behaviour). B: flag them for review. | A, logged | Revoking silently could lock people out; recorded open point. |

## Clarifications resolved in spec.md

| Marker | Resolution | Decided by |
|---|---|---|
| Q1 to Q13 | All recommendations approved as written (spec.md Decisions) | Product owner, 19-12-2026 |
| Business units | Business units are companies (R14); Out of scope line corrected | Research, 19-12-2026 |

## Deferred

- Per-row tier ceilings marked "not verified" in the Feature access matrix: product owner confirms during plan review.
- Hierarchy create, move and archive flows (R13): plan proposes them; no recording to follow.
- Department image upload: with the shared upload path in feature 005, if option A is approved.
- Whether imports and API calls use the same ceiling (R7 open point): no imports in 002 (Q12); decide with the feature that adds them.

## Gate checklist

- [x] Every [NEEDS CLARIFICATION] in spec.md is resolved or listed under Deferred
- [x] Every rule used has a finding and a proposed status (no rules used)
- [x] No invented citations
