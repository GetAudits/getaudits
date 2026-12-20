# 007. Plan

RPI phase 2. Reads spec.md and research.md. No code.

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1); assumptions below are Decided by that merge unless marked otherwise |
| Feature | 007 Analytics and dashboards |
| Inputs | spec.md, research.md, constitution.md, architecture-decisions.md, 001 to 006 plans |

## Summary

Add one module service and remote: `services/analytics` (schema `analytics`) and `web/remotes/analytics`. The service follows the 006 reports service: access grants (ADR-005), a consumer for events (no outbox: analytics publishes nothing), a migration function and an OpenAPI contract per remote. It keeps fact tables built from `audit.submitted`, `audit.reopened`, `audit.archived` and `action.changed`, reads answers once per submitted audit through the audits internal function, and asks the schedules and platform internal functions at read time for occurrence counts and location lists. Small changes to forms (checklist kind, incident roles), audits (backfill listing), actions (richer `action.changed`, manual reminder), schedules (new internal function) and platform (catalogue row, `locations` operation). The host home page loads the remote's exposed `./Home`.

## Assumptions

| # | Assumption | Status |
|---|---|---|
| A1 | Ports: analytics API 8709, analytics consumer 8719, schedules internal 8723. Gateway route `/api/analytics/*`; remote `analytics` with routes under `/analytics` and an exposed `./Home` module that the host renders at `/`. | Decided |
| A2 | Event routes: `audit.started`, `audit.submitted`, `audit.reopened`, `audit.archived` and `action.changed` gain `analytics` as a consumer. Analytics produces no events. | Decided |
| A3 | `action.changed` gains `raised_at`, `closed_at` (or null) and `pending_due_at` (the requested date of a pending extension, or null). Added fields only, so other consumers are unaffected. | Decided |
| A4 | Audits internal operation `submitted_ids`: `{"op": "submitted_ids", "tenant_id", "after": <id or null>, "limit": <=500}` returns submitted, not archived audit ids in id order. Analytics calls `submitted_audit` for each id. | Decided |
| A5 | Schedules internal app (new, as the audits one: `POST /invoke`, IAM named callers only) with operations `occurrence_counts` (`tenant_id`, `from`, `to`, `group_by` in location, checklist, none, `bucket` in day, week, month, optional `location_ids`, `checklist_ids`) returning planned, completed on time, completed late, missed, skipped per group and bucket; and `upcoming` (`tenant_id`, `user_id`, `days` up to 14, `limit` up to 50). "On time" means submitted before the occurrence's end. Changed in T10 (20-12-2026): `occurrence_counts` also takes an optional `scope`, the caller's grant capsules (company, location, checklist, department and checklist tag ids), applied with the schedules API's occurrence rule; an empty list counts nothing. | Decided |
| A6 | Platform internal operation `locations`: `tenant_id`, optional `ids`, `tag_ids`, `status`; returns id, code, name, company id and name, time zone, tags (catalogue id and label), whether active; at most 5,000 per call with paging (`after`, `next`). Changed in T6 (20-12-2026): locations hold no custom field values (custom field answers are recorded on audits, 002 FR-002-38 to 40), so the custom field filter is dropped here; analytics filters custom field answers from audit facts instead. Changed in T9 (20-12-2026): the answers are the audit's setup answers (005 FR-005-04); the consumer copies each answered value into `analytics.audit_fields` (migration 0002), one row per value, removed with its audit. | Decided |
| A7 | Scope is applied in SQL from the access grant: the union of grant scopes per dimension is a `WHERE` on company, location, checklist, department and checklist tag ids of the fact rows (tag ids copied from the audit). Location tag and custom field filters are resolved to location ids through A6 first, then intersected with scope. | Decided |
| A8 | Facts: `audit_facts` keyed by `(tenant_id, audit_id)`; `answer_facts` keyed by `(tenant_id, audit_id, question_id)`; `action_facts` keyed by `(tenant_id, action_id)`. Reopen and archive delete the audit's rows (answers cascade on the composite key); resubmit and restore re-read through `submitted_audit`. Events are applied once through `processed_events`; an `action.changed` older than the stored row (by event time) is ignored. | Decided |
| A9 | Indexes: `audit_facts (tenant_id, audit_date)`, `(tenant_id, location_id, audit_date)`, `(tenant_id, checklist_id, audit_date)`; `answer_facts (tenant_id, checklist_id, question_id)`; `action_facts (tenant_id, status, due_at)`. Queries are aggregate SQL with a statement timeout of 10 seconds; every list pages on the server (at most 100 a page). The default date range ends on the UTC date, or on a later date (at most UTC+14) when the tenant already has audits dated after it, found with the `audit_facts (tenant_id, audit_date)` index (21-12-2026, #264). | Decided |
| A10 | Incident roles: `Content.kind` in `audit`, `incident` (default `audit`); `_ChoiceQuestion.incident_role` in `category`, `severity`, `classification` or null, allowed only when the kind is `incident`, unique per role; publish of an incident checklist without a `category` question is refused with `incident_category_missing`. `checklist.changed` and audits' version copies carry the new fields unchanged (they copy content). | Decided |
| A11 | Export: synchronous CSV from the API with `getaudits_shared` CSV helper (006 A23), at most 50,000 rows, streamed; above the limit 422 `export_too_large`. View returns the first 100 rows as JSON. | Decided |
| A12 | Home layout: panel ids `start`, `my_upcoming`, `my_actions`, `audits_summary`, `score_summary`, `score_trend`, `checklist_scores`, `locations_attention`, `top_failures`; stored as ordered visible list plus hidden list; unknown ids ignored on read. | Decided |
| A13 | Catalogue: `feat:analytics` (resource `analytics`, module `analytics`), ceiling Full full, Lite read, Guest read; extra `export` Full only; replaces `feat:dashboards`. Service rows `analytics: ("feat:analytics", "feat:actions", "feat:schedules")` so the grant tells analytics whether action and schedule figures may be shown; dimensions entity, location, checklist, department, checklist tag ids. | Decided |
| A14 | Actions reminder: `POST /actions/{id}/remind` (needs `action:portal:edit` on the action in scope), sends the assignment email through the existing notification path, 429 `reminder_too_soon` within an hour (last reminder time stored on the action), writes the activity log. The analytics remote calls it through the host API client. | Decided |
| A15 | Backfill: `python -m getaudits_analytics.backfill --tenant <id>` (one or more `--tenant`; changed in T15, 20-12-2026: no `--all`, because the analytics service cannot list tenants without reading another schema, ADR-002), runs as a one-off task of the migration function (`{"op": "backfill", "tenant_id": ..., "next": null}`, one slice of at most 4 minutes that answers a `next` cursor to resume from, as the app role through the proxy); idempotent through the fact keys. Actions are backfilled by asking the actions service to send `action.changed` with `change: "snapshot"` for every current action (`POST` internal operation `snapshot` on a new actions internal app, A16). | Decided |
| A16 | Actions internal app with one operation `snapshot` (`tenant_id`): enqueues `action.changed` (`change: "snapshot"`) for every action through the outbox, in pages. | Decided |
| A17 | Charts: components in `web/packages/ui-kit` (`BarChart`, `LineChart`, `Sparkline`) each showing the same data as a table or text; no chart package. `BarChart` is a table with the bar drawn in the value cell (changed in T16, 20-12-2026, so values are visible and bars are keyboard selectable); `LineChart` and `Sparkline` are SVG. | Decided |
| A18 | Budgets: analytics remote first load under 50 KB gzip (shared budget rule), page chunks loaded on demand under 30 KB each; the host gains no more than 1 KB for loading `./Home`. If the host would exceed its 180 KB budget, the home page shows the remote through the existing remote loader without new host code. Changed in T17 (20-12-2026): the host was at 179.5 KB, so the fallback applies. There is no exposed `./Home` and no host change; the analytics remote is listed first in `remotes.json` (`add-remote --first`, new in the manifest tool), so the host's `/` redirect opens the analytics home. The remote uses only the analytics client: filter choices come from a new analytics `GET /options` endpoint (companies, checklists, locations, location tags and custom field values in the user's scope), because the platform and forms list endpoints need configuration permissions. | Decided |
| A19 | Settings: one row per tenant, `include_in_progress` (default false). Analytics always consumes `audit.started` and keeps in progress audits as `audit_facts` rows with status `in_progress` and no score or answers; queries include them in volume figures only when the setting is on, never in scores. If the `audit.started` payload lacks a field the row needs, T4 adds it (added fields only). | Decided |
| A20 | Trends choice pattern (T11): the answer copies keep pass, fail and not applicable per answer, not per choice. A choice counts as Failed when the answer it was picked in failed, Passed when that answer neither failed nor was not applicable, Not applicable when the answer was marked so (a not applicable answer with no choice counts as "Not applicable"). For a multiple choice answer that mixes a failing and a passing choice, both count as Failed. Choices are grouped by label across checklists. | Decided |
| A21 | Action plan scope (T12): the caller needs analytics view and action view; actions follow the action scope with the actions service's rule (company, location, and for checklist limits the checklist, or the departments of the audit the action came from, since the action copies keep no department ids; an action without a checklist passes). The period applies to the audit date of the action's audit, or the day it was raised in its time zone when it has none. "Failed only" does not apply to actions. | Decided |

