# 009. Tasks

RPI phase 2 output. Follow in order; one pull request per task or small group; every task test first. Each group ships on its own.

Board: feature #255; tasks T1 to T27 are #296 to #322 in order (T1 #296, T10 #305, T20 #315, T27 #322).

## Group 1: workflow and approvals

| # | Task | FR / AC | Files | Done when | Status |
|---|---|---|---|---|---|
| T1 | Shared and platform: event routes (A2); catalogue rows `feat:workflows` and `feat:approvals` (each later group adds its own rows when it ships) | A2, plan Constitution check | `services/shared/*`, `services/platform/*`, tests | routes tests pass; grants carry the new rows | todo |
| T2 | Workflows service skeleton, migration (tables, row-level security, grants), workflow CRUD with levels, archive, restore | FR-009-01, 02, AC-009-10 | `services/workflows/*` | migrations up and down; cross-tenant test for every table | todo |
| T3 | Workflows consumer: matching (A4), approvals and levels, decisions with comments and signatures (A5), `approval.*` events, overdue sweeper (A6) | FR-009-03, 05 to 07, BR-009-01, 02, AC-009-01 to 03 | `consumer_app.py`, `routes/approvals.py`, `sweeper_app.py`, tests | AC-009-01 to 03 at service level | todo |
| T4 | Audits and actions: `approval_status`, apply `approval.*` (A3); analytics excludes pending; notifications system types `approval_waiting`, `approval_decided` | FR-009-04, 06 to 08 | `services/audits/*`, `services/actions/*`, `services/analytics/*`, `services/notifications/*`, tests | existing suites green; rejection reopens or rejects with the comment | todo |
| T5 | Workflows remote: Workflows list and editor, Pending approvals, approval panel with signature pad exposed to audits and actions remotes | FR-009-01, 02, 05, 06, AC-009-11 | `web/remotes/workflows/*`, audits and actions remotes, tests | axe clean; size budgets pass | todo |
| T6 | Infra, CI, local and e2e for group 1; end to end approvals spec | plan AWS resources, AC-009-01 to 03 | `infra/*`, `.github/workflows/ci.yml`, `tools/*`, `web/e2e/*` | synth passes; e2e suite passes | todo |

## Group 2: media gallery

| # | Task | FR / AC | Files | Done when | Status |
|---|---|---|---|---|---|
| T7 | Audits and actions: `media.added` and `media.removed` events, internal `media_link`; backfill operation for existing files | A2, A7, FR-009-13 | `services/audits/*`, `services/actions/*`, tests | one event per file; removal and archive send removed | todo |
| T8 | Media service: skeleton, index consumer, gallery API with filters and search, item detail and download link | FR-009-09 to 11, AC-009-04, 10 | `services/media/*` | AC-009-04; cross-tenant tests | todo |
| T9 | Media reports: queue, PDF build, bucket, list and download (A8) | FR-009-12, AC-009-05 | `services/media/*`, tests | AC-009-05; 201 items refused | todo |
| T10 | Media remote, infra, CI, local, e2e media spec | FR-009-09 to 12, AC-009-11 | `web/remotes/media/*`, `infra/*`, `tools/*`, `web/e2e/*` | axe clean; synth and e2e pass | todo |

## Group 3: management view and configuration health

| # | Task | FR / AC | Files | Done when | Status |
|---|---|---|---|---|---|
| T11 | Platform internal `team`; analytics management routes (managers, contracts, benchmarking) | FR-009-14 to 16 | `services/platform/*`, `services/analytics/*`, tests | figures match a seeded data set by hand | todo |
| T12 | Health checks: internal operations in actions, forms, schedules, platform, notifications; analytics `health` routes and stored results (A9) | FR-009-17 | services as listed, tests | each check finds its seeded gap and links to the fix | todo |
| T13 | Analytics remote pages Management view and Configuration health; e2e management spec | FR-009-14 to 17, AC-009-11 | `web/remotes/analytics/*`, `web/e2e/*` | axe clean; e2e passes | todo |

