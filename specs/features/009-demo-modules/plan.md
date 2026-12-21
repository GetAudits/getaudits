# 009. Plan

RPI phase 2. Reads spec.md and research.md. No code.

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1); assumptions below are Decided by that merge unless marked otherwise |
| Feature | 009 Demo-only modules |
| Inputs | spec.md, research.md, constitution.md, architecture-decisions.md, 001 to 008 plans |

## Summary

Seven groups that ship on their own, in this order: 1 workflow and approvals (new workflows service and remote), 2 media gallery (new media service and remote), 3 management view and configuration health (analytics), 4 governance and audit trail (platform, audits, configuration remote), 5 billing and licences (platform), 6 people seen and group audits (audits, forms), 7 action schedules (actions) and webhooks (notifications). New services follow the 006 pattern (access grants, outbox, relay, consumer, migration function, OpenAPI contract).

## Assumptions

| # | Assumption | Status |
|---|---|---|
| A1 | Ports: workflows API 8710, consumer 8725, sweeper 8733 (009 T6), relay in the relay loop; media API 8711, consumer 8726. Gateway `/api/workflows/*`, `/api/media/*`; remotes `workflows`, `media`. | Decided |
| A2 | New events: `approval.started`, `approval.decided` (workflows to audits, actions, notifications, analytics); `media.added`, `media.removed` (audits and actions to media); `activity.recorded` (every service to platform, for the audit trail); `audit.submitted`, `action.changed`, `audit.reopened` and `audit.archived` also route to workflows (the last two cancel a pending approval; 009 T3), joining `ROUTES` with the workflows consumer's deployment in T6; `approval.started` is sent at each level start (`change` started, level) and once for an overdue level (`change` overdue); `approval.decided` carries `outcome` approved, rejected or cancelled and the comment; every event kind also routes to notifications for webhooks. | Decided |
| A3 | Approval state: audits and actions gain `approval_status` (none, pending, approved, rejected). On `approval.started` they set pending; on `approval.decided` approved, or rejected with the reopen (audits) or reject (actions) path and the comment. Analytics excludes pending audits from scores (an approval state table, 009 T4); while pending, an action's normal reviewer can neither close nor reject it; a new submission clears the state (portal and public submit), and events of an approval that started before the record's latest submission are dropped (approval events carry `started_at`; CodeAnt on #405). | Decided |
| A4 | Matching: workflows consumer evaluates conditions from the event data (audit percentage and failed count; action priority and type), scope from ids in the event; specificity order per FR-009-03. Level approvers resolved at level start through the platform internal `recipients` (006 A4), excluding the submitter (BR-009-01); the submitter's manager and roles come from the platform internal `user`, which 009 T3 extends with `manager_id` and `role_ids`. A level with no approver left is skipped with the reason in its history; with no level left the approval is approved. | Decided |
| A5 | Signatures: PNG drawn in the browser, or a typed name written out as the image for people who cannot draw (Accessibility), uploaded with a presigned POST form to the workflows bucket (at most 200 KB; as audits attachments, 005 A10), key stored on the step; shown with a 5 minute link. | Decided (changed 21-12-2026, T3 and T5) |
| A6 | Overdue levels: a workflows sweeper every 15 minutes notifies once per overdue level (`notified_overdue_at`). | Decided |
| A7 | Media items come from `media.added` with source, record ids, question id and text, tag ids, kind (photo, video, document from the content type), blob key and bucket owner, size, captured by and at, and filter facets (company, location, checklist, departments, failed, has comment, report number, score, action status); `media.removed` marks the index row removed (009 T8: rows are kept, constitution Article 4, and each event applies only when newer than the row, since queues do not keep order). The media service reads files through presigned links asked from audits and actions internal functions (`media_link`), never their buckets directly. When (009 T7): an audit's files are sent at submit (its facets exist only then) and stay while it is reopened; a removed file and every file of an archived audit or action are sent as removed, and restore sends them again; an action's files are sent again on each change but reminders and snapshots, so its status facet stays current; notes are not files. Tag ids are the checklist's (questions have no tags). The backfill is `media_snapshot` on both internal functions, paged by record. Access (009 T8): catalogue row `feat:media`, Full full (view the gallery, create media reports), Lite read, Guest off; scope as audits. | Decided |
| A8 | Media reports: built by the media consumer with `reportlab` 5.1.3 (as reports, 006 R3), stored in a media bucket for 30 days (lifecycle rule), status queued, ready, failed. When (009 T9): the API queues `media.report_requested` through the media outbox and relay; a report is listed to the person who made it; 30 days count from the request, then it shows as expired; items removed before it is made are left out and counted on the cover. | Decided |
| A9 | Management view and configuration health are analytics routes (`management/*`, `health`); manager rows use platform internal `team` (new: users with direct reports and their team ids); health checks call internal functions of actions (`assignee_gaps`), forms (`unconfigured_checklists`), schedules (`unscheduled`, `unassigned`), platform (`users_without_role`) and notifications (`failing_webhooks`), with results stored in `analytics.health_results`. When (009 T11): `team` returns each manager's direct reports and region; a region is the node of the tenant's analytics spine type, which `locations` also returns; the routes need full analytics access; third party organisations come from `action_facts.third_party_domains`. When (009 T12): the routes are `/configuration-health` (GET last results, POST `/run`); forms answers `published_checklists` and actions `configuration_gaps` in place of forms `unconfigured_checklists`; `failing_webhooks` joins in T25. | Decided |
| A10 | Governance: `platform.governance_settings` per tenant; `/me` returns the capture and date settings; audits read them at start and submit through the platform internal `governance`. Photo stamping happens in the audits remote before upload, with the original also uploaded and linked. When (009 T14): routes `/governance` (GET, PUT) and `/governance/reset`; row `feat:governance`; date formats D MMM YYYY (default), DD/MM/YYYY, MM/DD/YYYY, YYYY-MM-DD; accuracy standard 100 m, strict 25 m. When (009 T15): audits `start_position` and `submit_position`; the stamped photo's original is a second file on the same attachment (`original_key`), read through `link?original=true`; the platform being unreachable refuses start and submit with `governance_unavailable`. When (009 T17): the UI kit holds the tenant date format as a module-level setting the host sets from the session (`setDateFormat`); every kit date and the remotes' date helpers follow it after the session loads. | Decided |
| A11 | Audit trail: each service's activity log writer also enqueues `activity.recorded` (actor, module, record type, id and reference, action, time, summary without personal free text); the platform consumer stores it in `platform.audit_trail` (indexed by tenant and time). Existing logs are backfilled once per service by a migration function operation. When (009 T16): a trigger on each `activity_log` writes the event (the platform's writes the trail directly); each service's migration backfills its rows once; routes `/audit-trail`, `/audit-trail/facets`, `/audit-trail/csv`; row `feat:audit_trail`. | Decided |
| A12 | Billing: platform `subscriptions`, `payment_events` and `billing_profiles` tables and endpoints, paid through Razorpay (A19); support command `plan set` (plan name, expiry, seat limits) kept for invoiced customers and corrections; plan features read from the catalogue. Support email as 008 A5. When (009 T18): tables `tenant_plans`, `subscriptions`, `payment_events`, `billing_profiles` (migration 0016); routes under `/billing` (Owner only) and the signed `/billing/webhook`; the plan catalogue is configuration (`billing_plans`, in the Razorpay secret) with per plan included Lite and Guest seats and per cycle a Razorpay plan id and the price of one Full licence; subscription quantity is the Full licences (spec Q13); a NULL seat limit is no limit. | Decided (changed 20-12-2026 by the product owner's payment decision) |
| A13 | People seen and group audits live in the audits service; the checklist setting `personSeen` (off, optional, required) is a 003 content field with default off; group audit start creates the audits in one transaction. | Decided |
| A14 | Action schedules live in the actions service with a sweeper creating actions once per schedule and due date (unique key), reusing 006 routing. The actions take their configuration's type; a past due date is never raised late; an archived configuration skips the due date (T23). | Decided |
| A15 | Webhooks live in the notifications service: secrets stored encrypted with a key from Secrets Manager (as the 006 link keys), HMAC SHA-256 over the raw body with a timestamp header, retries at 1, 5, 15, 60 minutes then hourly for 24 hours, private and link local addresses refused after DNS resolution at delivery. The consumer queues deliveries and a one-minute sweeper sends them; the connection is pinned to the checked address; Send test is not retried (T25). | Decided |
| A16 | Packages: none new beyond `reportlab` 5.1.3 for the media service (already approved for reports). Razorpay is called through its REST API with the Python standard library (`urllib.request`), no SDK; Bedrock (feature 010) through `boto3`, already approved. | Decided |
| A17 | Sign-in methods (product owner, 20-12-2026): one shared Cognito user pool (001 A2). Mobile sign-in uses Cognito's passwordless SMS one-time password sign-in (choice-based authentication, which needs the Essentials feature plan) or, if T28's research shows it cannot be limited per tenant, a custom authentication challenge (define, create and verify challenge triggers) sending SMS through Amazon SNS. A pre-authentication trigger refuses a method the user's tenant has turned off. Minimum length and lockout are pool-wide Cognito settings (strictest default, minimum 10 characters); expiry is per tenant: platform stores `password_changed_at` and `/me` returns `mustChangePassword`, and the host shows the change password screen. T28 first confirms each Cognito capability against AWS documentation and records the source; anything Cognito cannot do is logged and the spec narrowed in the same change. | Decided (to be confirmed in T28) |
| A18 | SMS to Indian numbers needs DLT registration of the sender id and template; the runbook lists it as a product owner step, and mobile sign-in stays off for a tenant until the deployment setting `sms_enabled` is true. | Decided |
| A19 | Razorpay: plans created in the Razorpay dashboard by the product owner and mapped in the catalogue (plan id per GetAudits plan and cycle); subscriptions created by the platform service through the API and paid through Razorpay's hosted checkout opened in the browser; webhooks (`subscription.activated`, `subscription.charged`, `subscription.halted`, `subscription.cancelled`, `payment.failed`) verified with the webhook secret (HMAC SHA-256) on a public platform route, applied once through `payment_events`; keys in Secrets Manager (`getaudits-<stage>-razorpay`). Test mode keys only until the product owner sets live keys. When (009 T18): the secret holds keyId, keySecret, webhookSecret and plans (settings `razorpay_secret_name`); a live subscription is changed in place with `PATCH` (prorated), and a new checkout replaces one Razorpay cannot change; the tenant comes from the subscription's notes. | Decided |
| A20 | Read only after 7 days past expiry: platform sets tenant status `read_only`; every service's access grant then carries no create or edit actions except billing for the owner. When (009 T18): worked out from `tenant_plans.expires_at` on each request rather than stored; grants, `/me` and API key grants keep only `view`, `export` and `read` actions. | Decided |
| A21 | Approval screens (009 T5): the approval page lives in the workflows remote (`/workflows/approvals/:id`). Remotes never import each other, so the audits and actions remotes show the approval state on the record and list with a link to `/workflows/approvals/record/<kind>/<id>`, which opens the record's latest approval. Names for pickers and approvers come from a new platform `GET /workflow-picks` (companies and locations in scope, every active person, role and department), gated on workflow or approval view. | Decided |

## Constitution check

| Article | Applies | How |
|---|---|---|
| 1 Spec first | Yes | This folder, one combined pull request (amendment 1). |
| 2 Tenancy | Yes | Every new table has forced row-level security and a cross-tenant test. |
| 3 Entitlements on the server | Yes | New catalogue rows: `feat:workflows`, `feat:media`, `feat:governance`, `feat:audit_trail`, `feat:billing` (owner only), `feat:people_seen`, `feat:group_audits`, `feat:action_schedules`, `feat:webhooks`; each endpoint checks its row. |
| 4 Archive, never delete | Yes | Workflows, people seen, group audits, schedules and webhooks archive and restore; media index rows mirror their sources. |
| 5 Activity log | Yes | Every change writes the log, and the audit trail collects them (A11). |
| 7 Time | Yes | Due times, schedules and gallery times in the location's time zone. |
| 11 Boundaries | Yes | Events and internal functions only (A2, A7, A9). |
| 12 Accessibility | Yes | axe on every page; the signature pad has a typed name alternative recorded with the signature. |
| AI and compliance wording | Yes | No AI; no compliance claims (BR-009-05). |

## AWS resources

- Workflows stack: API, migration, relay, consumer, sweeper; signatures bucket; invoke on platform internal.
- Media stack: API, migration, consumer; media reports bucket with a 30 day rule; invoke on audits and actions internal functions.
- Events stack: queues for workflows and media, new routes; platform consumer queue.
- Platform, audits, actions, notifications stacks: new internal operations, consumer for platform, sweepers for actions schedules and webhook retries, webhook secret key.
- CI areas and deploy jobs; checked with template tests and `cdk synth` only.

## Test plan

| Requirement | Test | Where |
|---|---|---|
| AC-009-01 to 03, A3 to A6 | integration (Postgres), cross-tenant tests | `services/workflows/tests`, audits and actions tests |
| AC-009-04, 05, A7, A8 | integration | `services/media/tests` |
| FR-009-14 to 17, A9 | integration with fake transports | `services/analytics/tests` |
| AC-009-06, 07, A10, A11 | integration | `services/platform/tests`, `services/audits/tests` |
| AC-009-12, A12 | integration | `services/platform/tests` |
| FR-009-25 to 28, A13 | integration | `services/audits/tests`, `services/forms/tests` |
| AC-009-08, 09, A14, A15 | integration with a local receiver | `services/actions/tests`, `services/notifications/tests` |
| Screens, AC-009-11 | component and axe | each remote's tests |
| One end to end spec per group | end to end | `web/e2e/tests/approvals.spec.ts`, `media.spec.ts`, `management.spec.ts`, `governance.spec.ts`, `billing.spec.ts`, `group-audits.spec.ts`, `schedules-webhooks.spec.ts` |
| Stacks | template tests and synth | `infra/tests/*` |

## Risks

| # | Risk | Mitigation |
|---|---|---|
| R1 | Approvals change the audit and action lifecycles. | Added `approval_status` field only; existing states unchanged when no workflow matches; full 005 and 006 suites must stay green. |
| R2 | Webhooks are an outbound attack surface (SSRF). | A15 address checks at save and delivery, https only, timeouts of 10 seconds, no redirects followed. |
| R3 | Audit trail volume. | Index by tenant and time, paging, export limit, summaries without free text. |
| R4 | Seven groups are a lot. | Each group ships alone with its own end to end test; later groups do not block earlier ones. |

## Traceability

| Spec item | Plan section | Tasks |
|---|---|---|
| FR-009-01 to 08, A2 to A6 | Group 1 | T1 to T6 |
| FR-009-09 to 13, A7, A8 | Group 2 | T7 to T10 |
| FR-009-14 to 17, A9 | Group 3 | T11 to T13 |
| FR-009-18 to 21, A10, A11 | Group 4 | T14 to T17 |
| FR-009-22 to 24, A12 | Group 5 | T18, T19 |
| FR-009-25 to 28, A13 | Group 6 | T20 to T22 |
| FR-009-29 to 32, A14, A15 | Group 7 | T23 to T27 |
