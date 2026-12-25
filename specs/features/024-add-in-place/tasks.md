# 024. Tasks

RPI phase 2 output. Follow in order; every task test first. Each module a task touches raises its patch version (012).

Board: epic #496, feature #656, story #657 (US-024-01), tasks below.

| # | Task | FR / AC | Files | Done when | Status |
|---|---|---|---|---|---|
| T1 | The shared add button and the dialogs configuration exposes (#658) | FR-024-01 to 04; AC-024-05 | ui-parts, configuration `src/add`, tests | Each dialog saves and returns the new item | to do |
| T2 | Add a checklist from a template, published at once (#659) | FR-024-05; AC-024-02 | forms `AddChecklist.tsx`, tests | A template becomes a published checklist in one dialog | to do |
| T3 | Add in place on every form that picks from another list (#660) | FR-024-01 to 08; AC-024-01 to 05 | audits, schedules, actions, forms, configuration, tests | Every row of the spec's table works | to do |
| T4 | e2e and docs (#661) | all | e2e, README | A new company starts its first audit without leaving the page | to do |

## Implementation log

- 25-12-2026: spec, research, plan and tasks written together (constitution amendment 1).
