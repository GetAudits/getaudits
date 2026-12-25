# 022. Plan

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1) |
| Spec | [spec.md](spec.md) |
| Research | [research.md](research.md) |

## Summary

The catalogue moves into `services/platform/src/getaudits_platform/plans.json` (prices, seats, listed features; Razorpay plan ids per stage). The platform reads it for `/pricing` and for checkout, with the secret keeping only keys and webhook secret. The host shows plan cards on sign-up; the forms remote adds the trial welcome card to Get started; the configuration remote's Billing shows plan cards and a thank-you; a daily platform job sends the three trial emails once each. A tool makes the Razorpay plans.

## Constitution check

| Article | Complies | Notes |
|---|---|---|
| 1 Spec before code | Yes | This spec, research, plan and tasks |
| 2 Tenant isolation | Yes | The reminder job runs per tenant with `SET LOCAL app.tenant_id`, finding trials through a narrow definer function like 021's |
| 4 Nothing deleted | Yes | Reminders are recorded, never removed |
| 5 Activity log | Yes | Plan changes already log (009) |
| 8 Report, never certify | Yes | No claims on the pricing cards |

## Parts

| Part | Where | What |
|---|---|---|
| Catalogue | `services/platform/src/getaudits_platform/plans.json` | Starter and Business, monthly and yearly, paise, seats, listed features; per stage Razorpay plan ids (empty until made) |
| Prices | `services/platform/.../routes/pricing.py` | `GET /pricing`, no token: plans with code, name, seats, and per cycle `amountPaise` and `currency: INR` |
| Catalogue load | `settings.py`, `billing.py` | The catalogue from `plans.json` (bundled in the image) with the stage's plan ids; the secret's `plans` still wins when present, so 009 keeps working |
| Reminders | `services/platform/.../trial_reminders.py`, migration 0021, Terraform | `platform.trial_reminders` (tenant, kind, sent at), a definer function listing trials ending within 4 days, a daily scheduled function, email to the Owner, each kind once |
| Plan cards | `web/packages/ui-parts` `PlanCards` | Cards with a Monthly / Yearly switch, used by sign-up and Billing |
| Sign-up | `web/host/src/shell/SignUpPage.tsx` | Plan cards under the form, from `/pricing` |
| Welcome | `web/remotes/forms` Get started | Trial card: days left (from `/me`), four steps with done marks |
| Billing | `web/remotes/configuration/src/billing/BillingPage.tsx` | Plan cards when on a trial or after it; licences then checkout; thank-you after a confirmed payment |
| Banner link | `web/host` | The read only banner links to Billing for the Owner |
| Set-up tool | `tools/razorpay_setup.py` | Makes missing Razorpay plans, writes ids into `plans.json`, writes the secret JSON to a file outside the repository |

## Assumptions

| # | Assumption | Status |
|---|---|---|
| A1 | Prices as spec open question 1 | Decided |
| A2 | Every plan has every feature (R2) | Decided |
| A3 | The secret keeps keys and webhook secret; the catalogue comes from the repository | Decided |
| A4 | Razorpay plan API as in R5, checked against its documentation when keys arrive | Pending |
| A5 | No new package: the tool uses the platform's own Razorpay client | Decided |
