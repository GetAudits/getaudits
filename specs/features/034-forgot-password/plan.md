# 034. Plan

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1) |
| Spec | [spec.md](spec.md) |

## Constitution check

| Article | Complies | Notes |
|---|---|---|
| 1 Spec before code | Yes | This spec, research, plan and tasks |
| 2 Tenant isolation | Yes | The new table has forced row-level security and a cross-tenant test |
| 3 Server-side access | Yes | Rules, limits and the link are checked on the server |
| 4 Nothing deleted | Yes | Links are marked used, never deleted |
| 5 Activity log | Yes | FR-034-09 |
| 10 Privacy | Yes | No network address, link or password is stored or logged |

## Data (platform migration 0028)

- `password_resets`: `id`, `tenant_id`, `user_id`, `secret_hash` (unique), `requested_at`, `ends_at`, `used_at`.
- `sign_in_failures.kind` may also be `reset`.

## How it works

| Part | Where | What |
|---|---|---|
| Ask | `POST /sign-in/reset` | Counts the request against the address, then answers 202. The account's organisation is found, the person must not be archived, and at most 3 links an hour are made. The row is saved before the email is sent. The answer takes at least 1.5 seconds, whether or not there is an account |
| Look | `POST /sign-in/reset/look` | The address the link is for and the password rules. A person archived since the link was sent is refused, here and in Set |
| Set | `POST /sign-in/reset/set` | One transaction holds the person's row: mark every unused link used, end the sessions, restart the expiry clock, write the log, and last set the password at the sign-in service. If that fails, nothing is saved and the link still works. Afterwards the person is emailed that their password was changed (FR-034-07) |
| Link | `password_reset.py` | `<site>/reset-password#<tenant id>.<secret>`, with 32 random bytes and a keyed hash, as in 033 |
| Quiet sign-ins | `sessions.py` | A first request whose sign-in is older than the person's last reset is refused (Q6), with 5 seconds allowed for clocks |
| Pages | host `shell/passwordReset.tsx`, loaded on demand | `/forgot-password` and `/reset-password`, in the sign-in frame. After setting, the host signs in with the address and new password through the usual form, so the second step and every rule apply. The password stays in memory only |

Every link that cannot be used gets one answer, 404 `reset_link_over`, and counts against the address.

## Infrastructure

None. The function has the permission, the sender, the key and the site's address already.

## Assumptions

| # | Assumption | Status |
|---|---|---|
| A1 | A link works for one hour | Decided |
| A2 | 3 links an hour for a person | Decided |
| A3 | No new packages are needed | Decided |

## Risks

| Risk | What we do |
|---|---|
| Finding out who has an account | One answer and one least time for all; the email is the only difference |
| Filling someone's mailbox | 3 links an hour for a person, 20 requests in 15 minutes for an address |
| Someone else has the mailbox | The second step is still needed; the "password changed" email says what to do |
| Email lands in junk | The page says to look there; a sending domain of our own is still needed before customers (033, Q10) |
