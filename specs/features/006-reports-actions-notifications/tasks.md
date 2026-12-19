# 006. Tasks

RPI phase 2 output. Follow in order; one pull request per task or small group; every task test first.

Board: feature #190; tasks T1 to T30 are #191 to #220 in order (T1 #191, T10 #200, T20 #210, T30 #220).

## Group 1: shared, events and the services that feed 006

| # | Task | FR / AC | Files | Done when | Status |
|---|---|---|---|---|---|
| T1 | Shared: event routes and kinds (A2), `internal.py` (A3), blob store moved from audits (A11), CSV export helper (A23), once-only sweeper helper (A13) | FR-006-41, 43, A2, A3, A11, A13, A23 | `services/shared/src/getaudits_shared/*`, tests, audits imports | unit tests pass; audits suite unchanged | done |
| T2 | Platform: catalogue rows and extras (A22), internal app with `recipients` and `user` (A4) | FR-006-44, A4, A22 | `services/platform/src/getaudits_platform/features.py`, `internal_app.py`, tests | ceilings per tier; recipients by users, roles and hierarchy level, active only, cross-tenant refused | done |
| T3 | Schedules: `occurrence.changed` on skip; missed sweeper (A13) | FR-006-34, A13 | `services/schedules/src/getaudits_schedules/*`, tests | one event per skip and per missed occurrence | done |
| T4 | Audits: richer `audit.submitted`, `audit.archived`, internal app (`submitted_audit`), export and saved views | FR-006-29, 41, 42, A4, A23 | `services/audits/src/getaudits_audits/*`, tests, `openapi.json` | payload fields per A2; internal read refuses unsubmitted and other tenants; CSV per AC-006-11 | done |

## Group 2: actions service

| # | Task | FR / AC | Files | Done when | Status |
|---|---|---|---|---|---|
| T5 | Service skeleton from audits: settings, app, access, migration 0001 (A5 tables, row-level security, grants, relay functions, third-party security definer functions), `migrate_app`, `export_openapi`, relay | A5, AC-006-12 | `services/actions/*` | migrations up and down; cross-tenant test for every table; health and auth tests | done |
| T6 | Configurations and assignee rules: CRUD, versions, default (A6), change logs, matching (A9) | FR-006-04, 23, 24, A6, A9 | `routes/configurations.py`, `routes/assignee_rules.py`, tests | default cannot be archived; most specific match wins | done |
| T7 | Raise: manual from audit question and ad hoc, automatic on `audit.submitted` (consumer), numbering, routing, repeat detection, duplicate rule | FR-006-01 to 07, A8 to A10, AC-006-01, 06 | `routes/actions.py`, `consumer_app.py`, `raise.py`, tests | AC-006-01, 06 pass | todo |
| T8 | Work and close: start, evidence (presigned upload, sniff, remove), resolution, submit checks, review close or reject, reopen, archive, restore, activity, `action.changed` | FR-006-08 to 11, 14, 15, BR-006-03, AC-006-02, 03 | `routes/lifecycle.py`, `routes/evidence.py`, tests | AC-006-02, 03 pass; reviewers never review their own submission | todo |
| T9 | Extensions: request, one pending, approve or reject, due date change, review list | FR-006-12, 13, AC-006-04 | `routes/extensions.py`, tests | AC-006-04 passes | todo |
| T10 | List, overview, filter options, export, saved views; due sweeper (A13) | FR-006-16, 30, A13, A23, AC-006-11 | `routes/list.py`, `sweeper_app.py`, tests | overview counts match rows; reminders fire once | todo |
| T11 | Third parties: codes, sessions, public endpoints (A12) | FR-006-20 to 22, BR-006-08, AC-006-05 | `routes/public.py`, tests | AC-006-05 passes; uniform answers; rate limits; scope limited to the email | todo |

## Group 3: actions screens

| # | Task | FR / AC | Files | Done when | Status |
|---|---|---|---|---|---|
| T12 | Actions remote skeleton from audits; generated clients; Manage actions list with overview, toggles, filters, columns, export, saved views | FR-006-16, 30 | `web/remotes/actions/*` | component and axe tests; size budget | todo |
| T13 | Action page and Create action dialog (exposed `./RaiseAction`) | FR-006-01, 02, 09 to 11, 15, 17 | `src/action/*`, `src/raise/*`, tests | statuses drive buttons; missing items named on submit | todo |
| T14 | My actions and Extension review | FR-006-12, 13, 18 | `src/mine/*`, `src/extensions/*`, tests | tabs and search work; one pending request rule shown | todo |
| T15 | Action settings and Assignee rules screens with change logs | FR-006-23, 24 | `src/settings/*`, `src/assignees/*`, tests | every FR-006-23 setting editable and saved | todo |
| T16 | Third-party assignee page (`./AssigneePage`): email, code, my actions, work and submit | FR-006-21, 22 | `src/public/*`, tests | code flow and errors accessible | todo |
| T17 | Audits remote: actions per question and Raise action on run and view; Export and saved views on the list | FR-006-19, 29 | `web/remotes/audits/src/*`, tests | raise from a question links back; export honours filters | todo |

