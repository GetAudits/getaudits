# 003. Tasks

Plan approved by merge (constitution amendment 1). Board: feature #97; tasks T1 to T18 are #98 to #115 in order.

RPI phase 2 output, phase 3 input. Each task leaves the build green. Every backend task includes its cross-tenant test, activity log assertions and OpenAPI update; every remote task includes axe checks and keeps the size check green. "AWS-only" marks checks deferred to the product owner.

## Group 1: access grants

| # | Task | FR / AC | Files | Done when | Status |
|---|---|---|---|---|---|
| T1 | Shared access grant: claims, local and KMS signers (stubbed client, DER to raw), verifier with JWKS, FastAPI dependency, scope helpers | FR-003-42 | `services/shared/src/getaudits_shared/access_grant.py`, tests | sign and verify, expiry, wrong audience, subject or tenant mismatch, KMS conversion tests pass | done |
| T2 | Platform: `GET /me/access-grant`, `GET /access-keys.json`, `GET /lookups`; `feat:checklists` on with A9 ceilings; signer from settings | FR-003-40 to 42 | `getaudits_platform/routes/grants.py`, `features.py`, `settings.py`, tests, `openapi.json` | grant reduced to the service's rows and dimensions; lookups for any active user; catalogue test updated | done |
| T3 | Host: grant cache and `X-Access-Grant` for module services, retry on `grant_expired` | FR-003-42 | `web/host/src/api/*`, tests | unit tests pass; platform calls unchanged | done |

## Group 2: forms service

| # | Task | FR / AC | Files | Done when | Status |
|---|---|---|---|---|---|
| T4 | Service from the template: package, settings, app with token and grant checks, Dockerfile, workspace, CI areas | FR-003-42 | `services/forms/*`, `pyproject.toml`, `tools/ci_changes.py`, tests | health and grant-protected route tests pass; `check_templates` stays green | done |
| T5 | Migration 0001: roles, schema, tables, forced row-level security, freeze trigger, activity log | AC-003-12, 13 | `services/forms/migrations/*`, tests | up and down on Postgres; cross-tenant test over every table; freeze trigger test | done |
| T6 | Content models, limits, publish validation, scoring, counts | BR-003-02 to 06 | `getaudits_forms/content.py`, `tests/test_content.py` | table-driven tests for every rule pass | done |
| T7 | Checklist API: list (filters, sort, page, scope), create, details, archive, restore, duplicate | FR-003-01 to 07, 41, 43; AC-003-01, 07, 11, 13 | `routes/checklists.py`, `repo/*`, tests | tests pass, OpenAPI exported | todo |
| T8 | Draft, publish, unpublish, discard, versions, to-draft | FR-003-22, 30 to 34; AC-003-02 to 06 | `routes/drafts.py`, tests | tests pass, including stale revision and frozen version | todo |
| T9 | Bulk, favourites, field types and presets, published and version reads for modules | FR-003-04, 12, 15, 20, 35; AC-003-09, 11 | `routes/*`, tests | tests pass, OpenAPI exported | todo |

## Group 3: forms remote

| # | Task | FR / AC | Files | Done when | Status |
|---|---|---|---|---|---|
| T10 | Remote from the template: generated client, menu entries, local `remotes.json`, budgets, federation allowlist | FR-003-40 | `web/remotes/forms/*`, `web/budgets.json`, host config | remote builds, tests pass, size and federation checks green | todo |
| T11 | Library and Checklists screens: cards and list, filters, sort, bulk select, row menu, add and edit details with tag and department pickers, preview | FR-003-01 to 07; AC-003-01, 07, 08 | `src/library/*`, `src/checklists/*`, tests | tests and axe pass | todo |
| T12 | UI kit: ReorderList (pointer and keyboard moves, live region), SidePanel, PhoneFrame | AC-003-14 | `web/packages/ui-kit/src/*`, tests | tests and axe pass | todo |
| T13 | Builder shell: outline, settings, pages, sections, sub-sections, question cards, search, filter, view, autosave status | FR-003-10, 11, 17 to 19, 22; AC-003-06, 08 | `src/builder/*`, tests | reducer and component tests pass | todo |
| T14 | Field settings dialogs, options editor with presets, colours, scores, failed, photo and comment flags, default comments, hyperlinks, favourites | FR-003-12 to 15, 20; AC-003-09 | `src/builder/fields/*`, tests | tests and axe pass | todo |
| T15 | Conditions, bulk edit, move rules, publish flow with problems list, version history, discard, phone preview with scoring | FR-003-16, 18, 21, 30 to 34; AC-003-02 to 05, 10 | `src/builder/*`, tests | tests pass | todo |

