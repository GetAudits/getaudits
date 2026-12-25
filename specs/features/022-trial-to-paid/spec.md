# 022. From trial to paid: plans in rupees, onboarding and payment

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1); open questions take the recommended option and are listed at the end for the product owner's later review |
| Phase | 9 |
| Depends on | 021 (sign-up and the trial), 009 (billing through Razorpay), 008 (get started), 006 (email) |
| Business spec | Product owner, 23-12-2026: "need payment to be done", "the currency should be INR and reduce a bit amount" (with screenshots of a pricing page: a free trial card, Starter and Enterprise per user per month, annual billing 20% off), "can we implement onboarding concept after trial end and etc". The screenshots are a reference for what a pricing page shows, not a design to copy. |
| Rules used | [Screen standards](../../screen-standards.md) 1, 3 (figures and cards), 7 (devices), 8 (accessibility) |
| Remote / service | `services/platform` (plans, public prices, trial reminders), `web/host` (pricing on sign-up, welcome), `web/remotes/forms` (the welcome card on Get started), `web/remotes/configuration` (choose a plan), `tools/` (Razorpay set-up) |

## Why

021 lets anyone start a 14-day trial, but a trial only pays off if people get value in the 14 days and can pay in rupees, in a few clicks, when it ends. Checkout through Razorpay exists (009) but dev has no plans or keys, so nobody can pay yet.

## What

### Plans and prices

- **FR-022-01:** Two paid plans, priced in rupees per Full licence per month, with yearly billing 20% cheaper (recommended prices, open question 1):

  | Plan | Monthly billing | Yearly billing (per month) | Included Lite seats | Included Guest seats |
  |---|---|---|---|---|
  | Starter | ₹699 | ₹559 (₹6,708 a year) | 10 | 10 |
  | Business | ₹1,999 | ₹1,599 (₹19,188 a year) | no limit | no limit |

  Prices are below those of the reference page. GST is added at checkout as Razorpay and the product owner's tax set-up decide; GetAudits shows prices "plus GST".
- **FR-022-02:** The catalogue (codes, names, prices, seats, which features each plan lists) lives in one file in the repository, `services/platform/src/getaudits_platform/plans.json`, so prices change without a code change. Each environment's Razorpay plan ids are added to it when the plans are made in Razorpay (FR-022-09).
- **FR-022-03:** A public, read only `GET /pricing` returns the plans and prices without a token, and the sign-up page shows them across the full width of the page, under the form, as plan cards: the free trial, Starter and Business, with a Monthly / Yearly switch. Nothing on it claims compliance or names customers.

### Onboarding through the trial

- **FR-022-04:** On a trial, Get started (008) opens with a welcome card: "Your free trial: N days left", and four next steps, each a link: pick a template or build a checklist, invite your team, run your first audit, see your report. A step shows as done once its data exists in the tenant: a published checklist (forms), a second user (platform), a submitted audit (audits); the report step is done with the first submitted audit, whose report exists from then.
- **FR-022-05:** The Owner gets three emails, each once: 4 days before the trial ends, 1 day before, and the day it ends. Each says the date, what happens (read only, nothing deleted) and links to choose a plan. A scheduled platform job sends them once a day.

### Choosing a plan and paying

- **FR-022-06:** During the trial and after it ends, Billing (009) shows the plans as cards with the Monthly / Yearly switch, the price per Full licence, and "Choose Starter" / "Choose Business". Choosing asks how many Full licences (at least the number in use) and opens Razorpay's hosted checkout, as Change plan does today.
- **FR-022-07:** The read only banner after the trial (021 FR-021-06) links straight to Billing for the Owner.
- **FR-022-08:** When Razorpay confirms the payment, the plan replaces the trial (009 webhook), the account is no longer read only, and the Owner sees "Thank you. You are on <plan> until <date>." Nothing from the trial is lost.

### Payment set-up

- **FR-022-09:** A command, `uv run python tools/razorpay_setup.py`, given the Razorpay key id and secret, creates each plan and cycle in Razorpay from `plans.json` (once; it reuses plans that exist), writes the plan ids back, and writes the JSON for the `getaudits-<stage>-razorpay` secret to a file outside the repository. The runbook lists the steps: Razorpay test keys, run the command, store the secret, add the webhook.

## Acceptance criteria

- AC-022-01: Given the catalogue, when `/pricing` is called without a token, then it returns Starter and Business with monthly and yearly prices in paise and currency INR.
- AC-022-02: Given the sign-up page, when it opens, then the plan cards show ₹699 and ₹1,999 a month, and the yearly switch shows ₹559 and ₹1,599 a month.
- AC-022-03: Given a trial tenant with no checklist, when its Owner opens Get started, then the welcome card shows the days left and the four steps, none done; after a checklist is published, the first step is done.
- AC-022-04: Given a trial ending in 4 days, when the daily job runs twice, then the Owner gets one "4 days left" email.
- AC-022-05: Given a trial that ended, when its Owner chooses Starter yearly for 3 licences, then Razorpay checkout opens for that plan and quantity; when the webhook confirms it, the tenant is on Starter and not read only.
- AC-022-06: Given Razorpay test keys, when the set-up command runs twice, then each plan and cycle exists once in Razorpay and `plans.json` with its ids parses as the catalogue.

## Out of scope

Limiting features by plan (every plan has every feature today; open question 3), coupons, extending a trial, refunds (done by hand in Razorpay, 009), invoices beyond what 009 shows.

## Open questions

1. Prices. Recommended: Starter ₹699 and Business ₹1,999 per Full licence a month, yearly 20% less. Change in `plans.json`; Razorpay plans are fixed once made, so a new price makes new Razorpay plans.
2. Plan names. Recommended: Starter and Business (the reference's "Enterprise" suggests custom contracts, which GetAudits does not offer yet).
3. Features by plan. Recommended: not now. Every plan has every feature, and plans differ by price and included Lite and Guest seats; limiting features needs its own feature.
4. Reminder days. Recommended: 4 days before, 1 day before and the day it ends.
5. Razorpay account. The product owner opens the Razorpay account and gives test keys; until then checkout says it is not set up.
