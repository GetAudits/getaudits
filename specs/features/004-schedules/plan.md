# 004. Plan

RPI phase 2. Reads spec.md and research.md. No code.

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1); assumptions below are Decided by that merge unless marked otherwise |
| Feature | 004 Schedules: recurring audits and their occurrences |
| Inputs | spec.md, research.md, constitution.md, architecture-decisions.md, 001, 002 and 003 plans |

## Summary

Add the second module service, `services/schedules` (schema `schedules`), and its remote, `web/remotes/schedules`. A schedule is a recurrence rule with picks (locations, checklists, assignees); occurrences are stored rows created 90 days ahead and extended daily. Due soon and missed are worked out at read time from the window and the schedule's settings. The platform turns on `feat:schedules`, adds per-row extra capabilities to the catalogue (002 FR-002-23, left for this feature), and carries company and location scope in access grants for this service. Infrastructure gains the schedules stack (from the 003 `ServiceStack`) and a daily rule that extends occurrences.

## Assumptions

| # | Assumption | Status |
|---|---|---|
| A1 | Occurrences are rows, created for 90 days ahead on save and by a daily job (`extend`); the job is idempotent (unique schedule, location, checklist, assignee key, window start). | Decided (spec Q2) |
| A2 | Statuses stored: `to_do`, `in_progress`, `completed`, `skipped`. Derived on read: `due_soon` (to do and `starts_at - due_soon_lead <= now < ends_at`), `missed` (to do and `now >= ends_at + late_period`). Filters and tab counts use the same SQL expressions. | Decided |
| A3 | Recurrence: kinds `once`, `daily`, `weekly` (weekdays 0 to 6), `monthly` (`month_day` 1 to 31, a short month uses its last day; or `nth` 1 to 4 or -1 with `weekday`), `yearly` (month and day); `interval` 1 to 99; end `never`, `until` date, or `count` dates (BR-004-05). Pure function `dates(rule, from, to)`, table tested. | Decided |
| A4 | Time zones per BR-004-02 with `zoneinfo`; a nonexistent time moves forward to the first valid time (the moment the clocks change; corrected in T5 to match BR-004-02 and AC-004-02); ambiguous times use `fold=0`. Window duration 15 minutes to 7 days. | Decided |
| A5 | Capabilities: a catalogue row may list extra actions (`Row.extras`), each with its own licence ceiling. Policies store them in `levels` as `"feat:schedules": "read"` plus `extras: {"feat:schedules": ["skip", "others"]}`; actions become `schedule:portal:skip` and so on. The ceiling check refuses an extra above the tier (AC-004-10) and an extra on a row that is off. Schedules extras: `skip` (Full, Lite), `lock` (Full), `reassign` (Full), `others` (Full, Lite). | Decided |
| A6 | The remote resolves picks before saving: location tags to locations and user tags to users (platform `GET /schedule-picks?companyId=`, changed in T11: the company's active locations in the caller's schedules scope and the people the caller may assign, gated on schedules create, edit or reassign, because authors may lack location and user view access), department picks to checklists (forms `GET /published`), and "responsible for each location" to users who have the location in their responsible locations and whose schedules access covers it (new platform `GET /users/responsible?locationIds=`; refined in T2, see the tasks.md log). It sends the resolved lists with the original picks; the service checks companies, locations and checklists against the grant, stores both, and makes occurrences from the resolved lists. Re-saving refreshes them. | Decided (spec Q4) |
| A7 | Access grant for `schedules`: rows `feat:schedules`; dimensions company and location scope plus the checklist selection. Grant capsules gain `entity_ids` and `location_ids` (keys `e`, `l`). A schedule must have every location covered by one capsule granting the action; its checklists must be reachable in that capsule. | Decided |
| A8 | Without `others`, list and act only on occurrences whose assignees include the caller's user id; schedule create and edit need `others` too when assignees are other people. | Decided |
| A9 | Edit series (PUT schedule) changes rule, window, picks and assignees; to-do, unedited, future occurrences are deleted and recreated from the new rule (rows that were never started hold no history; the activity log records the change). Started, completed, skipped and individually edited rows stay. | Decided |
| A10 | "Edit this and following": sets the old schedule's end to the day before the occurrence, creates a new schedule from the occurrence's date with the changes, and moves later unedited to-do rows to it; one transaction. Refined in T8: the old schedule's later unedited to-do rows are removed and the new schedule generates its own from its rule; rows edited on their own stay on the old schedule; splitting at the first occurrence is refused (`use_edit_series`). | Decided |
| A11 | Audit events (FR-004-18): `POST /internal/events` is not exposed through the gateway; the handler function `apply_audit_event(cur, event)` is called by the queue consumer added in 005. Events carry tenant id, occurrence id, audit id, kind (`started`, `submitted`, `reopened`), user id and time; unknown or repeated events are ignored. 004 tests call the handler directly. | Decided |
| A12 | CSV import: columns `title, category, description, company_code, location_codes, checklist_names, assignee_emails, mode, frequency, interval, weekdays, month_day, start_date, end_date, start_time, duration_minutes`; the remote parses and resolves codes, names and emails through platform and forms reads (no new package), then posts `POST /schedules/import` with up to 500 rows; the service validates all rows and creates all or none (AC-004-08). Codes and emails resolve through `GET /schedule-picks`, which returns each location's `code` and each person's `email` (added in T14). Lists inside a cell are separated by ";"; monthly and yearly rules take their day (and month) from `start_date` unless `month_day` is given; `end_date` sets an end date. | Decided |
| A13 | Size budgets as other remotes: remote 50 KB, each lazy screen 30 KB; calendar and summary are lazy screens. | Decided |
| A14 | Reminder lead times are stored only; feature 006 sends them. | Decided |

