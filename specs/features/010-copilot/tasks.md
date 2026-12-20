# 010. Tasks

RPI phase 2 output. Follow in order; one pull request per task or small group; every task test first. Builds after 009 group 6 (management view) for T12; T1 to T11 need only 001 to 008.

Board: feature #332; tasks T1 to T14 are created under it when this folder merges.

## Group 1: service and controls

| # | Task | FR / AC | Files | Done when | Status |
|---|---|---|---|---|---|
| T1 | Check research R3 and R4 against AWS documentation and settle A2; new service `services/copilot` from the template; migrations (`ai_settings`, `ai_usage`, `ai_usage_minute`); catalogue rows (A10); `ModelClient` protocol with Bedrock and scripted clients (A3) | FR-010-01, 02, AC-010-01 | `services/copilot/*`, `services/platform/*` (catalogue), plan.md A2 | migrations up and down; cross-tenant tests; scripted client used by every test | todo |
| T2 | AI settings API: get, turn on with notice acceptance, turn off; activity log; tenant switch checked on every route; usage and allowance read | FR-010-01, 02, 04, AC-010-01, 07 | `services/copilot/*` | AC-010-01 and AC-010-07 at service level | todo |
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
