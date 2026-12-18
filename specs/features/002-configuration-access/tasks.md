# 002. Tasks

Plan written 19-12-2026; awaits product owner review (pending assumptions A5, A7, A9, A10, A11, A14). No task starts before the plan is approved.

RPI phase 2 output, phase 3 input. Each task is small enough to finish and verify in one sitting, and leaves the build green. Paths are relative to the repository root. "AWS-only" marks checks the implementer cannot run; those are deferred to the product owner. Every backend task includes its cross-tenant test, activity log assertions and OpenAPI update (`python -m getaudits_platform.export_openapi`); every remote task includes axe checks and keeps the size check green.

## Group 1: people and access

| # | Task | FR / AC | Files | Done when | Status |
|---|---|---|---|---|---|
| T1 | Migration 0006: user fields (first and last name, mobile country code, reports to, licence expiry, last active, is owner, responsible locations), status 3 invited, one active Owner per tenant, `licence_seats`, system role and policy Owner; seed marks the first admin as Owner | FR-002-06, 09, 12, 13; AC-002-06, 24 | `services/platform/migrations/versions/0006_*.py`, `seed.py`, `tests/test_migration_0006.py`, cross-tenant test table | migration up and down pass on Postgres; second active Owner refused by the index; new table in the cross-tenant test | todo |
| T2 | Identity interface: `IdentityProvider`, `FakeIdentity`, `CognitoIdentity` (boto3 1.45.3, stubbed client); expiry check in `context.py` (403 `licence_expired`); `/me` sets Invited to Active and writes `last_active_at` at most every 5 minutes | FR-002-07, 11, 15; AC-002-03, 05 | `getaudits_platform/identity.py`, `context.py`, `routes/me.py`, `services/platform/pyproject.toml`, tests | tests for fake and stubbed Cognito pass; expired user refused on any endpoint; first `/me` activates | todo |
| T3 | Feature catalogue and levels: rows, keys, actions per level, capabilities, tier ceilings (A3, A5); `SYSTEM_GRANTS` FULL extended; Owner capsule unrestricted; `GET /permission-catalogue` | FR-002-23, 24; AC-002-10 | `getaudits_platform/features.py`, `entitlements.py`, `routes/catalogue.py`, `tests/test_features.py` | table test: every row's Lite and Guest ceiling matches research matrix and A3; catalogue endpoint snapshot | todo |
| T4 | Grant ceiling: `check_grant` per research R7 steps 1 to 6, per company, with dynamic selections expanded | FR-002-27, 28; AC-002-11, 12, 14 | `getaudits_platform/ceiling.py`, `tests/test_ceiling.py` | table-driven tests for all R7 cases pass, including Owner, one-company admin, "all" without unrestricted capsule, lowering allowed, tag selection fully inside | todo |
| T5 | Users API: list with filters and sort, invite, resend, get, edit, archive, restore, activity, licence seats, people tree | FR-002-05 to 15; AC-002-01, 03 to 07 | `routes/users.py`, `repo/users.py`, `schemas/users.py`, tests | integration tests for AC-002-01, 03 to 07 pass with fake identity; Owner edits refused; invite failure in identity leaves no row | todo |
| T6 | Support commands: `seats`, `transfer-owner`, each logged with user "support" | FR-002-12, 13 | `getaudits_platform/support.py`, tests | commands change seats and Owner in a test database and write one log row each | todo |
| T7 | Roles, permission sets and access preview API: CRUD, archive, restore, system records refused, tier caps, ceiling, tier change with affected users and confirm, role in use, preview with masking | FR-002-16 to 29; AC-002-08 to 15 | `routes/roles.py`, `routes/policies.py`, `routes/preview.py`, repos, schemas, tests | integration tests for AC-002-08 to 15 pass | todo |
| T8 | UI kit `Stepper`, `TreeView`, `ColumnChooser`, `downloadCsv`; configuration remote screens load lazily; size check per the A10 decision | FR-002-01, 22, 29, 44; plan A10 | `web/packages/ui-kit/src/*`, `web/remotes/configuration/src/App.tsx`, `web/tools/checks/*`, `web/budgets.json` | UI kit tests with keyboard and axe pass; size check passes with the chosen budget rule | todo |
| T9 | Users screens: list (seats, no-access count, column chooser, row menu), invite dialog (licence filters roles, role preview), edit page (Owner read-only), activity log | FR-002-05 to 15; AC-002-02, 23 | `web/remotes/configuration/src/users/*`, `features.ts`, tests | remote tests for AC-002-02 and list behaviour pass; generated client updated | todo |
| T10 | Roles and permissions screens: roles list and form with tier change confirmation; permissions list; four-step builder with live summary and ceiling banner; preview access dialog with CSV | FR-002-16 to 29; AC-002-08, 15, 23 | `web/remotes/configuration/src/roles/*`, `permissions/*`, `preview/*`, tests | remote tests pass; builder refuses above-tier levels in the form and shows server violations | todo |
| T11 | Infra: platform function env `GETAUDITS_USER_POOL_ID`, IAM for the three Cognito admin calls on the pool ARN only, invitation template, temporary password 7 days | FR-002-07, 10 | `infra/stacks/base.py`, `infra/stacks/platform.py`, `infra/tests/*` | `cdk synth` dev and pilot pass; template assertions for IAM scope and template text; AWS-only: a real invite email arrives | todo |

