# 022. Tasks

RPI phase 2 output. Follow in order; every task test first. Each module a task touches raises its patch version (012).

Board: epic #496, feature #614, stories #615 (US-022-01), #616 (US-022-02) and #617 (US-022-03), tasks below.

| # | Task | FR / AC | Files | Done when | Status |
|---|---|---|---|---|---|
| T1 | Catalogue in `plans.json`, `GET /pricing`, catalogue load (#618) | FR-022-01 to 03; AC-022-01 | platform `plans.json`, `routes/pricing.py`, `settings.py`, `billing.py`, tests | `/pricing` returns both plans in INR without a token; 009 billing tests pass | done |
| T2 | Plan cards and pricing on sign-up (#619) | FR-022-03; AC-022-02 | ui-parts `PlanCards`, host `SignUpPage.tsx`, tests | Cards show the prices; the switch changes them; axe clean | done |
| T3 | Billing: choose a plan, thank-you, banner link (#620) | FR-022-06 to 08; AC-022-05 | configuration `BillingPage.tsx`, host banner, tests | Choosing a plan opens checkout with plan, cycle and quantity | done |
| T4 | Trial welcome on Get started (#621) | FR-022-04; AC-022-03 | forms remote Get started, tests | Card shows days left and steps with done marks | done |
| T5 | Trial reminder emails (#622) | FR-022-05; AC-022-04 | migration 0021, `trial_reminders.py`, Terraform, tests | Each email once; the job is scheduled daily | done |
| T6 | Razorpay set-up tool and runbook (#623) | FR-022-09; AC-022-06 | `tools/razorpay_setup.py`, runbook, tests | Against a fake Razorpay, running twice makes each plan once | done |
| T7 | e2e and docs (#624) | all | e2e, README, screen coverage | Trial to paid end to end on the local stack | done |

## Implementation log

- 23-12-2026: spec, research, plan and tasks written together (constitution amendment 1).
- 25-12-2026, T1 (#618): `plans.json` sits in the platform package, not `deploy/billing`: the image already packages it and a price change raises the platform's version by itself. A price may have no Razorpay id yet; checkout then answers `checkout_not_set_up`. `GETAUDITS_STAGE` picks the stage's ids.
- 25-12-2026, T2 (#619): `PlanCards` is in `ui-parts`, not `ui-kit`, so it stays out of the host's first load (budget 184 KB); the sign-up page's own chunk carries it.
- 25-12-2026, T3 (#620): the read only banner already linked the Owner to Billing (009), so it did not change. Billing looks again when the person comes back from the checkout tab.
- 25-12-2026, T4 (#621): `/me` billing gains `trial`. The welcome counts published checklists, people and submitted audits through each module's own list.
- 25-12-2026, T5 (#622): days are whole calendar days (UTC). If a run is missed the email goes with the next one and says the real number of days left; a trial that ended more than 2 days ago gets none. The function is `getaudits-<stage>-platform-trials`, daily at 09:00 in India.
- 25-12-2026, T6 (#623): the command writes the secret to a file outside the repository and prints no secret, instead of printing the JSON. The secret holds the keys and the webhook secret, not the plans (plan A3). No `httpx`: it uses the platform's own Razorpay client.
- 25-12-2026, T7 (#624): `web/e2e/tests/trial-to-paid.spec.ts`. The local stack now sells the repository's plans, so `billing.spec.ts` reads Starter.
