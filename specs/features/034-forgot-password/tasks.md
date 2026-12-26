# 034. Tasks

Board: epic #496, feature #762, story #763 (US-034-01), tasks below.

| # | Task | FR / AC | Files | Done when | Status |
|---|---|---|---|---|---|
| T1 | Reset links in the platform service (#764) | FR-034-02, 03, 05 to 10; AC-034-01 to 07, 09 to 12 | platform migration 0028, `password_reset.py`, `routes/password_reset.py`, `sessions.py`, `sign_in_limits.py` | Each acceptance criterion has a test, with the cross-tenant test | to do |
| T2 | The two pages (#765) | FR-034-01, 04, 05, 11; AC-034-08 | host `shell/passwordReset.tsx`, `shell/signIn.tsx`, `App.tsx` | Component tests pass, accessibility checks included | to do |
| T3 | Browser test, runbook and handbook (#766) | all | `web/e2e`, `docs/runbook.md`, handbook | A person resets their password in a browser and on dev, and the manual says how | to do |

## Implementation log

- 26-12-2026, T1: the person's row is held before their links are marked used, so two of their links used at the same moment cannot block each other.
- 26-12-2026, T1: the platform's API schema gained three routes, so the ten remotes with a generated platform client were regenerated and raise their version. Their own code did not change.
- 26-12-2026, T2: both pages also open for someone who is signed in, because My account asks for the old password they may have forgotten.
