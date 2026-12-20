# 009. Tasks

RPI phase 2 output. Follow in order; one pull request per task or small group; every task test first. Each group ships on its own.

Board: feature #255; tasks T1 to T27 are #296 to #322 in order (T1 #296, T10 #305, T20 #315, T27 #322); T28 to T31 are #326 to #329.

## Group 1: workflow and approvals

| # | Task | FR / AC | Files | Done when | Status |
|---|---|---|---|---|---|
| T1 | Shared and platform: event routes (A2); catalogue rows `feat:workflows` and `feat:approvals` (each later group adds its own rows when it ships) | A2, plan Constitution check | `services/shared/*`, `services/platform/*`, tests | routes tests pass; grants carry the new rows | done |
| T2 | Workflows service skeleton, migration (tables, row-level security, grants), workflow CRUD with levels, archive, restore | FR-009-01, 02, AC-009-10 | `services/workflows/*` | migrations up and down; cross-tenant test for every table | done |
| T3 | Workflows consumer: matching (A4), approvals and levels, decisions with comments and signatures (A5), `approval.*` events, overdue sweeper (A6) | FR-009-03, 05 to 07, BR-009-01, 02, AC-009-01 to 03 | `consumer_app.py`, `routes/approvals.py`, `sweeper_app.py`, tests | AC-009-01 to 03 at service level | done |
| T4 | Audits and actions: `approval_status`, apply `approval.*` (A3); analytics excludes pending; notifications system types `approval_waiting`, `approval_decided` | FR-009-04, 06 to 08 | `services/audits/*`, `services/actions/*`, `services/analytics/*`, `services/notifications/*`, tests | existing suites green; rejection reopens or rejects with the comment | done |
| T5 | Workflows remote: Workflows list and editor, Pending approvals, approval panel with signature pad exposed to audits and actions remotes | FR-009-01, 02, 05, 06, AC-009-11 | `web/remotes/workflows/*`, audits and actions remotes, tests | axe clean; size budgets pass | done |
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
| T18 | Platform: subscriptions, billing profile, Razorpay client and signed webhooks applied once, invoices list, renewals and read only state, support command `plan set` (A12, A19, A20) | FR-009-22 to 24, 33, 34, AC-009-12 | `services/platform/*`, tests | AC-009-12 against a fake Razorpay server; bad signature refused; owner only | todo |
| T19 | Configuration remote Billing page with hosted checkout, invoices and export; renewal banner in the host; e2e billing spec with the fake provider | FR-009-22 to 24, 33, BR-009-04, AC-009-11, 12 | `web/remotes/configuration/*`, `web/host/*`, `web/e2e/*` | axe clean; no card fields anywhere; e2e passes | todo |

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

## Group 8: sign-in methods per tenant (product owner, 20-12-2026)

| # | Task | FR / AC | Files | Done when | Status |
|---|---|---|---|---|---|
| T28 | Research note: confirm each Cognito capability in A17 against AWS documentation (passwordless SMS sign-in, feature plan, triggers, per tenant limits) and record sources; narrow the spec where needed | FR-009-35 to 37, A17 | `specs/features/009-demo-modules/research.md`, `plan.md` | every A17 point has a source or a recorded change | todo |
| T29 | Platform: sign-in methods and password expiry in governance, user mobile and verification, pre-authentication trigger, `mustChangePassword` on `/me` | FR-009-35 to 37, AC-009-13 | `services/platform/*`, tests | AC-009-13 against a fake Cognito and SMS sender; cross-tenant tests | todo |
| T30 | Host and configuration remote: tenant sign-in address, mobile code sign-in, change password when expired, governance sign-in section | FR-009-35 to 37, AC-009-11, 13 | `web/host/*`, `web/remotes/configuration/*`, tests | axe clean; host budget passes | todo |
| T31 | Infra: Cognito triggers and settings, SNS SMS permission, `sms_enabled`, Razorpay secret and public webhook route; runbook steps for DLT registration and Razorpay keys | A17 to A19 | `infra/*`, `docs/runbook.md`, tests | template tests and `cdk synth` pass | todo |

