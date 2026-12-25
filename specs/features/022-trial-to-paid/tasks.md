# 022. Tasks

RPI phase 2 output. Follow in order; every task test first. Each module a task touches raises its patch version (012).

Board: epic #496, feature #614, stories #615 (US-022-01), #616 (US-022-02) and #617 (US-022-03), tasks below.

| # | Task | FR / AC | Files | Done when | Status |
|---|---|---|---|---|---|
| T1 | Catalogue in `plans.json`, `GET /pricing`, catalogue load (#618) | FR-022-01 to 03; AC-022-01 | `deploy/billing/plans.json`, platform `routes/pricing.py`, `settings.py`, `billing.py`, tests | `/pricing` returns both plans in INR without a token; 009 billing tests pass | todo |
| T2 | Plan cards and pricing on sign-up (#619) | FR-022-03; AC-022-02 | ui-kit `PlanCards`, host `SignUpPage.tsx`, tests | Cards show the prices; the switch changes them; axe clean | todo |
| T3 | Billing: choose a plan, thank-you, banner link (#620) | FR-022-06 to 08; AC-022-05 | configuration `BillingPage.tsx`, host banner, tests | Choosing a plan opens checkout with plan, cycle and quantity | todo |
| T4 | Trial welcome on Get started (#621) | FR-022-04; AC-022-03 | forms remote Get started, tests | Card shows days left and steps with done marks | todo |
| T5 | Trial reminder emails (#622) | FR-022-05; AC-022-04 | migration 0021, `trial_reminders.py`, Terraform, tests | Each email once; the job is scheduled daily | todo |
| T6 | Razorpay set-up tool and runbook (#623) | FR-022-09; AC-022-06 | `tools/razorpay_setup.py`, runbook, tests | Against a fake Razorpay, running twice makes each plan once | todo |
| T7 | e2e and docs (#624) | all | e2e, README, screen coverage | Trial to paid end to end on the local stack | todo |

## Implementation log

- 23-12-2026: spec, research, plan and tasks written together (constitution amendment 1).