## Constitution check

| Article | Applies | How |
|---|---|---|
| 1 Spec first | Yes | This folder, one combined pull request (amendment 1). |
| 2 Tenancy | Yes | `schedules` tables have tenant ids, forced row-level security, `SET LOCAL app.tenant_id` through the shared transaction, cross-tenant tests. |
| 3 Entitlements on the server | Yes | Every endpoint checks the grant's actions, extras and company, location and checklist scope. |
| 4 Archive, never delete | Yes | Schedules archive and restore. Recreating unstarted future occurrences on a series edit (A9) removes rows that never held work; the activity log keeps the change. |
| 5 Activity log | Yes | `schedules.activity_log` on create, edit, archive, restore, skip, reassign, lock, import. |
| 7 Time | Yes | Stored UTC, generated and shown in each location's time zone. |
| 11 Boundaries | Yes | Schedules reads and writes only `schedules`; location, checklist, user ids stored without database links; names copied (spec Q4). |
| 12 Accessibility | Yes | Calendar has a list fallback and keyboard navigation; axe checks on every screen. |

## Backend

### Shared package

`access_grant`: `GrantCapsule.entity_ids`, `location_ids` (keys `e`, `l`), `covers_location(company_id, location_id)` matching `entitlement.Capsule`. `getaudits_shared.timeutil`: `local_window(date, start_time, minutes, tz) -> (starts_utc, ends_utc)` per A4.

### Platform

- Catalogue: `Row.extras: Mapping[str, Mapping[str, bool]]` (extra name to tiers allowed); `feat:schedules` on with ceilings Full full, Lite read, Guest read and the A5 extras. Policy payload and `PolicyIn/Out` gain `extras`; ceiling and grant reduction include extra actions. `SERVICE_ROWS["schedules"] = ("feat:schedules",)`, `SERVICE_DIMENSIONS["schedules"]` adds `entity_ids`, `location_ids`.
- `GET /users/responsible?locationIds=` (any user with `user:portal:view` or `schedule:portal:create`): active, unexpired users responsible for each location (in their responsible locations, with schedules access covering it), grouped by location.
- Configuration remote permission builder: extras as checkboxes under the row, disabled when the row is off or the tier does not allow them.

