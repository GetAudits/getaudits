# 004. Tasks

Plan approved by merge (constitution amendment 1). Board: feature #125; tasks T1 to T16 are #126 to #141 in order.

RPI phase 2 output, phase 3 input. Each task leaves the build green. Every backend task includes its cross-tenant test, activity log assertions and OpenAPI update; every remote task includes axe checks and keeps the size check green. "AWS-only" marks checks deferred to the product owner.

## Group 1: access

| # | Task | FR / AC | Files | Done when | Status |
|---|---|---|---|---|---|
| T1 | Catalogue extras: `Row.extras`, policy `extras` in payload, schemas, ceiling (above tier, row off) and grant reduction; `feat:schedules` on with A3 ceilings and extras | FR-004-27, 28; AC-004-10 | `services/platform/src/getaudits_platform/features.py`, `policy_payload.py`, `ceiling.py`, `schemas/access.py`, `routes/policies.py`, tests, `openapi.json` | extras saved and refused per tier; existing policy tests unchanged; catalogue test updated | todo |
| T2 | Grant dimensions for schedules: shared `GrantCapsule.entity_ids`, `location_ids`, `covers_location`; platform `SERVICE_ROWS` and `SERVICE_DIMENSIONS`; `GET /users/responsible` | FR-004-29, A6, A7 | `services/shared/src/getaudits_shared/access_grant.py`, `services/platform/src/getaudits_platform/routes/grants.py`, `routes/users.py`, tests | grant encodes and decodes e and l; responsible users grouped by location; scope tests pass | todo |
| T3 | Permission builder extras: checkboxes under a row, disabled when off or not allowed for the tier, listed in review, sent on save | FR-004-28 | `web/remotes/configuration/src/access/PolicyBuilder.tsx`, tests | component tests and axe pass | todo |

## Group 2: schedules service

| # | Task | FR / AC | Files | Done when | Status |
|---|---|---|---|---|---|
| T4 | Service from the template: package, settings, app with token and grant checks, Dockerfile, workspace, CI areas; migration 0001 (roles, schema, tables, forced RLS, activity log) | FR-004-29 | `services/schedules/*`, `pyproject.toml`, `tools/ci_changes.py`, tests | health and grant-protected route tests; up and down migration; cross-tenant test over every table | todo |
| T5 | Recurrence and local windows: `recurrence.dates`, shared `timeutil.local_window`, title suggestion | FR-004-05, 06; BR-004-02, 05, 06; AC-004-02 | `getaudits_schedules/recurrence.py`, `services/shared/src/getaudits_shared/timeutil.py`, tests | table-driven tests pass for every rule kind and four time zones | todo |
| T6 | Schedule API: preview, create, get, list, edit series (A9), archive, restore, activity; occurrence generation and idempotent insert | FR-004-01 to 12; BR-004-01, 03; AC-004-01, 05, 09 | `routes/schedules.py`, `generate.py`, `repo/*`, tests, `openapi.json` | tests pass including scope refusals and no-occurrence refusal | todo |
| T7 | Occurrence API: list with filters, derived statuses and counts, calendar, summary, get, own-only without `others` | FR-004-13, 19 to 25; AC-004-03, 07 | `routes/occurrences.py`, `status.py`, tests | tests pass with fixed timestamps for due soon and missed | todo |
| T8 | Occurrence actions: edit this event, split (A10), reassign, skip, lock and unlock; audit event handler (A11); daily `extend` | FR-004-14 to 18; BR-004-04; AC-004-04, 06 | `routes/occurrences.py`, `events.py`, `extend.py`, tests | tests pass, including capability refusals and repeated events | todo |
| T9 | Import: `POST /schedules/import`, all or nothing with row errors | FR-004-26; AC-004-08 | `routes/schedules.py`, tests | tests pass with a bad row among good ones | todo |

## Group 3: schedules remote

| # | Task | FR / AC | Files | Done when | Status |
|---|---|---|---|---|---|
| T10 | Remote from the template; generated schedules, platform and forms clients; menu item; occurrence list with status tabs, filters, columns chooser, paging | FR-004-19 to 21, 24, 25 | `web/remotes/schedules/*`, tests | component tests and axe pass; size check green | todo |
| T11 | Schedule wizard: four steps, picks resolved through platform and forms (A6), title suggestion, preview counts; edit and clone | FR-004-01 to 08, 11 | `web/remotes/schedules/src/wizard/*`, tests | tests pass, including resolved lists in the request body | todo |
| T12 | Occurrence dialogs and View schedule: edit this event, edit this and following, reassign, skip with reason, lock, archive and restore, activity | FR-004-10, 12, 14 to 17 | `web/remotes/schedules/src/occurrences/*`, tests | tests pass; buttons follow capabilities | todo |
| T13 | Calendar and summary views | FR-004-22, 23 | `web/remotes/schedules/src/calendar/*`, `summary/*`, tests | tests and axe pass; keyboard moves in the calendar | todo |
| T14 | Import screen: template download, parse, resolve codes, row errors | FR-004-26 | `web/remotes/schedules/src/import/*`, tests | tests pass with a bad row | todo |

## Group 4: delivery

| # | Task | FR / AC | Files | Done when | Status |
|---|---|---|---|---|---|
| T15 | AWS and local stack: schedules stack, daily rule, image repository, CloudFront route, deploy jobs; local stack port 8704 and gateway route | A1 | `infra/*`, `.github/workflows/ci.yml`, `tools/local-stack.py`, `web/e2e/stack/*`, tests | `cdk synth` for dev and pilot; infra tests; AWS-only: daily rule runs | todo |
| T16 | End to end and docs: create a weekly schedule, skip with a reason, auditor sees only their own; README Schedules section, runbook, screen coverage | AC-004-01, 04, 07 | `web/e2e/tests/schedules.spec.ts`, `README.md`, `docs/runbook.md`, `specs/screen-coverage.md` | e2e passes; docs tests pass | todo |

## Implementation log
