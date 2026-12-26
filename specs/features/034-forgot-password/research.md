# 034. Research

| # | Question | Finding | Source |
|---|---|---|---|
| Q1 | Can the platform set a password without the old one? | Yes. `set_password` calls `AdminSetUserPassword` with `Permanent=true` and is used when people join. The API function already has the permission | `services/platform/.../identity.py`; `deploy/terraform/dev/services.tf` |
| Q2 | How is a person found before anyone is signed in? | `account_tenant` reads the organisation from the sign-in account; the rest runs in that tenant's transaction. No function has to read across tenants | `identity.py`, `joining.py` |
| Q3 | Can the platform send email? | Yes. `app.state.mail` is set up for help and billing, with the sender and the site's address | `app.py`, `services.tf` |
| Q4 | Why not the sign-in provider's own reset? | It sends its own email from its own sender, does not tell the platform, so sessions and the expiry clock would stay as they were, and it needs a verified address flow of its own | `docs/runbook.md` (hosted page note), 009 |
| Q5 | Which key hashes the link? | `GETAUDITS_SIGN_UP_HASH_KEY`, already used for keyed hashes in sign-up and the request limits. A prefix keeps the uses apart | `sign_up.py`, `sign_in_limits.py` |
| Q6 | Does ending sessions cover every sign-in? | Only those that made a request, because a session is added by its first request. A sign-in that has made none must be compared by time: `auth_time` in its access token against the reset | `sessions.py` |
| Q7 | Do module services need a change? | No. They act only on access grants from the platform, which refuses an ended session | `sessions.py`, ADR-005 |
| Q8 | Where may the secret be in the address? | After `#`. Browsers do not send that part, so no server log or `Referer` holds it | 033 research |
| Q9 | How long does the answer take for a known address? | Longer, because an email is sent. The time would tell who has an account, so every answer takes at least a fixed time | `routes/sign_in.py`; plan |

To be proved on dev: that a person whose account the provider marked as needing a reset can sign in after `AdminSetUserPassword`.
