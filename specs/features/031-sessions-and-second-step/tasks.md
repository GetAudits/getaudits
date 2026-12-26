# 031. Tasks

Board: epic #496, feature #718, stories #719 (US-031-01) and #720 (US-031-02), tasks below.

| # | Task | FR / AC | Files | Done when | Status |
|---|---|---|---|---|---|
| T1 | Sessions on the server (#721) | FR-031-01, 04, 05, 06, 14; AC-031-01 to 03, 06, 08 | shared `auth.py`; platform migration, `context.py`, `routes/sessions.py`, `routes/sign_in.py` | An ended session is refused on the platform and at renewal, the cross-tenant test passes, and the renewal check on dev is recorded | done |
| T2 | Session screens (#722) | FR-031-02, 03, 05, 06 | host My account; `configuration` | Two browsers in a test: one ends the other | done |
| T3 | The second step on the server (#723) | FR-031-07 to 14; AC-031-04 to 07 | platform `identity.py`, `routes/second_step.py`, `routes/sign_in.py`; Terraform | No token without the code; the rule and the reset hold for every role | done |
| T4 | Second step screens (#724) | FR-031-07 to 13 | host sign-in and My account; `configuration` Governance and Users | Set up, sign in with a code, be made to set up, and be reset, in browser tests at phone and desktop width | done |
| T5 | Runbook (#725) | Open question 2 | `docs/runbook.md` | The steps for an only Owner's lost phone are written | done |

## Implementation log

- 26-12-2026: spec, research, plan and tasks written together (constitution amendment 1).
- T1: ending a session needs no call to Cognito when it happens. The platform's own list refuses it, and the refresh token is revoked when its browser next tries to renew. Signing out also marks the session, when the page sends its token.
- T1: an Owner can end sessions after the plan has run out, when other governance changes are closed.
- T3: administrators are the Owner and everyone with a Full licence, because only that licence can change settings and other people's access.
- T3: turning a second step off takes the password as well as a code. The sign-in service documents checking a code at sign-in, and not for a person already signed in; the password also makes it stronger.
- T3: a mobile code is refused for anyone with their own second step too, or it could be walked around. Email and password sign-in cannot be switched off while the rule is on or someone uses a second step, so nobody is locked out.
- T3: `user_sessions.second_step` is not needed: setting up ends the sessions that began without a code.
- T3: the country stays empty on dev (plan, Country).
- T1 to T3, checked on dev with a test account that belongs to no organisation, since disabled: `origin_jti` stays the same over renewals, a new sign-in has its own, and Cognito asks for the authenticator code and stops asking after a reset. The pool setting and the role change are applied on dev.
- T5: an operator event of the platform migration function clears the record and logs who checked the person.
