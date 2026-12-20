# 006. Plan

RPI phase 2. Reads spec.md and research.md. No code.

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1); assumptions below are Decided by that merge unless marked otherwise |
| Feature | 006 Reports, actions and notifications |
| Inputs | spec.md, research.md, constitution.md, architecture-decisions.md, 001 to 005 plans |

## Summary

Add three module services and remotes: `services/actions` and `web/remotes/actions` (schema `actions`), `services/reports` and `web/remotes/reports` (schema `reports`), `services/notifications` and `web/remotes/notifications` (schema `notifications`). They follow the 005 audits service: access grants (ADR-005), outbox, relay and consumer (005 A1 to A4), a migration function, an OpenAPI contract per service. Two internal functions with no HTTP route (audits: read one submitted audit; platform: resolve recipients) serve other services by IAM invoke. The audits service and remote gain raising actions, export and saved views; the host gains the notifications count, the broadcast banner and a public assignee page for third parties.

## Assumptions

| # | Assumption | Status |
|---|---|---|
| A1 | Ports: actions 8706, reports 8707, notifications 8708; consumers: actions 8716, reports 8717, notifications 8718; internal apps: audits 8721, platform 8722. Gateway routes `/api/actions/*`, `/api/reports/*`, `/api/notifications/*`; remotes `actions`, `reports`, `notifications`. | Decided |
| A2 | Event routes: `audit.submitted` to schedules, actions, reports, notifications; `audit.reopened` to schedules, actions, reports; `audit.archived` (new, sent on archive and on restore with `archived` true or false; T4) to actions, reports; `action.changed` (actions) to notifications, reports; `report.ready` (reports) to notifications; `occurrence.changed` (schedules: skipped, missed) to notifications. The `audit.submitted` payload grows to FR-006-41's fields (ids, names, scores, rating, failed question ids and texts, time zone, report number, auditor, occurrence id); schedules ignores the new fields.  Changed in T1 (19-12-2026): the kinds exist from T1 with no consumers; each consumer joins its kinds in the task that builds its consumer app (tasks.md log). | Decided |
| A3 | Internal functions: the service image runs `internal_app` (FastAPI, `POST /invoke`, no auth layer, never behind API Gateway or CloudFront); in AWS a Lambda function invoked with `lambda:InvokeFunction` by named callers only, through `getaudits_shared.internal.InvokeTransport` (boto3 `invoke`, RequestResponse); locally `HttpInvokeTransport` posting to `127.0.0.1:<port>/invoke`, refusing other hosts as the local relay does. Requests carry `tenant_id` and run in that tenant's transaction as the service's app role. Changed in T7: the platform internal app also serves `place` (one location with its company and time zone) and `custom_fields` (by ids) for the actions service. Changed in T19 (20-12-2026): `place` also returns the address, and the reports service calls it for the report header, so reports is a named caller of the platform internal function too (T28 grants it). | Decided (spec Q2) |
| A4 | Audits internal read: `{"op": "submitted_audit", "tenant_id", "audit_id"}` returns the audit (as `GET /audits/{id}`), its checklist version content, answers and attachment download links (valid `LINK_SECONDS`, 5 minutes; changed in T4); refuses audits not submitted or archived. Platform internal: `{"op": "recipients", "tenant_id", "users": [...], "roles": [...], "location_id", "hierarchy_level"}` returns active users with name and email; `{"op": "user", ...}` for one user. Settled in T2: `hierarchy_level` is a location hierarchy type id; the people are those on the location's node or its ancestor of that type (tasks.md log). | Decided |
| A5 | Actions schema: `configurations` (with `version`, `payload` jsonb for the FR-006-23 settings, `is_default`), `configuration_versions` (frozen payloads), `assignee_rules`, `actions`, `action_assignees` (user id or email), `evidence`, `extensions`, `counters`, `activity_log`, `third_party_codes`, `third_party_sessions`, `saved_views`, outbox and inbox. Forced row-level security on every tenant table; `third_party_*` reached only through security definer functions keyed by a hashed token (the public endpoints have no tenant until the code is checked). Changed in T5 (20-12-2026): the emailed link carries the tenant id (A12), so the public endpoints know the tenant from the start and every third-party lookup runs inside forced row-level security like any other request; no security definer functions are needed. Codes and session tokens are still stored only as hashes. Also added `audit_results` (copies of `audit.submitted` for repeat detection and notes on linked actions). | Decided |
| A6 | Default configuration (spec Q12) is created by the actions consumer on the first event of a tenant and by `POST /configurations/ensure-default` on first open of Action settings, idempotently. | Decided |
| A7 | Status codes stored: 1 open, 2 in progress, 3 submitted, 4 rejected, 5 closed; `archived` flag. Overdue computed at read from `due_at` and the request time (spec FR-006-08). | Decided |
| A8 | Raising automatically (FR-006-03): the actions consumer on `audit.submitted` loads the applying configuration (A9) and, when its apply mode is `on_failure`, raises one action per failed question id unless an open action exists for that audit and question (duplicate rule). Manual raises go to `POST /actions` with the audit and question ids; the actions service trusts the audit fields the caller sends only after checking them against the `audit.submitted` copy it keeps, or for an in-progress audit against the caller's grant scope (company, location, checklist). Settled in T7: automatic raises are lenient (raised unassigned when no assignee resolves, with `leftOut` in the activity log); manual raises are strict. | Decided |
| A9 | Applying configuration: active configuration with the checklist in `scope_checklists`, else one with an intersecting department in `scope_departments`, else the default; ties go to the most recently updated. Assignee rule: active rule of type `checklist_location` matching both, then `checklist`, then `location`, then the default rule. Added in T6 (20-12-2026): an ad hoc action has no checklist, so an active `ad_hoc` rule for its location (or for every location) applies first, then `location`, then the default; ties go to the most recently updated, then the lowest id. | Decided |
| A10 | Repeat detection: on raise, look for an action of the same checklist id, question id and location in the window (days: `raised_at` within N days; audits: within the last N submitted audits of that checklist at that location, from the kept `audit.submitted` copies); set `repeat_of`, raise priority one step when configured (highest stays highest). | Decided |
| A11 | Evidence files use the 005 blob pattern (`BlobStore`, presigned POST, sniffing, removed tag); the blob code moves from `getaudits_audits.blobs` to `getaudits_shared.blobs` so both services use one copy (changed in T1: `LocalBlobStore` needs its route `prefix`); actions has its own bucket. Changed in T8: the local upload and download routes for `LocalBlobStore` moved to `getaudits_shared.local_files` as well. | Decided |
| A12 | Third-party flow (spec Q7, research R7): `POST /api/actions/public/codes` (tenant code, email) always answers 202; sends a code only when that email has an action in that tenant, at most 3 per 15 minutes; `POST /api/actions/public/sessions` (tenant code, email, code) returns an opaque session token (32 random bytes, stored hashed, 8 hours); public action endpoints take `Authorization: ThirdParty <token>`. The tenant code is the tenant's `code` (platform), carried in the action email link. Changed in T5 (20-12-2026): the link and both public calls carry the tenant id instead of the code, so the actions service never asks the platform to resolve a code and never looks outside one tenant; the id is not a secret, and access still needs the emailed code (A5). | Decided |
| A13 | Due reminders: an `actions` sweeper function every 15 minutes enqueues `action.changed` with `reason` `due_soon` (once, 24 hours before) and `overdue` (once, after the due time), marking each action so it fires once per due date. Schedules gains the same sweeper for `occurrence.changed` `missed` (once per occurrence, only for occurrences missed in the last 24 hours; T3); skips send `occurrence.changed` `skipped` from the skip route. | Decided |
| A14 | Reports schema: `audit_results` (copy of each `audit.submitted` with the fields A2 lists, current or withdrawn), `action_facts` (copy of each action's latest `action.changed`: status, priority, due, location, checklist, closed at), `reports` (audit id, version, settings version, storage key, made at, withdrawn), `settings` (tenant level and per checklist), `logos`, outbox and inbox. Summary reports query these copies, never other schemas. Changed in T18 (20-12-2026): `audit_results` keeps `reopened` and `archived` with a generated `withdrawn`; every copy keeps `changed_at` (last applied event time) so late older events are ignored; a reopen withdraws the audit's existing reports permanently and the next submission makes a new version; the minimal reports stack moves forward from T28 (tasks.md log). Changed in T21: migration 0002 adds settings archive, logo upload state, `reports.submitted_at` and an activity log; `report.settings_changed` (reports to itself) remakes current PDFs; the actions summary's date range applies to the due date. | Decided |
| A15 | Report model: one function builds a `ReportModel` (header, history of the last 4 results of the checklist at the location from `audit_results`, summary sentence, sections with actual, target and percentage, failed answers, answers with notes and photos, actions from `action_facts`, setup answers, confidentiality text) from the internal read (A4); the screen gets it as JSON (`GET /reports/{audit_id}`), the PDF draws the same model with `reportlab` (A16). | Decided |
| A16 | PDF: `reportlab` 5.1.3 (`platypus` for flow, `graphics.charts.barcharts` for score by section), A4 portrait, embedded photos scaled to at most 8 cm wide (Pillow opens JPEG, PNG, WebP; HEIC shown by name, research R4); built on `audit.submitted` and on settings change for the tenant's latest 200 reports in the background; stored in the reports bucket under `<tenant>/<audit>/<version>.pdf`; `report.ready` enqueued. Note (T20): built-in Helvetica covers Latin-1 only; non-Latin text needs a font asset [NEEDS CLARIFICATION: font for non-Latin answers]. | Decided |
| A17 | Report links: `GET /api/reports/files/{token}` where the token is an HMAC-signed `(tenant, audit, version, expires)` valid 7 days with a key in Secrets Manager (`GETAUDITS_REPORT_LINK_KEY`; locally a file the stack writes); it answers a 302 to a 5-minute S3 presigned URL, so the PDF never passes through the API. Signed-in users get the same through `GET /reports/{audit_id}/pdf`. Changed in T20 (20-12-2026): a signed-in reader gets a JSON `{url, expiresAt}` store link from `GET /reports/{id}/pdf`, not a redirect, because browsers drop Authorization on cross-origin redirects; keys are `<tenant>/<audit>/v<version>`. Changed in T21: a link opens the newest PDF of the same submission (a settings change makes a new version); a reopen withdraws it. | Decided (spec Q5) |
| A18 | Notifications schema: `templates`, `distribution_rules`, `system_settings` (key, enabled, channels, user controlled), `custom_notifications`, `preferences` (user, key, off), `inbox` (in-app items), `deliveries`, `broadcasts`, `broadcast_acks`, `suppressions` (bounced addresses, 30 days), outbox (none needed) and inbox (events). | Decided |
| A19 | Email: `EmailTransport` protocol; `SesTransport` (boto3 `send_email` with configuration set `getaudits-<stage>`, message tags `delivery_id`) in AWS; `FileTransport` appending JSON lines to `web/e2e/.stack/mail.jsonl` locally. SES events reach the notifications consumer through an SNS topic and an SQS queue (delivery, bounce, complaint) and update `deliveries`. Changed in T11 (20-12-2026): the transports live in `getaudits_shared.mail` so the actions service can send third-party codes directly (A12). Bodies are plain text plus a simple HTML part built from the template with escaped placeholders (BR-006-06). | Decided (spec Q11) |
| A20 | Recipients: rule and notification recipients (users, roles, hierarchy level at the location, emails) resolve through the platform internal function (A4) at send time; each address once per event; suppressed addresses skipped and logged. Changed in T24 (20-12-2026): plain addresses are allowed on distribution rules only; custom notifications name people, roles or a level. Links in emails use the setting `GETAUDITS_PUBLIC_ORIGIN`; schedules sends `occurrence.changed` reason `completed` for the assignees; the `feat:distribution` row belongs to the notifications grant; the notifications stack moved forward from T28 (consumer only). | Decided |
| A21 | Host: polls `GET /api/notifications/me/unread-count` every 60 seconds and on window focus (research R8); shows the count on the Notifications menu entry from `remotes.json`; reads `GET /api/notifications/me/broadcasts` on load and shows a banner with Acknowledge; adds a public route `/assignee` that loads the actions remote's exposed `./AssigneePage` without sign-in (the remote uses the third-party session, not the host token).  Changed in T25 (20-12-2026): broadcast audiences (everyone, roles, people at locations) resolve through a new platform internal operation `audience`; `once` shows until acknowledged, `daily` again each UTC day until the end. | Decided |
| A22 | Catalogue rows and extras per spec FR-006-44; grant dimensions as audits (companies, locations, checklists). | Decided |
| A23 | Exports: `GET /audits/export` and `GET /actions/export` stream CSV (UTF-8 with BOM for spreadsheet apps), the filters of the list endpoint, `columns=` chosen keys, at most 10,000 rows (refused with 422 `too_many_rows` above), times as ISO local time with the zone name. Saved views: table per service (`saved_views`: owner, name, list, query jsonb, shared). | Decided |
| A24 | Packages: `reportlab` 5.1.3 (pulls `pillow` 13.0.0 or later and `charset-normalizer`) in `services/reports` only; `boto3` 1.45.3 (approved) in the three services; no new web packages. | Decided |
| A25 | Size budgets as other remotes: remote 50 KB, lazy screens 30 KB each. | Decided |
| A26 | Added in T13 (20-12-2026): platform `GET /api/platform/action-picks` (create-gated pick lists and custom field definitions) and actions `GET /actions/{id}/abilities` (allowed moves and requirements per caller). Photos at raise time are not offered; they are added as evidence after raising. | Decided |
| A27 | Added in T14 (20-12-2026): extension review rows carry optional `canDecide` and `timeZone`, so the screen offers decisions only where the service allows them and shows dates in the location's zone. | Decided |
| A28 | Added in T15 (20-12-2026): platform `GET /api/platform/action-setting-picks` (settings-gated locations across companies, people and active custom fields) and a forms client in the actions remote for published checklist names; without checklist view the settings screens say so. | Decided |
| A29 | Added in T16 (20-12-2026): `./AssigneePage` exposes `src/public/AssigneeEntry.tsx`, which lazy-loads the page, so the page and its API calls are a lazy chunk (8.8 KB) and the remote's first load stays within A25 (49.8 KB of 50 KB). The next change that grows the first load must split code out first. | Decided |
| A30 | Added in T17 (20-12-2026): `HostApi.loadModule(remote, exposed)` in `@getaudits/host-contract` resolves another remote's exposed module through the host's federation loader. The host refuses remotes not in `remotes.json` and names that are not plain identifiers or are `App`; the module checks the default export before use. The audits module loads `actions/RaiseAction` this way and repeats its props type, since remotes never import each other. | Decided |
| A31 | Added in T26 (20-12-2026): the platform serves `GET /api/platform/notification-picks` for the notifications remote's editors: companies and locations in the caller's scope on `feat:notifications_admin` or `feat:distribution`, and every active person, role, hierarchy level and department. It is gated on `notification_setting:portal:view` or `distribution:portal:view`, because notification administrators need not hold user or role view access. | Decided |
| A32 | Added in T27 (20-12-2026): `HostApi.notificationsChanged()` in `@getaudits/host-contract` emits the host event `notifications-changed`; the notifications module calls it after marking items read, and the host refreshes the unread count at once instead of at its next 60-second poll. Remotes still never call the host's API client for another service on their own behalf. | Decided |
| A33 | Added in T28 (20-12-2026): a separate `getaudits-<stage>-email` stack holds the SES configuration set `getaudits-<stage>` (TLS required), the SNS topic its delivery, bounce, complaint, reject and rendering failure events go to, and, when context `email_sender` is set, the SES email identity. Both the actions API (third-party codes) and the notifications API, consumer and sweeper send email, so neither service stack owns it. `ses:SendEmail` is granted on the identity and configuration set only, with `ses:FromAddress` equal to the sender. Without `email_sender` the services get no sender setting and run with email not configured. The notifications stack subscribes a queue (dead-letter after 5 receives) to the topic for the `ses` function. The third-party code key and the report link key are generated Secrets Manager secrets resolved into the function environment at deploy time, like database passwords (001 plan A28). Internal functions run the `internal_app` behind the Web Adapter with pass-through path `/invoke`; only the named callers get `lambda:InvokeFunction`. | Decided |

## Constitution check

| Article | Applies | How |
|---|---|---|
| 1 Spec first | Yes | This folder, one combined pull request (amendment 1). |
| 2 Tenancy | Yes | Every new table has a tenant id and forced row-level security with a cross-tenant test; public third-party endpoints reach tenant data only after the code is checked, through security definer functions (A5, A12). |
| 3 Entitlements on the server | Yes | Every endpoint checks the grant; internal functions are reachable only by named callers (IAM) and take a tenant id from the caller's own checked event. |
| 4 Archive, never delete | Yes | Actions, configurations, rules, templates, notifications and broadcasts archive and restore; evidence is marked removed; in-app items expire after 90 days by design (FR-006-36). |
| 5 Activity log | Yes | Actions activity log (FR-006-14); change logs for configurations and assignee rules; delivery log. |
| 7 Time | Yes | UTC stored; due dates, report dates and exports in the location's time zone. |
| 11 Boundaries | Yes | Each service reads only its schema; other data arrives by event or internal function (A3, A4). |
| 12 Accessibility | Yes | Labelled controls, live regions for status, keyboard use, axe checks on every screen; the report screen's chart has a table equivalent (FR-006-25). |
| AI and compliance wording | Yes | Report and email texts never claim compliance or certification (BR-006-06). |

## Backend

### Shared package

`events.py` routes per A2; `internal.py` (A3: `create_internal_app`, `InvokeTransport`, `HttpInvokeTransport`); `blobs.py` moved from audits (A11); `csvexport.py` (A23); a sweeper helper for once-only reminders (A13).

### Platform

Catalogue rows and extras (A22); internal app (A4: recipients, user).

### Audits

`audit.submitted` payload (A2) and `audit.archived`; internal app (A4); export and saved views (A23).

### Schedules

`occurrence.changed` on skip and from the missed sweeper (A13).

### Actions service (`services/actions`, `getaudits_actions`)

Routes: configurations (list, get, create, update with a new version, archive, restore, ensure default, change log), assignee rules (same), actions (list with overview and filter options, get, create, assign, start, submit, review close or reject, reopen, archive, restore, activity), evidence (presigned upload, complete, remove), extensions (request, decide, list for review), export, saved views, public third-party endpoints (A12). Consumer: `audit.submitted` (auto raise, copies for repeat detection), `audit.reopened` and `audit.archived` (note on linked actions). Sweeper (A13). Relay.

### Reports service (`services/reports`, `getaudits_reports`)

Consumer: `audit.submitted` (store result, internal read, build model, PDF, `report.ready`), `audit.reopened` and `audit.archived` (withdraw), `action.changed` (facts). Routes: report JSON and PDF, file link (A17), settings and logos (upload with presigned POST, PNG or JPEG up to 1 MB), preview with a sample model, summary reports for audits and actions (JSON, PDF, CSV). Relay.

### Notifications service (`services/notifications`, `getaudits_notifications`)

Consumer: audit, action, occurrence and report events to system notifications, custom notifications and distribution rules; SES events to deliveries. Routes: templates, distribution rules, system settings, custom notifications, channels summary, delivery log (with CSV), broadcasts (admin and `me`), in-app (`me/notifications`, unread count, mark read), preferences. Escalations checked by its own sweeper every 15 minutes.

## Frontend

### Actions remote (`web/remotes/actions`)

Manage actions (list, overview, toggles, filters, columns, export, saved views), action page, create action dialog (also exposed as `./RaiseAction` for the audits remote), My actions, extension review, action settings (list, editor, change log), assignee rules, and `./AssigneePage` for third parties.

### Reports remote (`web/remotes/reports`)

Report view (with SVG chart and its table), report settings with preview and logo upload, summary reports (audits, actions).

### Notifications remote (`web/remotes/notifications`)

In-app list, system notifications, custom notifications, email templates (with preview), distribution rules, channels, delivery log, broadcasts, my notification preferences.

### Audits remote and host

Audits: actions per question and Raise action on run and view screens (loads `actions/RaiseAction` through the host's remote loader), Export and saved views on the list. Host: unread count, broadcast banner, public `/assignee` route (A21).

## AWS resources

- Events stack: new queues for actions, reports and notifications (filter policies from the routes), SES events topic and queue for notifications.
- Actions stack: API, migration, relay, consumer and sweeper functions; evidence bucket (as the audits attachments bucket).
- Reports stack: API, migration, relay and consumer functions; reports bucket (private, SSE-S3, CORS for logo upload); `lambda:InvokeFunction` on the audits internal function; link key secret.
- Notifications stack: API, migration, consumer and sweeper functions; SES configuration set with event destination to the SES events topic; `ses:SendEmail` limited to the configured sender identity; `lambda:InvokeFunction` on the platform internal function.
- Audits and platform stacks: internal functions; schedules stack: missed sweeper.
- Base stack: image repositories and CloudFront routes for the three APIs; CI areas and deploy jobs as audits.

## Local development

`tools/local-stack.py` gains `actions`, `reports`, `notifications`, their consumers, `internal audits` and `internal platform`, the sweepers in the relay loop process, `FileTransport` mail at `web/e2e/.stack/mail.jsonl` and the report link key file. The e2e stack builds the three remotes and starts every process.

## Test plan

| Requirement | Test | Where |
|---|---|---|
| A2 routes, A3 internal transports, A11 blob move, A23 CSV | unit | `services/shared/tests` |
| A4 internal reads | integration (Postgres) | `services/audits/tests/test_internal.py`, `services/platform/tests/test_internal.py` |
| AC-006-01, 02, 03, 04, 06, 12; A5 to A10, A13 | integration (Postgres) | `services/actions/tests/*` with cross-tenant tests for every table |
| AC-006-05, A12 | integration | `services/actions/tests/test_third_party.py` (codes hashed, attempts, expiry, rate limit, scope) |
| AC-006-07, 14; A14 to A17 | integration and PDF checks: tests build with page compression off (`reportlab` `pageCompression=0`), so the parts' headings, the confidentiality text and the page count can be read from the PDF bytes without another package | `services/reports/tests/*` |
| AC-006-08 to 10, 13; A18 to A20 | integration with `FileTransport` and a fake platform invoke | `services/notifications/tests/*` |
| AC-006-11, A23 | integration | `services/audits/tests/test_export.py`, `services/actions/tests/test_export.py` |
| Screens | component and axe | `web/remotes/{actions,reports,notifications}/tests`, audits remote and host tests |
| AC-006-01, 02, 05, 07, 08, 09 in a browser | end to end | `web/e2e/tests/actions.spec.ts`, `reports.spec.ts`, `notifications.spec.ts` |
| Stacks | template tests and synth | `infra/tests/test_actions.py`, `test_reports.py`, `test_notifications.py` |

## Risks

| # | Risk | Mitigation |
|---|---|---|
| R1 | Three services at once is a large change. | Groups land in order (shared, actions, reports, notifications, AWS); each group's pull request is green before the next starts. |
| R2 | PDF build time on large audits with many photos. | Photos downscaled to 1,200 pixels before drawing; build in the consumer, not the API; a 60-second function timeout with retry by the queue. |
| R3 | SES sandbox blocks real sending until production access. | The runbook lists the SES steps; the delivery log shows failures with the reason. |
| R4 | Public third-party endpoints are an attack surface. | Codes hashed, attempts and send rates limited (A12), uniform 202 answers so emails cannot be probed, sessions scoped to one email and tenant, all checked by tests. |
| R5 | Recipient resolution at send time depends on the platform internal function. | Failures retry through the queue; the delivery log records unresolved rules. |
| R6 | Host changes (count, banner, public route) touch every module. | Small host-contract additions with their own tests; the public route renders only the assignee page. |

## Traceability

| Spec item | Plan section | Tasks |
|---|---|---|
| FR-006-41 to 43, A2 to A4, A11, A13 | Shared, Platform, Audits, Schedules | T1 to T4 |
| FR-006-44, 45, A22 | Platform, each service | T2, T5 |
| FR-006-01 to 15, 23, 24, A5 to A10 | Actions service | T5 to T10 |
| FR-006-20 to 22, A12 | Actions service, Actions remote, Host | T11, T16, T27 |
| FR-006-16 to 19, 30 | Actions remote, Audits remote | T12 to T17 |
| FR-006-25 to 28, A14 to A17 | Reports service and remote | T18 to T22 |
| FR-006-29 | Audits | T4, T17 |
| FR-006-31 to 40, A18 to A21 | Notifications service and remote, Host | T23 to T27 |
| AWS, local | AWS resources, Local development | T28, T29 |
| AC-006-01 to 14 | Test plan | T1 to T30 |
