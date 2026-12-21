# 010. Tasks

RPI phase 2 output. Follow in order; one pull request per task or small group; every task test first. Builds after 009 group 6 (management view) for T12; T1 to T11 need only 001 to 008.

Board: feature #332; tasks T1 to T14 are created under it when this folder merges.

## Group 1: service and controls

| # | Task | FR / AC | Files | Done when | Status |
|---|---|---|---|---|---|
| T1 | Check research R3 and R4 against AWS documentation and settle A2; new service `services/copilot` from the template; migrations (`ai_settings`, `ai_usage`, `ai_usage_minute`); catalogue rows (A10); `ModelClient` protocol with Bedrock and scripted clients (A3) | FR-010-01, 02, AC-010-01 | `services/copilot/*`, `services/platform/*` (catalogue), plan.md A2 | migrations up and down; cross-tenant tests; scripted client used by every test | done |
| T2 | AI settings API: get, turn on with notice acceptance, turn off; activity log; tenant switch checked on every route; usage and allowance read | FR-010-01, 02, 04, AC-010-01, 07 | `services/copilot/*` | AC-010-01 and AC-010-07 at service level | done |
| T3 | Allowance and per person limit (A9), 80 percent email through notifications | FR-010-04, AC-010-07 | `services/copilot/*` | limits tested at the edges; one email a month | todo |

## Group 2: drafting

| # | Task | FR / AC | Files | Done when | Status |
|---|---|---|---|---|---|
| T4 | Create with AI route: structured output draft (A5), content and wording checks, one retry, refusal handling (A4) | FR-010-05, 06, 16, 17, AC-010-02, 06 | `services/copilot/*` | draft passes forms content checks; claim words refused after one retry | todo |
| T5 | Forms `ai_drafted` (A11): migration, create with `origin: "ai"`, cleared on edit or publish, activity log text, OpenAPI and client regenerated | FR-010-07, AC-010-02 | `services/forms/*`, `web/remotes/forms/src/api/*` | flag set and cleared as specified | todo |
| T6 | Convert document route: presigned upload (A8), type, size and page checks, Word text extraction, PDF and images inline, unreadable items, 24 hour expiry | FR-010-08, 09, AC-010-03 | `services/copilot/*` | AC-010-03 at service level | todo |

## Group 3: Copilot

| # | Task | FR / AC | Files | Done when | Status |
|---|---|---|---|---|---|
| T7 | Analytics `internal_app.py` with read routes for the tools (A13); copilot read tools (A6) with name replacement; chat route with streaming, conversations and messages tables, figures stored with each answer | FR-010-10, 11, 14, AC-010-04, 05, 08 | `services/analytics/*`, `services/copilot/*` | AC-010-04, AC-010-05 and AC-010-08 at service level | todo |
| T8 | Conversations list, delete, 90 day sweep (A15); draft card from chat (FR-010-13) | FR-010-12, 13 | `services/copilot/*` | sweep tested; draft card opens the T4 flow | todo |
| T9 | `web/remotes/copilot`: Copilot page (suggestions, streaming answer in a live region, figures links, attach file, conversation list), AI settings page with notice; manifest entry (A12) | FR-010-01, 10 to 13, AC-010-09 | `web/remotes/copilot/*`, remotes manifest | tests and axe checks pass; remote and lazy chunk budgets kept; host unchanged | todo |

## Group 4: screens in other modules and delivery

| # | Task | FR / AC | Files | Done when | Status |
|---|---|---|---|---|---|
| T10 | Infra stack `copilot` and the analytics internal function (plan AWS resources); local stack runs copilot with the scripted model | FR-010-03, 04 | `infra/*`, `tools/local-stack.py` | synth and template tests pass; local stack starts copilot | todo |
| T11 | Forms remote: Create with AI and Convert document tiles (shown only when AI is on), dialogs, preview, Use this draft, AI draft label in list, builder and preview | FR-010-05 to 09, AC-010-02, 03, 09 | `web/remotes/forms/*` | tests and axe checks pass; lazy chunk budget kept | todo |
| T12 | AI insights: copilot insights route (A14) and the tab on the 009 management view | FR-010-15 | `services/copilot/*`, management view remote | insights cached per day; refresh limit enforced | todo |
| T13 | End-to-end spec on the local stack (plan test plan); README section and runbook steps (enable model access on the AWS account, region, allowance setting) | AC-010-01 to 04, 09 | `web/e2e/*`, `README.md`, `docs/runbook.md` | e2e passes in CI; docs tests pass | todo |
| T14 | Screen coverage rows for Copilot, Create with AI, Convert document and AI insights marked Built; feature closed when every acceptance criterion has evidence | all | `specs/screen-coverage.md`, this file | coverage and docs tests pass | todo |

