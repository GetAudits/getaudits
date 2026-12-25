# 031. Tasks

Board: epic #496, feature #718, stories #719 (US-031-01) and #720 (US-031-02), tasks below.

| # | Task | FR / AC | Files | Done when | Status |
|---|---|---|---|---|---|
| T1 | Sessions on the server (#721) | FR-031-01, 04, 05, 06, 14; AC-031-01 to 03, 06, 08 | shared `auth.py`; platform migration, `context.py`, `routes/sessions.py`, `routes/sign_in.py` | An ended session is refused on the platform and at renewal, the cross-tenant test passes, and the renewal check on dev is recorded | todo |
| T2 | Session screens (#722) | FR-031-02, 03, 05, 06 | host My account; `configuration` | Two browsers in a test: one ends the other | todo |
| T3 | The second step on the server (#723) | FR-031-07 to 14; AC-031-04 to 07 | platform `identity.py`, `routes/second_step.py`, `routes/sign_in.py`; Terraform | No token without the code; the rule and the reset hold for every role | todo |
| T4 | Second step screens (#724) | FR-031-07 to 13 | host sign-in and My account; `configuration` Governance and Users | Set up, sign in with a code, be made to set up, and be reset, in browser tests at phone and desktop width | todo |
| T5 | Runbook (#725) | Open question 2 | `docs/runbook.md` | The steps for an only Owner's lost phone are written | todo |

## Implementation log

- 26-12-2026: spec, research, plan and tasks written together (constitution amendment 1).
- T1: ending a session needs no call to Cognito when it happens. The platform's own list refuses it, and the refresh token is revoked when its browser next tries to renew. Signing out also marks the session, when the page sends its token.
- T1: an Owner can end sessions after the plan has run out, when other governance changes are closed.