## Constitution check

| Article | Applies | How |
|---|---|---|
| 1 Spec first | Yes | This folder, one combined pull request (amendment 1). |
| 2 Tenancy | Yes | Every new table has a tenant id and forced row-level security with a cross-tenant test; internal functions take the tenant from the caller's checked event. |
| 3 Entitlements on the server | Yes | Every endpoint checks the grant and applies scope in SQL (A7). |
| 4 Archive, never delete | Yes | Fact rows are copies; removing them on reopen or archive mirrors the source and is not a deletion of business records. Layouts and settings are updated, not deleted. |
| 5 Activity log | Yes | Exports, settings changes, reminders and checklist kind changes write the log. |
| 7 Time | Yes | Audit dates and due dates in the location's time zone (FR-007-04). |
| 11 Boundaries | Yes | Analytics reads only its schema; other data by event or internal function (A2 to A6, A16). |
| 12 Accessibility | Yes | Every chart has the same numbers as text (A17), axe checks on every page. |
| AI and compliance wording | Yes | No compliance claims (BR-007-06); Copilot not built (spec Q2). |

## Backend

### Shared package
`events.py` routes (A2); `checklist.py` kind and incident role with validation (A10); tests.

### Forms
Publish rule `incident_category_missing`; builder fields saved through the existing content API; OpenAPI regenerated.

