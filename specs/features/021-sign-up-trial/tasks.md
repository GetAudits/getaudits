# 021. Tasks

RPI phase 2 output. Follow in order; every task test first. Each module a task touches raises its patch version (012).

Board: epic #496, feature #607, stories #608 (US-021-01) and #609 (US-021-02), tasks below.

| # | Task | FR / AC | Files | Done when | Status |
|---|---|---|---|---|---|
| T1 | Trial tenant: migration, `start_trial`, sign-up route, trial read only and notices, tests (#610) | FR-021-02 to 07; AC-021-01 to 04, 06 | migration 0020, `sign_up.py`, `routes/sign_up.py`, `provision.py`, `billing.py`, `settings.py`, tests | Platform tests for sign-up, limits, used email, trial end and notices pass; full platform suite passes | done |
| T2 | Sign-up page and the sign-in link (#611) | FR-021-01, 04, 08; AC-021-05 | `web/host/src/shell/SignUpPage.tsx`, `signIn.tsx`, routes, tests | Host tests for the form, errors and success state pass; budget holds | done |
| T3 | e2e, visual shots and docs (#612) | AC-021-01, 05 | `web/e2e/tests/sign-up.spec.ts`, `visual.spec.ts`, README, screen coverage | Sign-up end to end on the local stack; shots at 390 and 1280 in both themes | done |

## Implementation log

- 23-12-2026: spec, research, plan and tasks written together (constitution amendment 1). The product owner first asked for a 7 day trial, then "make it 2 weeks": the trial is 14 days.
- 23-12-2026, T1 (#610): migration 0020 adds the `trial` plan source, `sign_up_attempts` (a tenant table with forced row-level security, holding SHA-256 hashes of the email and the address, not the values) and two functions. The plan had one definer function; a definer still meets forced row-level security, so it could not count other tenants' attempts or find a free company code. So `sign_up_check` (owned by a new role `platform_sign_up` that may read only the hashes, their times and tenant codes) says whether the limits refuse and which code is free, and `start_trial` (owned by `platform_owner`) creates the tenant the transaction names, seeds it and starts the trial. A transaction lock keeps the limits exact under concurrent sign-ups. Provisioning's Owner and first company steps are synchronous, so sign-up has async copies in `sign_up.py` instead of sharing them. A failed invite answers 503 `sign_up_unavailable` and keeps nothing. Product owner, while it was built: "after 14 days trail ends can we have banner showing trail ends": the header notice already says so to everyone (FR-021-06), tested in `test_sign_up_021.py`. Plan Parts updated. Platform 652 tests pass.
- 23-12-2026, T2 (#611): `web/host/src/shell/SignUpPage.tsx` at `/sign-up`, its own lazy chunk, in the sign-in frame. The frame gains a `title` and a `foot` line, used for "New to GetAudits? Start a 14-day free trial" on sign-in and "Already have an account? Sign in" on sign-up. After sign-up the card says to check the email and shows the company's sign-in address with a "Go to sign in" link. The hidden field sits off screen and out of the tab order. Tests: `web/host/tests/signUp021.test.tsx` (5, axe clean before and after sign-up); host 123 tests pass; host first load 183.8 of 184 KB.
- 25-12-2026, T3 (#612): sign-up end to end in `web/e2e/tests/sign-up.spec.ts`, and shots of the page at 390 and 1280 in both themes in `visual.spec.ts`. The branch was brought onto the six-area design (023) and the stay-signed-in fix (#650), so the sign-up migration is 0020 after the session limit's 0019. The hidden field is now clipped in place instead of sitting off screen, which had made the page wider than a phone.