### Schedules service (`services/schedules`, `getaudits_schedules`)

Migration 0001: roles `schedules_owner` and `schedules_app`, schema `schedules`, tables:

| Table | Columns |
|---|---|
| `schedules` | id, tenant_id, company_id, company_name, title, title_edited bool, category, description, location_picks jsonb (`{"tagIds": [], "locationIds": []}`), checklist_picks jsonb, assignee_picks jsonb, assignee_mode, responsible_only, rule jsonb, start_time time, duration_minutes, due_soon_minutes, remind_before_start_minutes int[], remind_before_end_minutes int[], lock_default, late_minutes, resolved jsonb (locations with name and time zone, checklists with name, assignees per location), horizon_until date, status smallint, created_by, created_by_name, created_at, updated_at, updated_by |
| `occurrences` | id, tenant_id, schedule_id (composite tenant key), location_id, location_name, time_zone, company_id, company_name, checklist_id, checklist_name, assignee_ids text[], mode, starts_at, ends_at, status smallint (1 to do, 2 in progress, 3 completed, 4 skipped), skip_reason, skipped_by, locked, edited, audit_id, started_by, started_by_name, started_at, completed_at, archived bool, created_at, updated_at |
| `activity_log` | as `forms.activity_log` |

Unique: (tenant_id, schedule_id, location_id, checklist_id, assignee_key, starts_at) for generation idempotency; `assignee_key` is '' for mode any and the assignee id for mode each (T4). `schedules_app` may delete occurrences only (A9). Indexes: (tenant_id, starts_at), gin on assignee_ids, (schedule_id, status).

| Endpoint | Action | Notes |
|---|---|---|
| `GET /occurrences` | view | from, to (default next 14 days), search, filters per FR-004-20, status (including due_soon, missed), sort, page; own only without `others`; returns `counts` per status for the same filters |
| `GET /occurrences/calendar` | view | from, to (max 62 days), compact rows |
| `GET /occurrences/summary` | view | counts by status grouped by location, checklist or assignee |
| `GET /occurrences/{id}` | view | with schedule summary |
| `PUT /occurrences/{id}` | edit | edit this event (date, window, assignees, checklist); `edited` true |
| `POST /occurrences/{id}/reassign` | reassign | assignees |
| `POST /occurrences/{id}/skip` | skip | reason 3 to 500 characters; to do or missed only (409 `not_skippable`) |
| `POST /occurrences/{id}/lock`, `/unlock` | lock | |
| `POST /occurrences/{id}/split` | edit | edit this and following (A10) |
| `GET /schedules`, `GET /schedules/{id}` | view | archived filter |
| `POST /schedules/preview` | create | counts per location and checklist for 90 days (FR-004-08) without saving |
| `POST /schedules` | create | 422 `no_occurrences`, `invalid_rule`, `invalid_time_zone`; 403 `out_of_scope` |
| `PUT /schedules/{id}` | edit | A9 |
| `POST /schedules/{id}/archive`, `/restore` | archive | FR-004-10 |
| `POST /schedules/import` | create | A12 |
| `GET /schedules/{id}/activity`, `GET /occurrences/{id}/activity` | view | |

Modules: `recurrence.py` (A3), `generate.py` (occurrences for a schedule between two dates, idempotent insert), `status.py` (SQL expressions for derived statuses), `events.py` (A11), `extend.py` (daily job entry: every active schedule with `horizon_until < today + 90`).

## Frontend

### Schedules remote (`web/remotes/schedules`)

Copied from the template. Host menu item "Schedules" with `feat:schedules`. Screens (lazy): Occurrence list (`/schedules`) with status tabs, filters, Columns chooser, row menu; Calendar (`/schedules/calendar`, month and week, keyboard moves, status colours from kit tokens with text labels); Summary (`/schedules/summary`); New and edit schedule wizard (`/schedules/new`, `/schedules/:id/edit`, four steps, preview counts in Review); View schedule (side panel with activity); Archived schedules; Import (template download, parse, row errors). Dialogs: edit this event, edit this and following, reassign, skip with reason, lock. Platform and forms clients generated beside the schedules client, as in the configuration remote.