## Implementation log

- 20-12-2026: tasks written with spec, research and plan in one pull request (constitution amendment 1).
- 20-12-2026: product owner decisions: payments through an Indian provider (Razorpay, spec Q5), sign-in by email and password or mobile and one-time code per tenant with single sign-on later (spec Q4), AI through Amazon Bedrock (feature 010). Spec FR-009-22 to 24 and 33 to 37, AC-009-12 and 13, plan A12 and A16 to A20 updated; T18 and T19 rewritten; group 8 (T28 to T31) added.
- 21-12-2026, T1 done. Evidence: `services/shared/src/getaudits_shared/events.py` knows `approval.started`, `approval.decided`, `media.added`, `media.removed` and `activity.recorded` (`test_009_kinds_are_known_before_their_consumers_exist`); `features.py` rows `feat:workflows` (Full only) and `feat:approvals` (Full full, Lite edit, Guest off), and access grants for the `workflows` service carry both with the audits scope (`test_009_workflow_rows_are_live_with_their_ceilings`, `test_workflows_grant_carries_the_009_rows`). Shared 351 and platform 488 passed.
- 21-12-2026, T1 deviation: plan A2 routes the new kinds to their consumers, but a route to a service whose consumer does not exist yet would make the local relay post to nothing and the events stack subscribe a missing queue. As in 006 T1, the kinds are known now with no consumers; each consumer (workflows, media, platform, audits, actions, notifications, analytics) joins `ROUTES` in the task that builds its consumer. The `audit.submitted` and `action.changed` routes to workflows join in T3.
- 21-12-2026, T2 done. Evidence: `services/workflows` with migration 0001 (tables `workflows`, `approvals`, `approval_steps`, `activity_log`, outbox and inbox; forced row-level security; app role cannot delete; activity log append only), tested up and down with a cross-tenant check per table (`test_migration_0001.py`); workflow list, read, create, edit with version check, archive and restore, with scope reach and the activity log (`test_workflows_api.py`); OpenAPI file and its snapshot test. Workflows 30 passed, tools 308, shared and platform 839.
- 21-12-2026, T2 deviation: a workflow's levels are a JSON array on the workflow row, not a `workflow_levels` table (spec data table). An edit replaces the whole chain and the app role has no delete right, so a table would need deletes or tombstones; each approval already copies the chain it runs. Priority and action type labels are kept once each, compared without case. The workflows CI job is added now so its tests run on every change; the Dockerfile, image build, deploy, runbook steps and local stack come with T6, as that task lists.
- 21-12-2026, T3 done. Evidence: `engine.py` (matching, levels, decisions, cancellation, events), `consumer_app.py`, `routes/approvals.py`, `sweep.py` and `sweeper_app.py`, migration 0002 (`workflows.tenants_with_overdue` through the no-login role `workflows_job`). `test_approvals.py`: AC-009-01 (70 held through two levels, the second needing all of a role; 90 not held), AC-009-02 (no, foreign or missing signature refused; an uploaded PNG kept and linked), AC-009-03 (rejection needs a comment; the reason travels in `approval.decided`), BR-009-01 (submitter levels skipped with the reason; the manager level resolved; only the submitter means approved), BR-009-02 (an edit leaves a running chain alone), action matching by priority without case, cancellation, redelivery, platform outage retried, overdue noticed once, reach and tenants (AC-009-10). Workflows 44 passed, platform 489, tools 308.
- 21-12-2026, T3 deviations: (1) the workflows routes in `ROUTES` join in T6 with the consumer's queue and local stack, not in T3 as the T1 entry said, so no queue fills before its consumer exists; T3 tests the consumer app directly. (2) `audit.reopened` and `audit.archived` also go to workflows, to cancel a pending approval whose audit moved on (plan A2). (3) The platform internal `user` now also returns `manager_id` and `role_ids` (plan A4), for the submitter's manager level and the submitter role scope. (4) The Approver filter (FR-009-05): `me` lists approvals the caller decides now, `none` those they do not, `any` both; the recording shows the options but not their rule (recommended option, for the product owner's review). (5) Signature keys are `<tenant>/signatures/<approval>/<level>/<user>/<id>` with no file suffix (local blob keys allow letters, digits, `-` and `_` only); a decision must name a key of exactly that form for the caller and level.
- 21-12-2026, T4 done. Evidence: `approval.*` route to audits, actions, notifications and analytics (`test_approval_events_reach_the_records_notifications_and_analytics`). Audits migration 0005 and actions migration 0008 add `approval_status` and `approval_id`; their consumers hold a submitted record pending, release it on approval or cancellation, and on a rejection reopen the audit (`audit.reopened`) or send the action back (`action.changed` rejected) with the comment, writing the record's activity log at each step (`services/audits/tests/test_approvals_009.py`, `services/actions/tests/test_approvals_009.py`); a new submission starts with no approval. Analytics migration 0005 keeps approval states apart from audit facts, and pending audits stay out of scores and count in volume only with in progress on (`test_pending_approval_is_out_of_scores_and_counts_only_with_in_progress`). Notifications migration 0004 adds the system notifications `approval_waiting` (approvers, once more when overdue) and `approval_decided` (the submitter, with a rejection's reason) (`services/notifications/tests/test_approvals_009.py`). Shared 352, audits 138, actions 192, analytics 168, notifications 113, infra 126, tools 336 passed; audits, actions and analytics remotes 71, 72 and 48.
- 21-12-2026, T4 decisions: (1) While an approval is pending, the action's normal reviewer can neither close nor reject it (409 `approval_pending`; the review ability is off); FR-009-04 names closing only, and rejecting would end the approval behind its approvers' backs. (2) FR-009-08 (analytics settings offer Approved and Rejected): analytics removes a reopened audit, so a rejected audit has no submitted figure to count; the settings page states the rule instead of new switches: pending counts with in progress, approved counts as submitted, rejected is reopened and counts as in progress. Product owner to review. (3) Analytics keeps approval states in their own table, so the order `audit.submitted` and `approval.*` arrive in does not matter.
- 21-12-2026, T5 done. Evidence: `web/remotes/workflows` (Workflows list with audit and action tabs, search, archive and restore; the editor with scope, conditions and 1 to 5 levels; Pending approvals with counts, the Approver filter, Waiting and Overdue; the approval page with chain, history, signatures and the decision; a signature pad with a typed name alternative), 23 tests with axe on every page (`workflows.test.tsx`, `approvals.test.tsx`), size budgets and the federation check pass. Platform `GET /workflow-picks` (`test_workflow_picks.py`, cross-tenant). The audits and actions remotes show the approval state with a link (`view.test.tsx`, `action.test.tsx`). CI: the `workflows_remote` area, its client check in the web job; its deploy job and e2e come with T6.
- 21-12-2026, T5 deviations: (1) No approval panel inside the audits and actions remotes: remotes never import each other, so the approval page is a workflows screen and the records link to it (plan A21, spec FR-009-05). (2) New platform read `GET /workflow-picks` for names and pickers, as the other modules' pick reads (plan A21). (3) Signatures upload with a presigned POST form, as audits attachments do, not a PUT; the typed name alternative is written out as the image (plan A5). (4) The workflows service keeps its two `LevelOut` models: merging them removed two published schema names, which the contract check refuses as breaking; the remote imports the generated name under an alias. (5) CodeAnt on #405: a late event of an older approval could take over a newer one; approval events now carry the approval's `started_at`, and audits and actions drop events of an approval that started before the record's latest submission; the actions public submit now clears the approval state as the portal submit does (`test_late_events_of_an_older_approval_never_take_over`, `test_third_party_works_and_submits_their_action`).