## Group 4: reports

| # | Task | FR / AC | Files | Done when | Status |
|---|---|---|---|---|---|
| T18 | Reports service skeleton, migration (A14), consumer copies (`audit.submitted`, `action.changed`, withdraw on reopen and archive), relay | A14, BR-006-05 | `services/reports/*` | cross-tenant tests; withdrawn on reopen | todo |
| T19 | Report model from the audits internal read (A15); `GET /reports/{audit_id}` | FR-006-25, A15 | `model.py`, `routes/reports.py`, tests | every part of FR-006-25 present; history of 4 | todo |
| T20 | PDF with `reportlab` (A16), storage, `report.ready`, signed links (A17) | FR-006-26, A16, A17, AC-006-07, 14 | `pdf.py`, `routes/files.py`, tests | AC-006-07, 14 pass on the PDF bytes; links expire | todo |
| T21 | Report settings and logos, preview; summary reports (JSON, PDF, CSV) | FR-006-27, 28 | `routes/settings.py`, `routes/summary.py`, tests | per-checklist override wins; summaries match the copies | todo |
| T22 | Reports remote: report view (SVG chart and table), settings with preview and logo upload, summary reports | FR-006-25, 27, 28 | `web/remotes/reports/*` | component and axe tests; size budget | todo |

## Group 5: notifications

| # | Task | FR / AC | Files | Done when | Status |
|---|---|---|---|---|---|
| T23 | Notifications service skeleton, migration (A18), email transports (A19), templates with defaults and placeholders | FR-006-32, A18, A19, BR-006-06 | `services/notifications/*` | escaped placeholders; cross-tenant tests | todo |
| T24 | Consumer: distribution rules on `report.ready`, system notifications, custom notifications, recipients (A20), suppressions, SES events to deliveries | FR-006-31, 33 to 35, 37, A20, BR-006-07, AC-006-08 to 10 | `consumer_app.py`, `send.py`, tests | AC-006-08, 09, 10 pass | todo |
| T25 | In-app list and unread count, preferences, channels summary, delivery log with CSV, broadcasts and acknowledgements, escalation sweeper | FR-006-36 to 40, AC-006-13 | `routes/*`, `sweeper_app.py`, tests | AC-006-13 passes; 90-day expiry | todo |
| T26 | Notifications remote: in-app list, system and custom notifications, templates, distribution rules, channels, delivery log, broadcasts, my preferences | FR-006-31 to 40 | `web/remotes/notifications/*` | component and axe tests; size budget | todo |
| T27 | Host: unread count, broadcast banner, public `/assignee` route (A21) | FR-006-21, 36, 39, A21 | `web/host/src/*`, `web/packages/host-contract/*`, tests | banner acknowledges; public route shows only the assignee page | todo |

## Group 6: AWS, end to end and docs

| # | Task | FR / AC | Files | Done when | Status |
|---|---|---|---|---|---|
| T28 | Stacks: events queues, actions, reports and notifications stacks, internal functions, sweepers, SES configuration set and events, base routes and repositories; CI areas and deploy jobs; runbook | AWS resources | `infra/*`, `.github/workflows/ci.yml`, `tools/ci_changes.py`, `docs/runbook.md`, tests | template tests and synth pass for dev and pilot | todo |
| T29 | Local stack and e2e stack: new services, consumers, internal apps, sweepers, file mail, link key | A1, Local development | `tools/local-stack.py`, `web/e2e/stack/*`, `web/e2e/playwright.config.ts`, tests | existing e2e still pass with the new processes | todo |
| T30 | End to end and docs: action loop from a failed answer to closed, third party code, report and PDF, distribution email, in-app notification; README sections; screen coverage | AC-006-01, 02, 05, 07, 08, 09 | `web/e2e/tests/*.spec.ts`, `README.md`, `specs/screen-coverage.md` | e2e passes; docs tests pass | todo |

## Implementation log

