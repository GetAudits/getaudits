# 031. Plan

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1) |
| Spec | [spec.md](spec.md) |

## Constitution check

| Article | Complies | Notes |
|---|---|---|
| 1 Spec before code | Yes | This spec, research, plan and tasks |
| 2 Tenant isolation | Yes | `user_sessions` has forced row-level security and a cross-tenant test |
| 3 Server-side access | Yes | The platform refuses ended sessions and a missing second step; screens only explain |
| 5 Activity log | Yes | FR-031-14 |
| 10 Personal data | Yes | A plain device name and a country, never the network address or the browser's full description |

## Data (platform schema)

- `user_sessions`: `id`, `tenant_id`, `user_id`, `origin_jti` (unique in a tenant), `device`, `country`, `started_at`, `last_seen_at`, `ended_at`, `ended_by`, `end_reason`. Rows are ended, never deleted.
- `users.second_step_at`: when the person's second step was set up, empty when off.
- Setting a second step up ends the person's other sessions, so a session never needs a mark for it.
- `governance_settings`: `second_step_rule` (`nobody`, `admins`, `everyone`; default `nobody`) and `session_max_hours` (0, 12, 24, 168; default 0). Saved with the sign-in settings, so Reset to defaults leaves them alone.

## How it works

| Part | Where | What |
|---|---|---|
| Claims | `services/shared` `auth.py` | `origin_jti`, optional. A token without it (tests and the local issuer only) adds no session row and skips the check |
| Check | platform `context.py` | One statement finds or adds the session, refuses an ended or too old one, and moves `last_seen_at` at most every 5 minutes. Then the second step rule |
| Renewal | platform `routes/sign_in.py` | An ended session's cookie is refused, revoked at Cognito and removed |
| Sessions API | platform `routes/sessions.py` | Own: list, end one, end others. Setup: list, end one, end all of a person |
| Second step API | platform `routes/second_step.py`, `sign_in.py` | Begin, confirm, turn off, reset; the code at sign-in as a second call with Cognito's session |
| Identity | platform `identity.py` | The five Cognito calls, and the same in `FakeIdentity` so tests and the local product cover them |
| Pool | `deploy/terraform/dev/identity.tf`, `services.tf` | Second step `OPTIONAL` with authenticator codes; the platform's role gains two admin calls. An update in place |
| Country | Deferred | Shown when a viewer country header arrives. CloudFront cannot add it alongside "all headers except Host", which the API needs, so it stays empty for now |
| Screens | host sign-in and My account; `configuration` Who is signed in, Governance | From the wireframes, on web and phone |

A session is added on its first request, so people already signed in when this ships stay signed in and appear in the list.

Packages: `qrcode-generator` 2.0.4 in the host, loaded only by the set-up dialog.

## Order of release

Database and platform first. The pool setting is applied through `cd/tf-dev.sh` before the set-up screen can work; until then beginning a set-up answers that it is not available, and nothing else changes.

## Assumptions

| Assumption | Status |
|---|---|
| `origin_jti` is the same after a renewal | Decided: checked on dev on 26-12-2026. The id stays the same over two renewals and with an authenticator code, and a new sign-in gets a new one |
| 5 minutes is soon enough for the other services | Decided, open for review |
| Mobile code sign-in is refused where the rule covers the person | Decided, open for review |
