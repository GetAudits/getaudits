# 021. Tasks

RPI phase 2 output. Follow in order; every task test first. Each module a task touches raises its patch version (012).

Board: epic #496, feature #607, stories #608 (US-021-01) and #609 (US-021-02), tasks below.

| # | Task | FR / AC | Files | Done when | Status |
|---|---|---|---|---|---|
| T1 | Trial tenant: migration, `start_trial`, sign-up route, trial read only and notices, tests (#610) | FR-021-02 to 07; AC-021-01 to 04, 06 | migration 0019, `sign_up.py`, `routes/sign_up.py`, `provision.py`, `billing.py`, `settings.py`, tests | Platform tests for sign-up, limits, used email, trial end and notices pass; full platform suite passes | todo |
| T2 | Sign-up page and the sign-in link (#611) | FR-021-01, 04, 08; AC-021-05 | `web/host/src/shell/SignUpPage.tsx`, `signIn.tsx`, routes, tests | Host tests for the form, errors and success state pass; budget holds | todo |
| T3 | e2e, visual shots and docs (#612) | AC-021-01, 05 | `web/e2e/tests/sign-up.spec.ts`, `visual.spec.ts`, README, screen coverage | Sign-up end to end on the local stack; shots at 390 and 1280 in both themes | todo |

## Implementation log

- 23-12-2026: spec, research, plan and tasks written together (constitution amendment 1). The product owner first asked for a 7 day trial, then "make it 2 weeks": the trial is 14 days.
