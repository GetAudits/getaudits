# 021. Sign up for a 14-day free trial

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1); open questions take the recommended option and are listed at the end for the product owner's later review |
| Phase | 9 |
| Depends on | 013 (provisioning, email and password sign-in), 009 (billing, plans and the read only state), 020 (the sign-in frame) |
| Business spec | Product owner, 23-12-2026: "signup option 7 trial version", then "make it 2 weeks". |
| Rules used | [Screen standards](../../screen-standards.md) 1 (page frame), 7 (devices), 8 (accessibility) |
| Remote / service | `web/host` (sign-up page), `services/platform` (sign-up route, trial plan) |

## Why

Today a new customer exists only when an operator provisions one (013). Anyone who finds GetAudits should be able to start using it on their own, for long enough to run real audits, before they pay.

## What

- **FR-021-01:** A public page, `/sign-up`, in the sign-in frame (020), asks for the company name, the person's first and last name and their work email. It needs no sign-in and no card. The page has its own layout (product owner, 25-12-2026): the form beside a moving picture of someone arriving for a first audit and three steps that say how the trial works; on a phone the form comes first.
- **FR-021-02:** Signing up creates the company (a new tenant with its defaults, its first company and the person as its Owner, as provisioning does) and sends the person the same email invite an operator's provisioning sends, with a temporary password. Owning the email is proven by signing in with that password.
- **FR-021-03:** The new tenant starts on a free trial: every feature, for 14 days from sign-up, with 5 Full, 5 Lite and 5 Guest licences.
- **FR-021-04:** After sign-up the page says where to go next: check the email for the temporary password, then sign in, with the company's own sign-in address (`/login/<company code>`). The company code is made from the company name and kept unique; nobody has to choose one.
- **FR-021-05:** During the trial the Owner sees a notice in the header: "Free trial: N days left. Choose a plan in Billing." Billing shows the plan as "Free trial" with its end date, and choosing a paid plan ends the trial.
- **FR-021-06:** When the trial ends without a paid plan, the account is read only straight away (paid plans keep their seven days, A20): everyone can still see and export, nothing is deleted, and the notice says "This account is read only: the free trial ended on <date>." with "Choose a plan in Billing." for the Owner and "Ask the account Owner to choose a plan." for others.
- **FR-021-07:** Sign-up cannot be abused cheaply: at most 3 sign-ups an hour from one address, at most 50 a day in all, one trial per email address ever, and a hidden field that people never fill. A refused sign-up says only "Sign-up is busy. Try again later." or, for an email already in use, "This email already has an account. Sign in instead."
- **FR-021-08:** The sign-in card links to sign-up: "New to GetAudits? Start a 14-day free trial." and the sign-up card links back: "Already have an account? Sign in."

## Acceptance criteria

- AC-021-01: Given the sign-up form filled in, when it is sent, then a tenant exists with its first company, the person is its Owner with a Full licence, the invite was sent, and the plan is a trial ending 14 days later.
- AC-021-02: Given a trial that ended yesterday, when anyone in the tenant signs in, then the account is read only and the notice says the trial ended.
- AC-021-03: Given an email that already has an account, when it signs up again, then nothing is created and the page says to sign in instead.
- AC-021-04: Given 3 sign-ups from one address in the last hour, when a fourth comes, then nothing is created and the page says sign-up is busy.
- AC-021-05: Given the sign-up page at 390 and 1280 pixels in light and dark, when it opens, then axe finds no serious issue and nothing sticks out past the screen.
- AC-021-06: Given the trial's Owner, when they choose a paid plan in Billing and it is confirmed, then the trial ends and the paid plan's rules apply.

## Out of scope

Payment details at sign-up, extending a trial, sample data in the new tenant, single sign-on sign-up, a captcha service.

## Open questions

1. Trial licences. Recommended: 5 Full, 5 Lite, 5 Guest, enough for a small team to try a real round.
2. Read only at the end of the trial. Recommended: straight away, since nothing was paid for; data is kept and a paid plan unlocks it.
3. Limits. Recommended: 3 an hour from one address and 50 a day in all, set in the platform's settings so they can change without a code change.
4. Terms of service on sign-up. Recommended: none until the product owner provides approved terms; the form adds a line linking to them once they exist.
