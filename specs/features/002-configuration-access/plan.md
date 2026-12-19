# 002. Plan

RPI phase 2. Reads spec.md and research.md (approved by the product owner 19-12-2026, with the four plan-review recommendations: boto3, built-in icons, per-row licence limits, 001 action names). No code.

| | |
|---|---|
| Status | Plan approved by product owner 19-12-2026 (all assumptions decided); implementing |
| Feature | 002 Configuration: people, access and setup data |
| Inputs | spec.md, research.md, constitution.md, architecture-decisions.md, 001 plan.md |

## Summary

Extend the platform service and the configuration remote; no new service. The platform gains tables for departments, tag categories and tags, custom fields, licence seats and user invitations, plus endpoints for users, roles, permission sets, preview access, departments, tags, custom fields and hierarchy. Permission sets keep the 001 capsule payload; levels are named bundles of actions, and a new grant ceiling module (built on the 001 resolver) checks every create, edit and assignment. Cognito is reached through a small identity interface with a fake for local runs and tests. Work is in three task groups: people and access, setup data, and the checklist-linked parts that wait for feature 003.

## Assumptions

| # | Assumption | Status |
|---|---|---|
| A1 | `boto3` 1.45.3 is added to `services/platform` only, for Cognito (`AdminCreateUser`, `AdminDisableUser`, `AdminEnableUser`). It also settles 001 plan A28 in favour of a run-time secret read, but that change is not part of 002. | Decided (product owner, 19-12-2026) |
| A2 | Department icons come from a built-in set only; image upload is added with the shared upload path in feature 005. FR-002-31 is narrowed in spec.md in the same change as this plan. | Decided (product owner, 19-12-2026) |
| A3 | Licence ceiling per Feature access row follows the research matrix. Rows marked "not verified" there are set to the most restrictive value for Lite and Guest (off), except Guest calendar "My calendar only", which was recorded. They can be raised later without a data change. | Decided (product owner, 19-12-2026) |
| A4 | New actions use the 001 style `<entity>:portal:view|create|edit|archive`; feature keys use the recorded names (`feat:departments`, `feat:tags`, `feat:custom_fields`, `feat:associations`, `feat:hierarchy_nodes`, `feat:users`, `feat:roles`, `feat:policies`); companies stay `feat:companies`. The recorded-to-new mapping is kept in `docs/migration/action-names.md` for the migration feature. | Decided (product owner, 19-12-2026) |
| A5 | Levels per configuration row: Off (none), Read only (view), Edit (view, create, edit), Full (view, create, edit, archive). No delete action (Article 4, decision Q2). Rows for modules not yet built are stored but shown as coming soon. | Decided (product owner, 19-12-2026) |
| A6 | Research options adopted as recommended: Invited becomes Active on the user's first `/me`; "Last active" is written on `/me` at most once every 5 minutes; expiry is checked on every request; archive and restore also disable and enable the Cognito user; tags are stored as ids; the grant ceiling is checked per company across the caller's capsules; sets granted by an admin whose access later shrinks are left as they are. | Decided (product owner, 19-12-2026, research approval) |
| A7 | User status values: 1 active, 2 archived, 3 invited. "Expired" is not stored; it is `licence_expires_at <= now()` and is shown and enforced from that. | Decided (product owner, 19-12-2026) |
| A8 | One role per user: the API writes exactly one `user_roles` row per user. Existing rows are left; the seed already gives one role each. | Decided (spec Q4) |
| A9 | The Owner is a system role `Owner` (FULL) whose capsule is unrestricted and passes every ceiling check. `users.is_owner` with a partial unique index keeps one active Owner per tenant. The seed's first admin of each tenant becomes the Owner. | Decided (product owner, 19-12-2026) |
| A10 | Download budget for the configuration remote. The size check counts every chunk a remote can load, and 002 adds about eight screens to a remote at 43.7 of 50 KB. Option A: the first load (remote entry and the exposed module's synchronous code) stays within 50 KB, and each lazily loaded screen chunk gets its own 30 KB budget. Option B: move users, roles and permissions into a second remote `access` on the same service. Option C: raise the configuration remote's budget. Recommendation A: configuration screens are used by administrators on desktop, the first load stays small, and no new remote or pipeline is needed. | Decided (product owner, 19-12-2026): option A |
| A11 | Identity provider interface `IdentityProvider` with `invite`, `resend`, `disable`, `enable`; `CognitoIdentity` (boto3) in AWS, `FakeIdentity` in tests and the local stack. Cognito username is the email (the pool signs in by email); `custom:tenant_id` is set on create. | Decided (product owner, 19-12-2026) |
| A12 | Licence seats in `platform.licence_seats` (tenant, tier, seats); set by `python -m getaudits_platform.support seats`. A tier with no row is not limited. Ownership transfer is `python -m getaudits_platform.support transfer-owner`. Both write the activity log with user "support". | Decided (spec Q6, Q9) |
| A13 | Existing free-text tags (locations, users, hierarchy nodes) are migrated: values written "Category: Value" become that category and tag; other values go to a category named "Uncategorised". Changed in T12 (19-12-2026, delivery deadline): records keep tag labels in their text arrays, `<category>: <tag>` or `<tag>` alone for "Uncategorised", rather than tag ids, so the locations, users and policy APIs, the entitlement resolver and the tag fields need no change. Renaming a tag or category rewrites the labels on records in the same transaction (FR-002-36); category and tag names hold no ":". T13b (production rule, 19-12-2026): a label newly applied to a record must be an active catalogue tag, else 422 `unknown_tag`, so a save that read a label before a rename cannot recreate the old name; tag fields are pickers fed by `GET /tag-labels`. | Decided (research option A, approved; label storage per T12 log) |
| A14 | Hierarchy flows, not recorded: create a type; create a node under a parent; rename; move a node (its subtree's paths are rewritten in one transaction); archive a node only when it has no active child nodes and no active locations. Only one type may be the analytics spine. | Decided (product owner, 19-12-2026) |
| A15 | Group 3 (departments' checklists, associations, the checklist part of data access, checklist tag counts) starts after feature 003 publishes a checklist list endpoint. Until then checklist ids are stored without a database foreign key. | Decided (spec Q1) |
| A16 | Preview access CSV is built in the browser; no package. | Decided (spec Q8) |
| A17 | Group 3, department checklists (20-12-2026): membership is the checklist's own `departmentIds` in the forms service (003), which the recordings describe as live ("add a new checklist to the department later, and it's automatically included"). The platform keeps no second copy: the planned `department_checklists` table is dropped. The Departments screen reads the count and list from the forms API, and the picker sets departments on checklists there. | Decided |
| A18 | Group 3, checklist data access (FR-002-25): a permission set stores `checklistIds` (specific), `departmentIds` (by department, the existing department selection, so there is one department list per set) and `checklistTagIds` (by catalogue tag id; checklists carry tag ids in the forms service). The platform cannot resolve department or tag selections (the forms schema is not its own), so the access grant carries all three per capsule (`k`, `kd`, `kt`) and the forms service applies them in SQL and per checklist: a checklist is reachable if any capsule granting the action has no checklist selection, lists its id, or shares a department or tag with it. A user limited on checklists still cannot create checklists (003). The grant ceiling (FR-002-27) compares selections part by part: a caller limited on checklists may grant only ids, departments and tags within the same part of their own selection; kept selections pass unchanged. Changed in T19 (20-12-2026): departments reuse `departmentIds` and tags are ids, not labels. | Decided |
| A19 | Group 3, associations (FR-002-40 to 43): migration 0009 adds `platform.associations` (name unique in the tenant, `applies_to` of `locations`, `custom_fields` or `all`, checklist ids, department ids and checklist tag ids, optional company, location ids, custom field ids, status). `locations` needs at least one location, `custom_fields` at least one custom field, `all` both; every association needs at least one checklist selection. A blank name defaults to the custom fields' labels (or "Association"); a taken name gets " (2)", " (3)" and so on. Locations must be active and in the chosen company; custom fields, departments and tags active (ones an edited association already holds are kept). Checklist ids are stored without a foreign key (A15). Checklist tag usage counts come from the forms API in the Tags screen. Changed in T20 (20-12-2026): the list also filters by checklist (`checklistId`, plus that checklist's `checklistDepartmentId` and `checklistTagId` values, which the remote reads from the forms API; an association matches when any of them overlaps) and shows a Checklists column; custom fields gain `associations` (active associations naming the field, empty without association view access) and an `associationId` filter, as the live Custom Fields filter "Association name" needs. | Decided |

## Constitution check

| Article | Complies | Notes |
|---|---|---|
| 1 Spec before code | Yes | Spec and research approved; this plan and tasks.md await review. |
| 2 Tenants never see each other | Yes | Every new table has tenant id, forced row-level security and a cross-tenant test (T2, T12). |
| 3 Entitlement on the server | Yes | Every endpoint checks the action and scope; the grant ceiling is server-side (T4). |
| 4 Submitted audit is evidence; archive not delete | Yes | No delete endpoints; archive and restore only. |
| 5 Every change logged | Yes | Every write uses the shared activity log helper; tests assert one row per change (AC-002-25). |
| 6 Field first | Yes, with A10 | Configuration screens are admin screens; first load kept within budget (A10). |
| 7 Times exact and local | Yes | Expiry stored UTC, entered in the admin's local time; "Last active" shown in the viewer's time zone (users have no location). |
| 8 Report, never certify | n/a | No reports. |
| 9 AI drafts | n/a | No AI. |
| 10 Personal data minimised | Yes | Mobile number optional; preview masks values outside the viewer's access. |
| 11 Boundaries | Yes | Platform reads and writes only `platform`; checklists referenced by id; OpenAPI updated with every endpoint. |
| 12 Accessible basics | Yes | New UI kit parts (stepper, tree) get keyboard and axe tests. |

## Backend

### Entitlement and levels (`services/platform`, `services/shared`)

- `getaudits_platform.features`: the Feature access catalogue: rows, feature keys, actions per level, capabilities (flags) and the ceiling per tier (A3, A5). One table drives the API, the ceiling check and the remote (served by `GET /permission-catalogue`).
- `SYSTEM_GRANTS["FULL"]` grows to every configuration feature at Full. Owner capsule is unrestricted (A9).
- `getaudits_platform.ceiling`: `check_grant(caller, requested) -> list[Violation]` implementing research R7 steps 1 to 6, using `allows_action` per company. Dynamic selections are expanded with the current members (tags by GIN `&&`, hierarchy by path prefix).
- `context.py`: refuse when `licence_expires_at <= now()` (403 `licence_expired`), alongside the existing `user_inactive` check.

### Identity (`getaudits_platform.identity`)

`IdentityProvider` protocol with `CognitoIdentity` and `FakeIdentity` (A11). The Cognito user pool id comes from settings (`GETAUDITS_USER_POOL_ID`). Errors map to 502 `identity_unavailable`; an invite that fails in Cognito leaves no user row (the database write and the Cognito call are ordered so a failure rolls back).

### Endpoints (all under `/api/platform`, OpenAPI updated)

| Endpoint | Action | Notes |
|---|---|---|
| `GET /users` | `user:portal:view` | Filters user, licence, role, tags, reports to, status (active, invited, expired, archived), expiry, access; sort; paging |
| `POST /users/invite` | `user:portal:create` | Seats (409 `no_seats`), role tier equals licence (422 `role_licence_mismatch`), ceiling (403 `above_your_access`), Cognito invite |
| `POST /users/{id}/resend-invite` | `user:portal:create` | Only while Invited |
| `GET /users/{id}`, `PUT /users/{id}` | view, edit | Owner refused (403 `owner_locked`); licence or role change checks seats and ceiling |
| `POST /users/{id}/archive`, `/restore` | `user:portal:archive` | Cognito disable and enable; restore checks seats |
| `GET /users/{id}/activity` | view | Activity log rows for the user |
| `GET /users/people-tree` | view | Reports-to tree (Q7) |
| `GET /licence-seats` | view | Used and available per tier |
| `GET /roles`, `POST /roles`, `GET/PUT /roles/{id}`, `/archive`, `/restore` | `role:portal:*` | System roles refused; tier change returns 409 `tier_change` with affected users unless `confirm=true`; archive refused while in use (409 `role_in_use`) |
| `GET /policies`, `POST /policies`, `GET/PUT /policies/{id}`, `/archive`, `/restore` | `policy:portal:*` | Tier caps (422 `above_licence`), ceiling (403 `above_your_access` with violations), system sets refused. T10b: list filters `search`, `licence`, `feature`, `scope` (all, limited), `dataScope` (companies, locations, tags, hierarchy, departments), `roles` (used, unused), `users` (with, without); newly chosen specific locations and hierarchy nodes must be active (422 `invalid_location`, `invalid_hierarchy_node`), stored ones are kept |
| `GET /permission-catalogue` | any signed-in user | Rows, levels, capabilities, tier ceilings |
| `POST /access-preview` | `user:portal:view` or `policy:portal:view` | Up to 5 users or sets; values outside the caller's access masked |
| `GET/POST /tag-categories`, `PUT /tag-categories/{id}`, `/archive`, `/restore` | `tag:portal:*` | |
| `GET/POST /tags`, `PUT /tags/{id}`, `/archive`, `/restore`, `GET /tags/{id}/usage` | `tag:portal:*` | Usage counts by locations and users (checklists in group 3) |
| `GET/POST /departments`, `PUT /departments/{id}`, `/archive`, `/restore` | `department:portal:*` | Icon key from the built-in set |
| `GET/POST /custom-fields`, `PUT /custom-fields/{id}`, `/archive`, `/restore` | `custom_field:portal:*` | Unique field name (409 `duplicate_field_name`) |
| `GET/POST /hierarchy-types`, `PUT /hierarchy-types/{id}` | `hierarchy_node:portal:*` | One analytics spine |
| `POST /hierarchy-nodes`, `PUT /hierarchy-nodes/{id}`, `POST /hierarchy-nodes/{id}/move`, `/archive`, `/restore` | `hierarchy_node:portal:*` | A14. A node's path is its parent's path plus its own id and `/` (root `/`), so a rename keeps paths and a move rewrites one prefix (T16) |
| `GET /hierarchy?status=` | `hierarchy_node:portal:view` | The tree with active child and location counts (T16). `GET /hierarchy-types` and the 001 `GET /hierarchy-nodes` also accept `location:portal:view`, for the location form. The People tab reads `GET /users/people-tree` |
| Group 3: `/associations` (CRUD, archive, restore), department checklists | `association:portal:*`, `department:portal:edit` | After 003 |

All lists: `page`, `size` (10, 15, 25, 50, 100), `search`, `status`, `sort`, default sort by name (FR-002-01). Archive of an archived record returns it unchanged with no log row (as 001).

### Database (migrations 0006 to 0009, schema `platform`)

| Migration | Change |
|---|---|
| 0006 users and owner | `users`: add `first_name`, `last_name`, `mobile_country_code`, `reports_to_user_id`, `licence_expires_at`, `last_active_at`, `is_owner`, `responsible_location_ids char(32)[]`; status check allows 3 (invited); partial unique index one active owner per tenant; `licence_seats` table; system role and policy `Owner` per tenant |
| 0007 tags | `tag_categories`, `tags` (unique name per category); data migration of free-text tags (A13); GIN indexes on `locations.tags`, `users.tags`, `hierarchy_nodes.tags` |
| 0008 setup data | `departments` (name unique per tenant, icon, tag labels), `custom_fields` (field name unique, display name, type, options jsonb, default value, mandatory, show in app) ; btree `text_pattern_ops` index on `hierarchy_nodes.path` |
| 0009 group 3 | `associations`, `department_checklists` (checklist ids, no foreign key) |

Every new table: `tenant_id`, forced RLS, grants to `platform_app` only, triggers as in 001, and a row in the cross-tenant test table.

## Frontend (`web/remotes/configuration`)

| Screen | Route | Notes |
|---|---|---|
| Users list | `/configuration/users` | Seat summary, "no access defined" count, column chooser, row menu (edit, preview access, activity log) |
| Invite user | dialog | Licence filters roles; access preview of the chosen role |
| Edit user | dialog (changed in T9: same dialog as invite, like Companies and Locations) | Owner fields read-only; activity log in its own dialog from the row menu |
| Roles list, role form | `/configuration/roles`, `/new`, `/:id` | System roles grouped on top; tier change confirmation lists affected users |
| Permissions list | `/configuration/permissions` | System sets on top |
| Permission set builder | `/configuration/permissions/new`, `/:id` | Four steps; live summary on steps 2 and 3; parts above the caller's ceiling read-only with a banner |
| Preview access | dialog | Compare up to 5; CSV download |
| Departments, tags, custom fields | `/configuration/departments`, `/tags`, `/custom-fields` | Tags as category cards with usage counts |
| Location hierarchy | `/configuration/hierarchy` | Tree with create, rename, move, archive; People tab read-only |
| Associations | `/configuration/associations` | Group 3 |

Each screen is a lazily loaded chunk (A10). Menu items follow `features.ts`, extended with the new keys and actions.

UI kit additions (`web/packages/ui-kit`): `Stepper`, `TreeView`, `ColumnChooser` for `DataTable`, and a `downloadCsv` helper; each with keyboard and axe tests.

## AWS resources

- Platform API function: environment `GETAUDITS_USER_POOL_ID`; IAM `cognito-idp:AdminCreateUser`, `AdminDisableUser`, `AdminEnableUser` on the pool ARN only.
- User pool: invitation message template with `{userName}` and `{####}` (research R3); temporary password validity 7 days.
- All checked by `cdk synth` and template assertions; nothing deployed.

## Local development

The local stack uses `FakeIdentity`: invites are written to a local file under `web/e2e/.stack/invites.jsonl` so e2e tests can read them. No AWS calls locally.

## Test plan

| AC | Test type | Data setup | Expected |
|---|---|---|---|
| AC-002-01 | integration (API + fake identity), e2e | admin with user management | user Invited, fake identity holds the invite, one log row |
| AC-002-02 | unit (remote) | invite form | Guest licence shows Guest roles only |
| AC-002-03 | integration | invited user calls `/me` | status Active, `last_active_at` set |
| AC-002-04 | integration | active user | archive: 403 `user_inactive` on next call, seat freed, identity disabled; restore reverses |
| AC-002-05 | integration | guest with past expiry | 403 `licence_expired`; list shows expired |
| AC-002-06 | integration | Owner | role, licence and archive changes refused |
| AC-002-07 | integration | seats Full = used | 409 `no_seats` |
| AC-002-08 | integration, unit | role with Lite set | adding Full set returns 409 `tier_change` with users; confirm applies |
| AC-002-09 | integration | system role and set | edit and archive refused |
| AC-002-10 | unit (catalogue), integration | Lite set | configuration or delete refused |
| AC-002-11, 12 | unit (ceiling table), integration | one-company admin | refused with violations; nothing saved |
| AC-002-13 | integration | set scoped by tag | new tagged location reachable |
| AC-002-14 | unit (resolver) | sets A and B | edit department 2 refused, department 1 allowed |
| AC-002-15 | integration, unit | viewer narrower than compared user | masked "Outside your access" |
| AC-002-16 | integration | archived department | new tag refused; still listed with archived toggle |
| AC-002-17, 18 | integration | tag on three locations | archive keeps it on records; rename shows everywhere |
| AC-002-19, 20 | integration, unit | duplicate field name; blank display name | 409; field name shown |
| AC-002-21, 22 | integration (group 3) | association without checklist; duplicate name | refused; number added |
| AC-002-23 | unit (remote), e2e | each list | sorted by name, search, filters, paging, archived toggle |
| AC-002-24 | integration | two tenants | every new table returns not found across tenants |
| AC-002-25 | integration | each write | one log row with before and after |
| AC-002-26 | integration | node with locations | archive refused |

## Risks

| # | Risk | Mitigation or fallback |
|---|---|---|
| R1 | One email can belong to only one tenant: the pool signs in by email and `custom:tenant_id` is fixed per user. | Accept for 002; record for the migration feature. A person needing two tenants needs two emails until then. |
| R2 | Cognito calls cannot be tested locally. | Fake identity in tests; Cognito code kept thin and covered by unit tests with a stubbed client; real check is AWS-only. |
| R3 | Ceiling logic errors either over-grant or block admins. | Table-driven tests from research R7, plus integration tests per endpoint. |
| R4 | Remote size (A10). | Lazy chunks and the budget option chosen at plan review. |
| R5 | Tag migration loses or splits values wrongly. | Migration test with sample values; activity log not needed for the migration but a count check before and after. |
| R6 | Group 3 waits on 003. | Groups 1 and 2 deliver on their own; group 3 tasks stay `blocked` until 003's checklist API exists. |

## Traceability

| FR | Tasks |
|---|---|
| FR-002-01 | T8, T9, T10, T13, T14, T15, T16, T20 |
| FR-002-02, 03, 04 | every backend task; T18 |
| FR-002-05 to 15 | T1, T2, T5, T6, T9, T11, T17 |
| FR-002-16 to 20 | T3, T7, T10 |
| FR-002-21 to 28 | T3, T4, T7, T10, T17, T20 |
| FR-002-29 | T7, T8, T10 |
| FR-002-30 to 32 | T12, T14, T19, T20 |
| FR-002-33 to 36 | T12, T13 |
| FR-002-37 to 39 | T12, T15 |
| FR-002-40 to 43 | T19, T20 |
| FR-002-44 | T8, T12, T16 |