## Implementation log

- 20-12-2026: spec, research, plan and tasks written together (constitution amendment 1).
- 21-12-2026, T1 done. Evidence: `services/copilot/tests/test_migration_0001.py` (up and down; roles without bypass; every table forces row-level security; AC-010-08 cross-tenant rows invisible and unwritable in every table; usage, settings and log never deleted; the activity log feeds the audit trail outbox; AI cannot be on without an accepted notice), `test_model.py` (request body: cached system prompt, effort, structured output, auto tool choice, no thinking setting; Bedrock client counts cached tokens, returns refusals, maps failures to unavailable, targets `https://bedrock-mantle.<AI region>.api.aws/anthropic/`; scripted client keeps every request and streams), `test_app.py`, `test_migrate_app.py`, `test_openapi_snapshot.py` (38 passed); platform `test_features.py` (`feat:copilot` and `feat:ai_settings` rows, the copilot grant rows) and the full platform suite; tools tests for the CI job. Research R3 and R4 checked against AWS documentation (research.md, read 21-12-2026). Deviations: (1) plan A2 settled on the fallback: the Regional endpoint of `eu-west-1`, an EU region with in-region only routing, chosen by the client's `aws_region` (the SDK builds `bedrock-mantle.<region>.api.aws`). The region is deployment configuration (`GETAUDITS_AI_REGION`, default the service's region): the infra rule against region names in code applies, so T10 and the runbook set it; no page says how an EU geography profile is chosen on this endpoint. Regional endpoints cost about 10 percent more than global (R3). Each reply's `usage.inference_geo` is logged, and the runbook (T13) adds a check that it shows the EU before AI is turned on for customers. (2) Plan A10 named the actions `copilot:use` and `ai_settings:manage`; the catalogue's actions are levels of a row, so asking Copilot is `copilot:portal:view` on `feat:copilot` (Full, Lite and Guest, like analytics) and managing the switch is `ai_setting:portal:edit` on the configuration row `feat:ai_settings`. The copilot grant also carries the analytics, actions and schedules rows so T7's read tools can forward it. (3) The model ARN format for `bedrock-mantle:CreateInference` is not in the AWS pages read (the Service Authorization Reference page for Bedrock Mantle served no content); T10 records how the IAM statement is scoped. (4) The AWS pages read do not say whether prompts are used to train models, so the notice in T2 quotes only what AWS states (content is not shared with model providers; AWS may keep inputs and outputs for abuse detection) and does not make the training statement FR-010-01 asks for; listed in the spec as an open point for the product owner. Whether Opus 5.5 requires the 30 day retention mode is also not stated; the runbook check reads the model's `data_retention` from the endpoint. (5) The service Dockerfile comes with T10, with the infra, as for media.
- 21-12-2026, T2 done. Evidence: `services/copilot/tests/test_settings_api.py` (AC-010-01: a new tenant has AI off and model routes answer 403 `ai_disabled`; the administrator reads the notice and accepts its version, AI turns on, and the activity log has the acceptance with user and time and feeds the audit trail; the current notice version is required; turning off stops AI at once, keeps the acceptance on record and is logged once; settings need configuration access; AC-010-07: at the allowance, 429 `ai_allowance_used` with the reset date; tenants are separate). Deviations: (1) `GET /ai-status` added, open to any signed-in person with a copilot grant, so the forms and copilot remotes can show or hide the AI tiles and menu without configuration access. (2) The checks every model route runs first live in `guard.before_model` (AI on, allowance left); tests reach it through a test-only probe route, since no model route exists before T4. (3) The notice quotes only AWS's sentences on data handling and names the AWS region code it is configured with (spec Q9; plan A2).
- 21-12-2026, CodeAnt on #426 (T1), fixed in the T2 pull request: an allowance of 0 tokens a month was replaced by the default (`monthly_tokens or DEFAULT_MONTHLY_TOKENS`); 0 is now kept and the setting refuses negative values (`test_app.py`). The plan's constitution check and FR-010-10 still named the old actions `copilot:use` and `ai_settings:manage`; both now name `copilot:portal:view` and `ai_setting:portal:edit`.
