# 021. Plan

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1) |
| Spec | [spec.md](spec.md) |
| Research | [research.md](research.md) |

## Summary

A public `POST /sign-up` in the platform service creates a trial tenant. A narrow `SECURITY DEFINER` function does the parts `platform_app` may not (check the limits, record the attempt, create the tenant, seed its defaults, start the trial plan); the rest (Owner, role, first company, activity log, licence limits) runs as `platform_app` under row-level security, reusing provisioning's steps, with the Cognito invite last so a failed invite keeps nothing (R1, R2). The trial is a `tenant_plans` row with source `trial`; billing's read only rule and notice learn it (R3). The host gets a `/sign-up` page in the sign-in frame. No infrastructure change.

## Constitution check

| Article | Complies | Notes |
|---|---|---|
| 1 Spec before code | Yes | This spec, research, plan and tasks |
| 2 Tenant isolation | Yes | The definer function only creates a tenant and its trial; everything else runs under row-level security with `SET LOCAL app.tenant_id` |
| 3 Server-side access | Yes | The route needs no token by design; the limits are checked in the database |
| 4 Nothing deleted | Yes | A trial that ends turns read only; nothing is removed |
| 5 Activity log | Yes | The first company's create is logged in the Owner's name, as in provisioning |
| 8 Report, never certify | Yes | No claims on the page |

## Parts

| Part | Where | What |
|---|---|---|
| Migration 0020 | `services/platform/migrations/versions/0020_sign_up_trial.py` | `tenant_plans.source` allows `trial`; tenant table `platform.sign_up_attempts` (tenant, time, email and address hashes) with forced row-level security; `platform.sign_up_check(email_hash, address_hash, per_hour, per_day, code_base)` owned by role `platform_sign_up` (reads only hashes, times and tenant codes) returns the refusal, if any, and the first free company code; `platform.start_trial(name, code, days)` owned by `platform_owner` creates the tenant named by `app.tenant_id`, seeds it and starts the trial; both granted to `platform_app` only |
| Sign-up | `services/platform/src/getaudits_platform/sign_up.py` | Request model (company name, first and last name, email, hidden `website` field), company code from the name (letters and digits, up to 12, then a number if taken), address from `CloudFront-Viewer-Address`, else the first `X-Forwarded-For` entry, else one shared bucket; keyed hashes; calls `start_trial`, then the Owner, role, company and log as provisioning does, then the licence limits, then the invite |
| Route | `services/platform/src/getaudits_platform/routes/sign_up.py` | `POST /sign-up`, no token; 201 with `{companyCode, signInPath}`; 409 `email_in_use`; 429 `sign_up_busy`; a filled hidden field answers 201 and creates nothing |
| Shared steps | `sign_up.py` | Async copies of provisioning's Owner, role and first company steps (provisioning is synchronous) |
| Billing | `billing.py` | `read_only(expires_at, now, source)`: a trial is read only from `expires_at`, other plans seven days after; `renewal_notice` writes the trial notices (FR-021-05, 06); the plan view names `trial` "Free trial"; a confirmed paid plan replaces the trial row as today |
| Settings | `settings.py` | `sign_up_enabled` (default on), `sign_up_per_hour` 3, `sign_up_per_day` 50, `trial_days` 14 |
| Page | `web/host/src/shell/SignUpPage.tsx`, route `/sign-up` in the sign-in chunk | `SignInFrame` with "Start your free trial" and "14 days, every feature, no card needed."; the four fields, the hidden field, errors from the kit; on success the "Check your email" state with the sign-in address; the sign-in card's link to it |

## Assumptions

| # | Assumption | Status |
|---|---|---|
| A1 | Trial licences 5 Full, 5 Lite, 5 Guest (spec open question 1) | Decided |
| A2 | A trial is read only from its end, with no seven day grace (open question 2) | Decided |
| A3 | The visitor's address comes from `CloudFront-Viewer-Address`, else `X-Forwarded-For` (R5); checked on dev after the merge | Pending |
| A4 | No new package: hashing with `hmac`, the form with kit parts | Decided |

## Outputs

OpenAPI for the platform regenerated; README and screen coverage updated; handbook note on sign-up.