## Group 4: delivery

| # | Task | FR / AC | Files | Done when | Status |
|---|---|---|---|---|---|
| T16 | Infra: ServiceStack refactor, forms stack, KMS key and platform env, image repository, CloudFront route, CI deploy jobs | A4, A11 | `infra/stacks/*`, `infra/app.py`, `.github/workflows/ci.yml`, tests | `cdk synth` for dev and pilot; template assertions pass; AWS-only checks listed in the runbook | todo |
| T17 | Local stack and end to end: forms service, gateway route, local signer; Playwright specs | AC-003-01, 02, 03, 07 | `tools/local-stack.py`, `web/e2e/*` | `pnpm e2e` passes | todo |
| T18 | Docs: README forms section, runbook (KMS key, forms deploy, grant checks), screen coverage, action names; end-of-batch suites | all | `README.md`, `docs/*`, `specs/screen-coverage.md`, `tools/tests/test_docs.py` | docs tests, full suites and guardrail scan pass | todo |

## Implementation log
- 19-12-2026, T1 implemented. Evidence: `services/shared/tests/test_access_grant.py` 13 tests (round trip, header kid, expiry, wrong audience, foreign key, tampered payload, subject and tenant mismatch, PEM file, KMS DER-to-raw conversion with a stub client, action union, checklist scope, FastAPI dependency); written first, failed on import, then passed.
- 19-12-2026, T2 implemented. Evidence: `services/platform/tests/test_access_grant_api.py` 9 tests (admin grant reduced to `feat:checklists` at full, auditor read, owner flag, unknown service, checklist scope from a limited set, public JWKS without the private part, lookups for an auditor, unknown kinds refused, lookups stay in the tenant). `feat:checklists` moved from coming soon to `MODULE_ROWS`; system LITE and GUEST policies now read checklists (A9), so four 002 tests that asserted "coming soon" or "no grants for Lite" were updated to the decided behaviour. Platform suite 328 passed; OpenAPI and the configuration client regenerated.
- 19-12-2026, T3 implemented. Evidence: `web/host/tests/grant.test.ts` 9 tests (one grant request then reuse, never sent to the platform and caller-set grants dropped, renewal under a minute left, retry once on `grant_expired`, no retry on other 401s, clear, one shared request for parallel calls, call still sent when the platform refuses a grant); written first, then passed. Host suite 52 passed, lint clean. Host first load 177.5 KB of its 180 KB budget (was 176.3 KB): 2.5 KB of room left (001 risk R1).
- 19-12-2026, T4 implemented. Evidence: `services/forms/tests/test_app.py` 8 tests (health without auth, shared error shape, missing token, missing grant, grant for another service, grant of another sign-in, `/me` from the grant, OpenAPI under the prefix); CI change detection and workflow tests gained the `forms` and `forms_image` areas and the `forms` job (gate waits for it). Copied from `services/_template` with the README steps (the copy and rename were done with `cp` and `sed`, as the README describes); the guardrail scan covers the files. The template's `/caller` route became `/me`, answered from the grant.
- 19-12-2026, T5 implemented. Evidence: `services/forms/tests/test_migration_0001.py` 12 tests (up, down and up again; `forms_app` without BYPASSRLS; forced row-level security on all four tables; cross-tenant read and write refused on every table; nothing visible without a tenant; published versions frozen for content, number and state; no DELETE for `forms_app` on any table; active names unique ignoring case with archived names reusable; version numbers unique per checklist). First run failed because the migration changed the schema owner, which left the Alembic version table unwritable; fixed by following the platform's grant pattern (owner role gets USAGE and CREATE). The migration function app and the image's migration files come with T16.
- 19-12-2026, T6 implemented. Evidence: `services/forms/tests/test_content.py` 28 tests (ten field types and four presets as recorded; counts and maximum; every publish rule in BR-003-02; settings and limits checked on save; https links, at most five; unique ids; conditions must point to an earlier question and its answers, compare only on numeric types; reading order with subsections; moves that break a condition name the dependent question; score and maximum with hidden and N/A questions; multiple-choice maximum; scoring off). Spec BR-003-04 reworded: the multiple-choice maximum is the sum of the highest option scores up to the maximum selections (the earlier "highest score times selections" wording overstated it).
