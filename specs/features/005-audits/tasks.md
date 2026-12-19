# 005. Tasks

Plan approved by merge (constitution amendment 1). Board: feature #155; tasks T1 to T19 are #156 to #174 in order.

RPI phase 2 output, phase 3 input. Each task leaves the build green. Every backend task includes its cross-tenant test, activity log assertions and OpenAPI update; every remote task includes axe checks and keeps the size check green. "AWS-only" marks checks deferred to the product owner.

## Group 1: events and access

| # | Task | FR / AC | Files | Done when | Status |
|---|---|---|---|---|---|
| T1 | Shared: move checklist content and scoring to `getaudits_shared.checklist` (forms imports it), add `validate_answer`; `events`, `outbox`, `relay` (SNS and HTTP transports), `consumer` (inbox, SQS batches, partial failures) | A1 to A5 | `services/shared/src/getaudits_shared/{checklist,field_types,events,outbox,relay,consumer}.py`, forms imports, tests | shared tests pass; forms suite unchanged | done |
| T2 | Forms: migration 0002 outbox and relay role; every change audits needs enqueues `checklist.changed`; `relay_app`; `republish` command | FR-005-30, A6 | `services/forms/migrations/versions/0002_outbox.py`, `routes/*.py`, `events.py`, `relay_app.py`, `republish.py`, tests | event written in the publish transaction; republish idempotent; cross-tenant outbox test | todo |
| T3 | Schedules: migration 0005 outbox, inbox and relay role; `apply_audit_event` returns refusal reasons; `consumer_app` for audit kinds, enqueues `occurrence.link_refused`; `relay_app` | FR-005-28, 29, A12 | `services/schedules/...`, tests | repeated events change nothing; refusal sends link refused; schedules suite passes | todo |
| T4 | Platform: `feat:audits` on with ceilings and extras; grant rows and dimensions for audits; `GET /audit-picks`, `GET /audit-setup` | FR-005-31 to 33, FR-005-02 to 04, A7, A8 | `services/platform/src/getaudits_platform/features.py`, `routes/grants.py`, `routes/audit_picks.py`, schemas, tests, `openapi.json` | ceilings and extras per tier; picks in scope only; setup fields from associations | todo |

## Group 2: audits service

| # | Task | FR / AC | Files | Done when | Status |
|---|---|---|---|---|---|
| T5 | Service skeleton from schedules: settings, app, access (grant, scope, own only), migration 0001 (roles, schema, tables, row-level security, grants, relay functions), `migrate_app`, `export_openapi` | A2, A11, A13, AC-005-13 | `services/audits/*` | migrations up and down; cross-tenant test for every table; health and auth tests | todo |
| T6 | Consumer: `checklist.changed` stores a copy; `occurrence.link_refused` clears the link and logs it; `relay_app` | FR-005-29, 30, A4, A12 | `consumer_app.py`, `relay_app.py`, tests | copies idempotent by version id; link refused logged | todo |
| T7 | Start and answer: `GET /checklists/startable`, `POST /audits` (report number, location copy, setup answers, occurrence id, `audit.started`), `GET /audits/{id}`, `PUT /audits/{id}/answers` (revisions, BR-005-05, running score) | FR-005-01 to 05, 08 to 11, 15, 16, AC-005-06, 07, 10, 12 | `routes/audits.py`, `answers.py`, tests | AC-005-06, 07, 10, 12 pass; activity per save | todo |
| T8 | List and lifecycle: `GET /audits` (filters, search, sort, paging, archived, own only), submit (problems, score of record, `audit.submitted`), reopen (`audit.reopened`), archive, restore, cancel, activity | FR-005-17 to 27, AC-005-01, 03, 08, 09 | `routes/audits.py`, `submit.py`, tests | AC-005-01, 03, 08, 09 pass | todo |
| T9 | Attachments: `BlobStore` with `S3BlobStore` and `LocalBlobStore`, create with presigned POST, complete with magic bytes, link, remove; required photo counted at submit; local signed file route | FR-005-12, BR-005-07, A10, AC-005-04, 11 | `blobs.py`, `routes/attachments.py`, tests | AC-005-04, 11 pass; S3 calls checked against a fake client | todo |

## Group 3: screens