## Group 4: governance and audit trail

| # | Task | FR / AC | Files | Done when | Status |
|---|---|---|---|---|---|
| T14 | Platform governance settings, endpoints, `/me` fields, internal `governance` (A10) | FR-009-18, 20 | `services/platform/*`, tests | settings saved and logged; defaults restored | todo |
| T15 | Audits apply location capture and accuracy at start and submit; positions stored; remote captures position and stamps photos with the original kept | FR-009-19, AC-009-06 | `services/audits/*`, `web/remotes/audits/*`, tests | AC-009-06 | todo |
| T16 | Audit trail: `activity.recorded` from every service's log writer, platform consumer, API with filters and export, per service backfill (A11) | FR-009-21, AC-009-07 | `services/shared/*`, every service, `services/platform/*`, tests | AC-009-07; cross-tenant tests | todo |
| T17 | Configuration remote: Governance and Audit trail pages; tenant date format applied by the UI kit date display; e2e governance spec | FR-009-18, 20, 21, AC-009-11 | `web/remotes/configuration/*`, `web/packages/ui-kit/*`, `web/e2e/*` | axe clean; e2e passes | todo |

## Group 5: billing and licences

| # | Task | FR / AC | Files | Done when | Status |
|---|---|---|---|---|---|
| T18 | Platform: plan requests, support command `plan set`, billing API (A12) | FR-009-22 to 24, AC-009-12 | `services/platform/*`, tests | AC-009-12 at service level; owner only | todo |
| T19 | Configuration remote Billing page; e2e billing spec | FR-009-22, 23, BR-009-04, AC-009-11, 12 | `web/remotes/configuration/*`, `web/e2e/*` | axe clean; no card fields anywhere; e2e passes | todo |

## Group 6: people seen and group audits

| # | Task | FR / AC | Files | Done when | Status |
|---|---|---|---|---|---|
| T20 | Shared and forms: checklist `personSeen` setting (A13); builder control | FR-009-26 | `services/shared/*`, `services/forms/*`, `web/remotes/forms/*`, tests | old content parses as off | todo |
| T21 | Audits: people seen and group audits CRUD, start with person seen, group start, report and analytics carry the person | FR-009-25 to 28 | `services/audits/*`, `services/reports/*`, `services/analytics/*`, tests | group start creates all audits or none; cross-tenant tests | todo |
| T22 | Configuration and audits remotes: People seen, Group audits, start dialogs; e2e group audits spec | FR-009-25 to 28, AC-009-11 | remotes, `web/e2e/*` | axe clean; e2e passes | todo |

## Group 7: action schedules and webhooks

| # | Task | FR / AC | Files | Done when | Status |
|---|---|---|---|---|---|
| T23 | Actions: action schedules CRUD and sweeper (A14) | FR-009-29, 30, AC-009-08 | `services/actions/*`, tests | AC-009-08 including a repeated sweeper run | todo |
| T24 | Actions remote: Action schedules list, calendar, summary and editor | FR-009-29, AC-009-11 | `web/remotes/actions/*`, tests | axe clean; size budget passes | todo |
| T25 | Notifications: webhooks, secrets, signed delivery, retries, pause, address checks, delivery log, send test (A15) | FR-009-31, 32, BR-009-06, AC-009-09 | `services/notifications/*`, tests | AC-009-09; private, loopback and link local addresses refused | todo |
| T26 | Notifications remote: Webhooks pages | FR-009-31, AC-009-11 | `web/remotes/notifications/*`, tests | axe clean; secret shown once | todo |
| T27 | Infra, CI, local and e2e for groups 2 to 7 remaining pieces; screen coverage and README | plan AWS resources | `infra/*`, `.github/workflows/ci.yml`, `tools/*`, `web/e2e/*`, `specs/screen-coverage.md`, `README.md` | synth and full e2e pass; docs tests pass | todo |

## Implementation log

- 20-12-2026: tasks written with spec, research and plan in one pull request (constitution amendment 1).