## Group 2: setup data

| # | Task | FR / AC | Files | Done when | Status |
|---|---|---|---|---|---|
| T12 | Migrations 0007 (tag categories and tags, free-text tag migration, GIN indexes) and 0008 (departments, custom fields, hierarchy path index) | FR-002-31, 33 to 39, 44; AC-002-24 | `migrations/versions/0007_*.py`, `0008_*.py`, tests | up and down pass; tag migration test keeps every value (count before equals count after); cross-tenant tests for new tables | todo |
| T13 | Tags API and Tags screen: categories as cards, tags with usage counts, rename, archive, restore | FR-002-33 to 36; AC-002-17, 18 | `routes/tags.py`, repo, schemas, `web/remotes/configuration/src/tags/*`, tests | AC-002-17 and 18 integration tests and remote tests pass | todo |
| T14 | Departments API and screen (built-in icons, tags; no checklists yet) | FR-002-30 to 32; AC-002-16 | `routes/departments.py`, `web/remotes/configuration/src/departments/*`, tests | AC-002-16 passes; duplicate name refused | todo |
| T15 | Custom fields API and screen | FR-002-37 to 39; AC-002-19, 20 | `routes/custom_fields.py`, `web/remotes/configuration/src/custom-fields/*`, tests | AC-002-19 and 20 pass | todo |
| T16 | Hierarchy API and screen: types, nodes, rename, move, archive rules, one analytics spine; People tab tree | FR-002-44; AC-002-26 | `routes/hierarchy.py`, `web/remotes/configuration/src/hierarchy/*`, tests | AC-002-26 passes; move rewrites subtree paths in one transaction | todo |
| T17 | End-to-end: invite then sign in with the fake identity; limited admin refused above their access; tag-scoped set reaches a newly tagged location | AC-002-01, 11, 13 | `web/e2e/tests/*`, `tools/local-stack.py` | `pnpm e2e` passes | todo |
| T18 | Docs: README configuration section, `docs/migration/action-names.md`, runbook Cognito steps; end-of-batch full suites | FR-002-02 | `README.md`, `docs/*`, `tools/tests/test_docs.py` | docs tests pass; full `uv run pytest`, `pnpm -r test`, `pnpm -r build`, guardrail scan clean | todo |

## Group 3: checklist-linked parts (after feature 003)

| # | Task | FR / AC | Files | Done when | Status |
|---|---|---|---|---|---|
| T19 | Migration 0009 and API: associations (scope, checklists static or dynamic, company, locations, custom fields, name defaults and numbering), department checklists, checklist tag counts, via the form service's checklist API | FR-002-31, 40 to 43; AC-002-21, 22 | `migrations/versions/0009_*.py`, `routes/associations.py`, tests | AC-002-21 and 22 pass | blocked (003) |
| T20 | Screens: associations list and form, department checklist picker, checklist data access in the permission builder | FR-002-25, 40 to 43; AC-002-23 | `web/remotes/configuration/src/associations/*`, `departments/*`, `permissions/*` | remote tests pass | blocked (003) |

## Implementation log

Record deviations from plan.md here, with the plan or spec change that was made.
