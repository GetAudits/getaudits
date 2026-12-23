# 022. Research

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1) |
| Spec | [spec.md](spec.md) |

## R1. What billing already does

009 T18 (`services/platform/src/getaudits_platform/billing.py`, `routes/billing.py`): a plan catalogue of `Plan` (code, name, catalogue features, included Lite and Guest seats, and per cycle the Razorpay plan id and the price of one Full licence in paise) read from the `billing_plans` JSON in the `getaudits-<stage>-razorpay` secret with the keys; `GET /billing/plans` (signed in); checkout through a Razorpay subscription whose quantity is the Full licences; a signed webhook applies the plan, cycle, expiry and seats once. Prices are in paise and Billing formats them as rupees (`BillingPage.tsx`, `money`). Dev has no such secret (checked 23-12-2026 with `aws secretsmanager list-secrets`), so Billing says checkout is not set up. The local stack's catalogue is one plan, Standard, ₹499 a month (`tools/local-stack.py`, `BILLING_PLANS`).

## R2. Plans' features

A plan's `features` are only listed on Billing (`routes/billing.py`, `_features`); access comes from roles and policies (002), not the plan. So plans cannot differ by feature without new work (spec open question 3).

## R3. Get started

008's Get started is in the forms remote; the platform keeps only the tenant's industry and when Get started was finished (`routes/get_started.py`). It does not know whether checklists, users or audits exist, so the welcome card asks each module's own list (forms checklists, platform users, audits) with a page size of one.

## R4. Scheduled jobs and email

A service module can have scheduled functions (`deploy/terraform/modules/service/main.tf`, `aws_cloudwatch_event_rule.schedule`; the actions service runs `schedules_app` every 15 minutes). Email goes through the shared transport (`getaudits_shared/mail*.py`, `transport_from_env`); the platform already sends Contact support mail with it. A daily platform job therefore needs a new scheduled function in Terraform, applied through `cd/tf-dev.sh` (it only adds).

## R5. Razorpay plans

Razorpay plans are created with `POST /v1/plans` (`period` daily, weekly, monthly or yearly; `interval`; `item` with `name`, `amount` in the smallest unit and `currency`), listed with `GET /v1/plans`, and cannot be edited or deleted once made, so a new price is a new plan (Razorpay Subscriptions API documentation, Plans). The set-up command finds an existing plan by its item name and amount before making one, so running it twice makes nothing twice. To be checked against the live documentation when the keys arrive (plan A4).