### Audits
Internal `submitted_ids` (A4).

### Actions
`event_data` fields (A3), reminder endpoint (A14), internal app `snapshot` (A16), migration for `last_reminded_at`.

### Schedules
Internal app with `occurrence_counts` and `upcoming` (A5).

### Platform
Catalogue row and service rows (A13), internal `locations` (A6).

### Analytics service (`services/analytics`, `getaudits_analytics`)
Settings, app, access, migration 0001 (A8, A9 tables, row-level security, grants), consumer app (A2, A8), queries module (one function per page, parameterised SQL, scope from A7), routes: `home`, `dashboard/questions`, `dashboard/questions/{id}`, `summary`, `trends`, `performance`, `performance/auditors`, `actions`, `incidents`, `incidents/summary`, `search/audits`, `search/answers`, `export`, `insights/{audits,actions,schedules,locations}`, `layout`, `settings`; backfill (A15); `export_openapi`.

## Frontend

### UI kit
`BarChart`, `LineChart`, `Sparkline` with table equivalents (A17); filter bar date range.

### Analytics remote (`web/remotes/analytics`)
Routes per spec Outputs; a shared `useAnalyticsFilters` hook keeping filters in the address (FR-007-02); generated API client; exposed `./Home`.

### Forms remote
Checklist kind in settings; incident role on single choice and dropdown questions.

### Host
Home route renders the analytics remote's `./Home` when the user has `feat:analytics`, else the existing simple home.

## AWS resources

- Events stack: analytics queue with a dead-letter queue, filter policy from the routes.
- Analytics stack (`getaudits-<stage>-analytics`): API, migration and consumer functions; `lambda:InvokeFunction` on the audits, schedules and platform internal functions.
- Schedules stack: internal function; actions stack: internal function, callable by analytics only.
- Base stack: image repository and CloudFront route for `/api/analytics/*`; remote path.
- CI: `analytics` area and deploy jobs as reports; checked with `cdk synth` and template tests only.

## Local development

`tools/local-stack.py` gains `analytics`, its consumer, `internal schedules` and `internal actions`; the e2e stack builds the analytics remote and routes `/api/analytics`.

## Test plan

| Requirement | Test | Where |
|---|---|---|
| A2, A10 | unit | `services/shared/tests` |
| FR-007-34 publish rule | integration | `services/forms/tests` |
| A3, A14, A16 | integration | `services/actions/tests` |
| A4, A5, A6 | integration (Postgres) | `services/audits/tests/test_internal.py`, `services/schedules/tests/test_internal.py`, `services/platform/tests/test_internal.py` |
| AC-007-01 to 06, 08 to 10, 12; A7 to A9, A11, A15 | integration (Postgres) with fake internal transports; cross-tenant test for every table and endpoint | `services/analytics/tests/*` |
| Screens, AC-007-07, 11 | component and axe | `web/remotes/analytics/tests`, `web/packages/ui-kit/tests`, forms remote and host tests |
| AC-007-01, 02, 04, 05, 07 in a browser | end to end | `web/e2e/tests/analytics.spec.ts` |
| Stacks | template tests and synth | `infra/tests/test_analytics.py` and updates |

## Risks

| # | Risk | Mitigation |
|---|---|---|
| R1 | Aggregate queries slow on large tenants. | Indexes (A9), server paging, a 10-second statement timeout, a test with 20,000 audits that each page answers within 2 seconds locally. |
| R2 | Facts drift from the source if an event is lost. | Queue retries and dead-letter alarm; the backfill can be rerun per tenant at any time (idempotent). |
| R3 | Read-time calls to schedules and platform add latency. | One call per page; the analytics page shows its own figures and loads schedule panels separately with their own loading state. |
| R4 | Host size budget is nearly full. | A18: no new host code beyond loading a remote module. |
| R5 | Content model change touches forms, audits and the builder. | Added fields with defaults only; existing checklists stay `audit`; shared model tests cover old content. |

## Traceability

| Spec item | Plan section | Tasks |
|---|---|---|
| FR-007-34, A2, A10 | Shared, Forms | T1, T2, T20 |
| FR-007-35 to 38, A3 to A6, A14, A16 | Audits, Actions, Schedules, Platform | T3 to T6 |
| FR-007-39, 40, A13 | Platform, Analytics | T6, T7 |
| FR-007-30, 33, A8, A15 | Analytics service | T7, T8, T15 |
| FR-007-01 to 29 | Analytics service, remote | T9 to T14, T16 to T21 |
| AWS, CI, local | AWS resources, Local development | T22 to T24 |
| AC-007-01 to 12 | Test plan | T8 to T21, T25 |