| # | Task | FR / AC | Files | Done when | Status |
|---|---|---|---|---|---|
| T10 | `@getaudits/checklist` package from the forms preview code (types, visibility, score, problems); forms remote uses it | A15 | `web/packages/checklist/*`, `web/remotes/forms/src/...`, tests | package tests (same cases as Python); forms tests unchanged | todo |
| T11 | Audits remote skeleton, host menu "Audits", generated client, Audits list (columns, filters, chips, search, sort, paging, archived) | FR-005-22 to 26 | `web/remotes/audits/*`, `web/host/public/remotes.json` | list tests and axe; size within budget | todo |
| T12 | Start screen: two modes, checklists by department with versions, locations, date, auditor, setup fields, `?occurrence=` prefill; schedules occurrence panel "Start audit" and "Open audit" | FR-005-01 to 07 | `web/remotes/audits/src/start/*`, `web/remotes/schedules/src/...`, tests | start tests and axe | todo |
| T13 | Run screen: pages with search, sections, ten field controls, conditions, notes, running score, progress | FR-005-08 to 11, 16, AC-005-07 | `web/remotes/audits/src/run/*`, tests | every field type tested; axe | todo |
| T14 | Saving and offline: change queue with revisions, IndexedDB adapter, retry and back-off, save status live region, conflict reload offer, leave warning | FR-005-13 to 15, A9, A14, AC-005-05, 06 | `web/remotes/audits/src/run/queue.ts`, `store.ts`, tests | queue tests with the in-memory adapter; conflict test | todo |
| T15 | Attachments UI: camera and file input, downscale, offline waiting files, upload with presigned POST, thumbnails and viewer, remove | FR-005-12, AC-005-04 | `web/remotes/audits/src/run/attachments/*`, tests | upload and offline tests; axe | todo |
| T16 | Submit and view: problems list with links, submit, read-only view with section scores and failed answers, reopen with reason, archive, restore, cancel, activity | FR-005-17 to 21, 27, AC-005-03, 08 | `web/remotes/audits/src/view/*`, tests | view tests and axe | todo |

## Group 4: AWS, end to end and docs

| # | Task | FR / AC | Files | Done when | Status |
|---|---|---|---|---|---|
| T17 | AWS: events stack (topic, queues, dead-letter queues, filter policies, alarms); relay functions for forms, schedules and audits; consumer functions for schedules and audits; audits stack with the attachments bucket; base repository and CloudFront route; CI areas and deploy jobs | A3, A4, A10, AWS resources | `infra/stacks/{events,audits}.py`, `infra/stacks/{forms,schedules,base}.py`, `infra/app.py`, `.github/workflows/ci.yml`, `tools/ci_changes.py`, tests | `cdk synth` for dev and pilot; infra tests; AWS-only: events flow in dev | todo |
| T18 | Local stack and e2e: audits service, consumers, relay loop and local blob folder in `tools/local-stack.py` and the e2e stack; gateway route | A3, A17 | `tools/local-stack.py`, `web/e2e/stack/*`, `web/e2e/playwright.config.ts`, tests | existing e2e still pass with the new processes | todo |
| T19 | End to end and docs: start from an occurrence, answer with a photo, go offline and back, submit, occurrence completed, score and rating in the list; README Audits section, runbook, screen coverage | AC-005-01, 02, 04, 05 | `web/e2e/tests/audits.spec.ts`, `README.md`, `docs/runbook.md`, `specs/screen-coverage.md` | e2e passes; docs tests pass | todo |

## Implementation log
- 20-12-2026, T1 implemented (#156). Evidence: `services/shared/tests/test_checklist_answers.py` (32: every field type's valid answers pass and invalid ones are refused with a code, conditional questions follow the answer, failed answers are the visible failed options); `test_events_backbone.py` (10: routes and filter policies, unknown kinds refused, enqueue bound to the tenant and invisible to another, relay in creation order and marked sent once, a failed send leaves events pending, SNS publish with the kind attribute, HTTP batches per consumer, an event applied once on redelivery, failures and unreadable messages reported while the rest apply, SNS envelopes read and other kinds ignored, the consumer app's partial batch answer); the moved `test_checklist.py` and `test_score_cases.py` pass from the shared package; shared suite 195 passed, forms suite 106 passed. Decisions: (1) forms imports the checklist and field type modules from the shared package instead of re-exporting them (plan A5 updated); (2) the outbox stores the whole event as its `data`, so the relay function returns events ready to send; (3) the relay functions limit a batch to 500 rows; (4) the consumer app takes a pool factory rather than a role to switch to, because `SET ROLE` would pin RDS Proxy connections (the repository's pinning check caught the first version); (5) `outbox.py` builds DDL from names checked by `_names`, so ruff's S608 is ignored for that file only (`pyproject.toml`); (6) `boto3` (approved in 002 A1, plan A18) is a dependency of the shared package, imported only when the SNS transport is used.