- 19-12-2026, T1 done (#191). Shared gains `internal.py` (internal app, `InvokeTransport`, `HttpInvokeTransport`, `InternalRefusal`, `InternalCallError`), `csvexport.py` (BOM, formula guard, 10,000 row limit) and `sweeper.py` (per-tenant timed sweep; a failing tenant is rolled back, the others carry on, the run answers 500 so the alarm fires). The blob store moved to `getaudits_shared.blobs`; one change from A11's "unchanged": `LocalBlobStore` now needs its route `prefix` (no `/api/audits` default), because audits and actions both serve `/local-files`. Deviation from A2 (timing only): the four new kinds are in `ROUTES` with no consumers yet; each service adds itself to a kind's targets in the task that builds its consumer (T5 actions, T9 reports, T13 notifications). Naming consumers first would make the local relay post to services that are not running and break the local stack's one-port-per-consumer test. Evidence: shared and audits suites 404 passed; ruff clean; guardrail scan clean.
- 19-12-2026, T2 done (#192). `features.py` turns on `feat:actions`, `feat:action_settings`, `feat:reports`, `feat:distribution` and `feat:notifications_admin` with the FR-006-44 ceilings and extras, and drops the coming-soon rows they replace (`feat:tasks`, `feat:distribution_list`, the coming-soon `feat:reports` and `feat:action_settings`); access grants serve `actions`, `reports` and `notifications` with the audits dimensions (A22). `internal_app.py` answers `recipients` and `user` (A4). Reading of "a level of the people hierarchy" (FR-006-31, 35): `hierarchy_level` is a location hierarchy type id, and the people are those placed on the location's node or on its ancestor of that type (users carry a hierarchy node since 001); the reports-to chain is not used. Active means status active with a licence that has not expired. Evidence: platform suite 401 passed (6 new internal tests, catalogue test, `test_me` sets widened); ruff clean.
- 20-12-2026, T3 done (#193). The skip route enqueues `occurrence.changed` (reason `skipped`, with the reason and who skipped) in the skip's transaction. `missed_app.py` runs the shared sweeper: `schedules.tenants_with_missed(now)` (migration 0006, owned by `schedules_job`, reads five occurrence columns and two schedule columns) lists tenants, then each tenant's newly missed occurrences are claimed with SKIP LOCKED, sent once (reason `missed`) and marked `missed_notified_at`. Added to A13: only occurrences that became missed in the last 24 hours are sent, so the first run after a deploy or an outage does not send old news (a backfill in the migration cannot see tenant rows under forced row-level security). The timer and function are wired in T28 (AWS) and T29 (local stack). Evidence: schedules and shared suites 453 passed (4 new); ruff clean.
- 20-12-2026, T4 done (#194). `audit.submitted` keeps the fields schedules reads and adds FR-006-41's (report number, score, maximum, percentage, rating, failed count, failed question ids and texts, checklist and version, departments, company, location, time zone, audit date, auditor, submitted at). Archive and restore both send `audit.archived` with `archived` true or false and the reason, so reports can withdraw and put back a report (A2 named only the archive). `internal_app.py` answers `submitted_audit` (A4): audit, version content, stored attachments with links; refuses `not_found`, `not_submitted`, `archived`. Links last `getaudits_shared.blobs.LINK_SECONDS` (5 minutes, as for people), not A4's 10: the reports function fetches them at once. `GET /audits/export` (A23) shares the list's filters through one `audit_filters` dependency, so the CSV and the list cannot drift; 15 columns, times as local ISO time with the zone named, 422 `too_many_rows` above 10,000. Saved views live in `getaudits_shared.saved_views` (table SQL, models, `/views` router) so actions reuses them; audits migration 0002 adds `audits.saved_views` with forced row-level security. Evidence: audits suite passed (9 new tests), API change checked not breaking, audits web client regenerated and type checks.
- 20-12-2026, T5 done (#195). `services/actions` copies the audits skeleton: settings, app (health, `/me`, saved views), access (two feature rows, `feat:actions` and `feat:action_settings`, plan A4), migration app, relay, OpenAPI export. Migration 0001 creates every A5 table plus `audit_results`, with forced row-level security, `actions_app` limited to select, insert and update, the shared outbox and saved views. Deviation (plan A5 and A12 updated): the third-party link carries the tenant id, not the tenant code, so third-party tables are ordinary tenant tables and need no security definer functions; codes and tokens stay hashed. CI gains an `actions` area and job (ruff, pytest against Postgres, OpenAPI check, image build); deploy jobs come with T28 and the local stack with T29. Evidence: actions suite 62 passed; CI tests 71 passed; ruff clean.
- 20-12-2026, T6 done (#196). Configurations: list (active or archived, search), add, read, save as a new version with the version it was made from (409 `version_conflict` otherwise), each version kept and readable, archive and restore (409 `default_cannot_archive` for the default), make default, `ensure-default` (spec Q12 settings, safe under concurrent calls through the partial unique index), change log per configuration and for all. Settings follow the recorded key names (research R2): priority choices with exactly one default, shown and mandatory fields, custom fields, evidence and resolution requirements, reopen, extensions, repeat detection, assignment and duplicate rules. Assignee rules: the same lifecycle, filter by type, a person or a third-party email per assignee, one default. `GET /configurations/match` and `GET /assignee-rules/match` share `matching.py` with raising (T7). Migration 0002 adds who created and last changed each one, `last_used_at` and one default rule per tenant. Plan A9 gains the ad hoc rule order. Custom field ids are checked against 002 when an action is raised (T7), not here: the platform owns them. Evidence: actions suite 101 passed (39 new); ruff clean.
