# 005. Plan

RPI phase 2. Reads spec.md and research.md. No code.

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1); assumptions below are Decided by that merge unless marked otherwise |
| Feature | 005 Audits: start, run, score, evidence, submit and reopen |
| Inputs | spec.md, research.md, constitution.md, architecture-decisions.md, 001 to 004 plans |

## Summary

Add the third module service, `services/audits` (schema `audits`), and its remote, `web/remotes/audits`. This feature also builds the event backbone ADR-002 rule 2 asks for, which 004 left open: a transactional outbox per producing service, a relay that publishes to one Amazon SNS topic, one Amazon SQS queue per consuming service, and consumers that record processed event ids. Forms publishes checklist versions; audits keeps copies, starts audits from them and scores them on the server with the scoring code moved to `services/shared`. Audits sends started, submitted and reopened events, which the schedules service applies to occurrences. Photos and documents go straight to a private S3 bucket with signed links. The remote keeps an open audit working offline with IndexedDB.

## Assumptions

| # | Assumption | Status |
|---|---|---|
| A1 | Event envelope: `id` (32 hex), `kind`, `tenant_id`, `at` (UTC), `producer`, `data` (object). Kinds in 005: `checklist.changed` (forms), `audit.started`, `audit.submitted`, `audit.reopened` (audits), `occurrence.link_refused` (schedules). Routing table `getaudits_shared.events.ROUTES` maps each kind to its consuming services (schedules: the three audit kinds; audits: `checklist.changed`, `occurrence.link_refused`); SNS filter policies are generated from it. | Decided |
| A2 | Outbox: table `<schema>.outbox` (id, tenant_id, kind, data jsonb, created_at, sent_at), forced row-level security. `enqueue(cur, kind, data)` writes in the caller's tenant transaction. Each producing schema gets a no-login role `<schema>_relay` that may read and mark outbox rows through two security definer functions, `outbox_pending(limit)` and `outbox_mark_sent(ids)` (the 004 `tenants_to_extend` pattern), so the relay never needs `BYPASSRLS`. | Decided |
| A3 | Relay: `getaudits_shared.relay` reads pending rows in creation order (batches of 100), publishes each to the transport, marks it sent. Transports: `SnsTransport` (boto3 `publish` with message attribute `kind`) in AWS; `HttpTransport` (POST an SQS-shaped batch to each route's local consumer URL) for local runs and e2e. In AWS each producing image runs `relay_app` from an EventBridge rule every minute; locally `tools/local-stack.py relay` runs every second. Delivery is at least once. | Decided |
| A4 | Consumer: `consumer_app` per consuming service answers `POST /events` with an SQS batch (`Records[].messageId`, `body` holding the SNS envelope or the raw event) and returns `batchItemFailures`. For each event it opens the event's tenant transaction, inserts the event id into `<schema>.inbox` (primary key; a repeat does nothing) and calls the kind's handler in the same transaction. In AWS the image runs behind the Lambda Web Adapter with pass-through path `/events` and an SQS event source with partial batch responses. | Decided |
| A5 | Checklist content and scoring move from `services/forms/src/getaudits_forms/content.py` to `services/shared/src/getaudits_shared/checklist.py` unchanged, with `field_types.py` beside it; forms imports them from the shared package (changed in T1: no re-export module, so there is one name for each). Audit answers use the same shape: option id lists for choice questions, numbers for Number, Rating and Slider, strings for Text, Email and Phone, ISO date-time strings for Date and time. `checklist.validate_answer(question, value)` is added for BR-005-05. | Decided |
| A6 | Forms enqueues `checklist.changed` in the same transaction as every change to what audits needs (publish, unpublish, edit of name or departments, archive, restore, bulk actions) with the checklist's current state: id, name, department ids, status, in use, and its published version (id, number, maximum score, content as base64 gzip, because SNS messages stop at 256 KB; changed in T2 from a publish-only event so audits also sees renames, unpublishing and archiving). `uv run python -m getaudits_forms.republish` enqueues the state of every checklist for data from before 005; the consumer applies the latest state and keeps every version it has seen. | Decided (spec Q1) |
| A7 | Catalogue row `feat:audits` (entity `audit`, group `audits`), ceilings Full full, Lite edit, Guest read; extras `others` (Full, Lite) and `reopen` (Full); archive comes with the full level, so only Full holds it (changed in T4, 19-12-2026: an `archive` extra would duplicate the level's own archive action). Actions `audit:portal:{view,create,edit,others,reopen,archive}`. Grant dimensions as schedules: company and location scope plus the checklist selection. | Decided (spec Q3) |
| A8 | Platform reads for the start screen, gated on `audit:portal:create`: `GET /audit-picks?companyId=` (active locations of the company in the caller's audits scope with code and time zone; people the caller may name as auditor: only themselves without `others`), and `GET /audit-setup?checklistId=&locationId=` (custom fields that active associations attach to the checklist and location, with type, options and mandatory). The remote sends the chosen location (id, code, name, company, time zone) and setup answers with copies of field names and types; the service checks ids against the grant. Mandatory setup fields are enforced by the remote and recorded as given (risk R4). | Decided (spec Q5) |
| A9 | Revisions: each audit has `revision` (integer). `PUT /audits/{id}/answers` carries `base_revision` and a list of changes (`question_id`, `value` or `clear`, `note`); refused with 409 `stale_revision` and the current revision when `base_revision` is not current. The remote queues changes and sends them one batch at a time. | Decided |
| A10 | Attachments: `POST /audits/{id}/attachments` (question id, kind, file name, content type, size) creates a pending row and returns an S3 presigned POST (key `<tenant>/<audit>/<attachment>`, exact content type, content length range 1 byte to 10 MB, 10-minute expiry). `POST /attachments/{id}/complete` reads the first 32 bytes (ranged get), checks the magic bytes against the declared kind (research R11), and marks it stored, or deletes the object and refuses `unsupported_file`. `GET /attachments/{id}/link` returns a 5-minute signed download link. `DELETE`-free removal: `POST /attachments/{id}/remove` marks it removed (the object is deleted by a bucket lifecycle rule 30 days after a `removed` tag). Interface `BlobStore` with `S3BlobStore` (boto3) and `LocalBlobStore` (files under a folder, served by the audits service at `/local-files/*` with an HMAC signature; only when `GETAUDITS_LOCAL_BLOBS` is set, never in AWS). | Decided (spec Q7) |
| A11 | Report numbers: table `audits.report_counters` (tenant_id, next) updated with `UPDATE ... RETURNING` in the start transaction; formatted `AUD-` and at least 6 digits. | Decided (spec Q8) |
| A12 | Occurrence link: the start request may carry `occurrence_id`; the service stores it and enqueues `audit.started`. 004 `apply_audit_event` returns a reason when it refuses (`skipped`, `taken`, `locked`, `not_found`); the schedules consumer then enqueues `occurrence.link_refused` (audit id, occurrence id, reason) and the audits consumer clears the link and logs it. | Decided (spec Q2) |
| A13 | Statuses stored: 1 in progress, 2 submitted; `archived` flag and `archive_reason`. Rating computed from the percentage (spec Q6). | Decided |
| A14 | Offline (remote): IndexedDB database `getaudits-audits` with stores `changes` (queued answer batches per audit, in order) and `files` (photo and document blobs waiting to upload). The queue sends when online, retries with back-off (1, 2, 5, 10, 30 seconds), stops on `stale_revision` and shows the reload offer. `beforeunload` warns while anything waits. | Decided (spec Q4) |
| A15 | Shared web package `@getaudits/checklist` (moved from the forms remote's preview code): content types, visibility of conditional questions and running score, used by the forms preview and the audits run screen, so both show the same result as the server. | Decided |
| A16 | Size budgets as other remotes: remote 50 KB; lazy screens (start, run, audit view) 30 KB each. | Decided |
| A17 | Ports: audits API 8705; local consumers: schedules 8714, audits 8715. Gateway route `/api/audits/*`. | Decided |
| A18 | Packages: `boto3` (approved in 002 A1, version 1.45.3) added to `services/shared` and `services/audits`; no other new packages. | Decided |

## Constitution check

| Article | Applies | How |
|---|---|---|
| 1 Spec first | Yes | This folder, one combined pull request (amendment 1). |
| 2 Tenancy | Yes | Every `audits` table and every outbox and inbox has a tenant id, forced row-level security, `SET LOCAL app.tenant_id`; cross-tenant tests. The relay reads across tenants only through security definer functions owned by a no-login role (A2). |
| 3 Entitlements on the server | Yes | Every endpoint checks the grant's actions, extras and company, location and checklist scope; own audits only without `others`. |
| 4 Archive, never delete | Yes | Audits archive, restore and cancel by archiving; attachments are marked removed and kept 30 days. |
| 5 Activity log | Yes | `audits.activity_log` on start, answer batches, attachments, submit, reopen, archive, restore, link refused. |
| 7 Time | Yes | Stored UTC; audit date and times shown in the location's time zone. |
| 11 Boundaries | Yes | Audits reads and writes only `audits`; checklist content arrives by event; occurrence changes leave by event. |
| 12 Accessibility | Yes | Every field control is labelled and keyboard usable; save status is a live region; axe checks on every screen. |

## Backend

### Shared package

- `checklist.py` (A5) moved from forms, plus `validate_answer`.
- `events.py` (A1): `Event` model, `ROUTES`, `filter_policy(service)`.
- `outbox.py` (A2): `enqueue`; SQL builder for the outbox, relay role and functions used by each service's migration.
- `relay.py` (A3): `relay_once(pool, schema, transport)`, `SnsTransport`, `HttpTransport`, `create_relay_app(schema, ...)`.
- `consumer.py` (A4): `create_consumer_app(schema, handlers, ...)`, inbox insert, SQS batch parsing, partial failures.

### Forms

Migration 0004: outbox and relay role and functions. Publish enqueues A6. `relay_app` module (`getaudits_forms.relay_app`), `republish` command.

### Schedules

Migration 0005: outbox, inbox, relay role and functions. `apply_audit_event` returns a reason on refusal (A12). `consumer_app` handles the three audit kinds and enqueues `occurrence.link_refused`. `relay_app`.

### Platform

`feat:audits` on (A7); `SERVICE_ROWS["audits"]`, `SERVICE_DIMENSIONS["audits"]`; `GET /audit-picks`, `GET /audit-setup` (A8).

### Audits service (`services/audits`, `getaudits_audits`)

Migration 0001: roles `audits_owner`, `audits_app`, `audits_relay`; schema `audits`; tables:

| Table | Columns |
|---|---|
| `checklists` | tenant_id, id (key with tenant), name, department_ids text[], tag_ids text[], status (active, archived), in_use, version_id (latest published), event_at, received_at (added in T5: the latest state per checklist, so startable lists and archive need no scan of versions) |
| `checklist_versions` | tenant_id, version_id (key with tenant), checklist_id, checklist_name, number, content jsonb, max_score, published_at, received_at |
| `audits` | id, tenant_id, report_no, company_id, company_name, location_id, location_code, location_name, time_zone, checklist_id, checklist_name, department_ids text[], tag_ids text[], version_id (composite tenant key to `checklist_versions`), version_number, occurrence_id, auditor_id, auditor_name, audit_date, status smallint, answers jsonb (question id to value, note, attachment ids, answered at and by), setup jsonb, score, max_score, percentage, failed_count, revision, started_at, started_by, submitted_at, submitted_by, reopened_count, archived, archive_reason, created_at, updated_at |
| `attachments` | id, tenant_id, audit_id (composite tenant key), question_id, kind, content_type, size, file_name, storage_key, state (pending, stored, removed), added_by, added_at, removed_by, removed_at |
| `report_counters` | tenant_id, next |
| `activity_log`, `outbox`, `inbox` | as forms and A2, A4 |

Indexes: (tenant_id, updated_at desc), (tenant_id, auditor_id), (tenant_id, location_id), (tenant_id, report_no) unique, trigram-free search with `ILIKE` over report number, company, checklist, location and auditor names (as the other services).

| Endpoint | Action | Notes |
|---|---|---|
| `GET /checklists/startable` | create | published versions copied here that the grant's checklist selection allows, grouped by department; `locationId` narrows by the remote-supplied association list |
| `POST /audits` | create | company, location copy, checklist id (latest copied version), date, auditor (others needed for another person), setup answers, occurrence id; 422 `checklist_not_available`, 403 `out_of_scope` |
| `GET /audits` | view | FR-005-22, 23 filters, search, sort, page; archived filter; own only without `others` |
| `GET /audits/filters` | view | names for the list filters (companies, checklists with versions, locations, auditors, department ids) from the audits the caller can see; added in T11 so viewers without platform permissions get working filters |
| `GET /audits/{id}` | view | with the version content |
| `PUT /audits/{id}/answers` | edit | A9; BR-005-05 checks; returns revision and running score |
| `POST /audits/{id}/submit` | edit | 422 `incomplete` with problems (question id, code: `required`, `photo_required`, `comment_required`, `uploads_pending`) |
| `POST /audits/{id}/reopen` | reopen | reason |
| `POST /audits/{id}/archive`, `/restore`, `/cancel` | archive (cancel: own in-progress audit or archive) | |
| `POST /audits/{id}/attachments`, `POST /attachments/{id}/complete`, `GET /attachments/{id}/link`, `POST /attachments/{id}/remove` | edit (link: view) | A10 |
| `GET /audits/{id}/activity` | view | |

Modules: `answers.py` (apply changes, validation), `submit.py` (problems, score of record), `blobs.py` (A10), `consumer_app.py`, `relay_app.py`, `migrate_app.py`, `export_openapi.py`.

## Frontend

### Checklist package (`web/packages/checklist`)

Types, `visible(content, answers)`, `score(content, answers)`, `problems(content, answers, attachments)`; table tests shared in spirit with the Python tests (same cases).

### Audits remote (`web/remotes/audits`)

Copied from the template. Host menu item "Audits" with `feat:audits`. Screens (lazy): Audits list (`/audits`, Manage reports); Start (`/audits/start`, both modes, setup fields, `?occurrence=` prefill); Run (`/audits/:id`, pages list with search, sections, ten field controls, notes, attachments with camera input, running score, progress, save status, submit with problems list); View (submitted, read only, score per section, failed answers highlighted, Reopen, Archive, Activity).

### Schedules remote

Occurrence panel: "Start audit" for startable occurrences assigned to the user (FR-005-06), linking to `/audits/start?occurrence=<id>&companyId=&locationId=&checklistId=&date=` (the audits module does not read schedules, so the link carries what the start screen fills in; T12); "Open audit" when the occurrence has an audit.

### Forms remote

Preview uses `@getaudits/checklist`.

## AWS resources

- Events stack: SNS topic `getaudits-<stage>-events`; per consuming service an SQS queue with a dead-letter queue (5 receives), a subscription with the filter policy from `ROUTES`, and an alarm on dead-letter messages.
- Forms, schedules and audits stacks: a relay function (the service image running `relay_app`, every minute) with `sns:Publish` on the topic; schedules and audits: a consumer function (`consumer_app`, SQS event source, batch 10, partial batch responses).
- Audits stack from `ServiceStack`: API and migration functions, HTTP API, RDS Proxy, `audits_app` secret; private attachments bucket (block public access, SSE-S3, CORS for presigned POST from the site's domain, lifecycle: delete objects tagged removed after 30 days, abort incomplete uploads after 1 day); the API function may put, get and tag objects under the bucket only.
- Base stack: `getaudits-<stage>-audits` image repository; CloudFront route `/api/audits/*`.
- CI: areas `audits` and `remote-audits`; deploy jobs as schedules (migrate, API, relay, consumer).

## Local development

`tools/local-stack.py` adds `audits` (8705), `consumers` (schedules 8714, audits 8715) and `relay` (every second, `HttpTransport` to the local consumers). `GETAUDITS_LOCAL_BLOBS` points at a folder under the e2e output. The e2e stack starts them all and lists the audits remote in `remotes.json`.

## Test plan

| Requirement | Test | Where |
|---|---|---|
| A1 to A4 outbox, relay, consumer, inbox idempotency, partial failures | unit and Postgres | `services/shared/tests/test_outbox.py`, `test_relay.py`, `test_consumer.py` |
| A5 scoring unchanged after the move; `validate_answer` | table-driven unit | `services/shared/tests/test_checklist.py`; forms suite unchanged |
| A6 publish event, republish | integration | `services/forms/tests/test_publish_events.py` |
| A12 link refused | integration | `services/schedules/tests/test_consumer.py` |
| A7, A8 | integration | `services/platform/tests/test_audit_picks.py`, catalogue and grant tests |
| AC-005-01, 03, 04, 06 to 10, 12, 13 | integration (Postgres) | `services/audits/tests/test_*_api.py`, cross-tenant test |
| AC-005-11, A10 | unit and integration with `LocalBlobStore` and a fake S3 client | `services/audits/tests/test_attachments.py` |
| Checklist package | unit | `web/packages/checklist/tests` |
| Start, run, offline queue, conflict, attachments, submit, view | component and axe (IndexedDB in tests through a small in-memory adapter behind the same interface) | `web/remotes/audits/tests/*.test.tsx` |
| AC-005-02, 05 and the full loop in a browser | end to end | `web/e2e/tests/audits.spec.ts` |
| Events stack, audits stack | template tests and synth | `infra/tests/test_events.py`, `test_audits.py` |

## Risks

| # | Risk | Mitigation |
|---|---|---|
| R1 | Events arrive up to a minute late in AWS (relay every minute), so Schedules may show To do just after a start. | The occurrence panel shows "Audit started" from the remote's own state after Start; the relay interval can drop later with an asynchronous nudge from the API. |
| R2 | Large answer payloads on big checklists (hundreds of questions). | Changes are sent as deltas (A9); the audit stores answers in one jsonb row; list queries never load answers. |
| R3 | Offline photos fill browser storage. | Photos are downscaled on the device to at most 2,560 pixels on the long side before storing (canvas, no package); storage errors show "Not enough space on this device". |
| R4 | Mandatory setup fields are enforced by the remote only (A8). | Recorded; a later change can send associations by event to the audits service. |
| R5 | The relay and consumers add moving parts. | One shared implementation, dead-letter queues with alarms, inbox idempotency, and an e2e test that crosses services through them. |

## Traceability

| Spec item | Plan section | Tasks |
|---|---|---|
| FR-005-28 to 30, A1 to A6, A12 | Shared package, Forms, Schedules | T1 to T3 |
| FR-005-31 to 33, A7, A8 | Platform | T4 |
| FR-005-01 to 07 | Audits service, Audits remote | T5, T6, T7, T12 |
| FR-005-08 to 16, BR-005-04 to 06 | Audits service, Checklist package, Audits remote | T7, T10, T13, T14 |
| FR-005-12, BR-005-07, A10 | Audits service, Audits remote | T9, T15 |
| FR-005-17 to 21 | Audits service, Audits remote | T8, T16 |
| FR-005-22 to 27 | Audits service, Audits remote | T8, T11, T16 |
| AWS, local | AWS resources, Local development | T17, T18 |
| AC-005-01 to 13 | Test plan | T1 to T19 |