### Configuration remote

Permission builder: extras checkboxes per row (A5); the review step lists them.

## AWS resources

- Schedules stack from `ServiceStack`: API and migration functions, HTTP API, RDS Proxy, `schedules_app` secret, alarm; env `GETAUDITS_ACCESS_JWKS_URL`.
- EventBridge rule (daily, 02:00 UTC) invoking the extend function: the schedules image running `getaudits_schedules.extend_app` behind the Lambda Web Adapter, as `schedules_app` through the proxy. It lists due tenants with `schedules.tenants_to_extend(until)` (migration 0004: tenant ids only, through the no-login role `schedules_job`, which may read three columns) and extends each tenant in its own transaction. Alarms on function errors and on the app's "extension failed" log line (changed in T15).
- Base stack: `getaudits-<stage>-schedules` image repository; CloudFront route `/api/schedules/*`.
- CI: areas `schedules` and `remote-schedules`; deploy jobs as forms.

## Local development

`tools/local-stack.py` starts the schedules service on port 8704 after its migrations; the gateway routes `/api/schedules/*`; `pnpm e2e` builds the schedules remote and lists it in the local `remotes.json`. `uv run python -m getaudits_schedules.extend_app` (with `GETAUDITS_DATABASE_URL`) runs the daily job by hand.

## Test plan

| Requirement | Test | Where |
|---|---|---|
| A3 recurrence, BR-004-05 | table-driven unit | `services/schedules/tests/test_recurrence.py` |
| A4, BR-004-02, AC-004-02 | unit with Europe/London, America/New_York, Australia/Sydney, Asia/Kolkata | `services/shared/tests/test_timeutil.py`, `test_generate.py` |
| A5, AC-004-10 | integration | `services/platform/tests/test_extras.py`, `test_ceiling.py` |
| AC-004-01, 03 to 09 | integration (Postgres) | `services/schedules/tests/test_*_api.py`, cross-tenant test |
| A11 events idempotent | unit with Postgres | `services/schedules/tests/test_events.py` |
| Daily extension idempotent | integration | `services/schedules/tests/test_extend.py` |
| Wizard, list, calendar, summary, dialogs | component and axe | `web/remotes/schedules/tests/*.test.tsx` |
| Extras in the permission builder | component | `web/remotes/configuration/tests/permissions.test.tsx` |
| AC-004-01, 04, 07 in a browser | end to end | `web/e2e/tests/schedules.spec.ts` |

## Risks

| # | Risk | Mitigation |
|---|---|---|
| R1 | Many locations times daily schedules make many rows (100 locations, 3 checklists, 90 days = 27,000). | Indexes by tenant and time; list always ranged by date; preview warns over 10,000 occurrences and refuses over 50,000. |
| R2 | Grants carrying location lists grow large. | Reduction to `feat:schedules` capsules only; measured in the grant test; the outbox copy of access stays the fallback (ADR-005). |
| R3 | Resolved assignees go stale when tags change (A6). | Shown in View schedule as "resolved on <date>"; re-saving refreshes; a later feature may refresh from events. |
| R4 | Derived statuses depend on the server clock. | All comparisons in SQL against the request's time, passed as a literal from the app clock (changed in T7 from `now()`); tests fix the clock. |

## Traceability

| Spec item | Plan section | Tasks |
|---|---|---|
| FR-004-27 to 29, AC-004-09, 10 | Platform, Shared package, A5, A7 | T1, T2, T3 |
| FR-004-01 to 12, BR-004-01 to 06 | Schedules service, A1 to A4, A6, A9, A10 | T4 to T8 |
| FR-004-13 to 18 | Schedules service, A2, A11 | T6, T8 |
| FR-004-19 to 25 | Schedules service, Schedules remote | T7, T10 to T13 |
| FR-004-26 | A12 | T9, T14 |
| AC-004-01 to 10 | Test plan | T1 to T16 |
