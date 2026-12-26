# 033. Plan

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1) |
| Spec | [spec.md](spec.md) |

## Constitution check

| Article | Complies | Notes |
|---|---|---|
| 1 Spec before code | Yes | This spec, research, plan and tasks |
| 2 Tenant isolation | Yes | Every table has forced row-level security and a cross-tenant test; the link names its tenant |
| 3 Server-side access | Yes | Checked when inviting and again when joining |
| 5 Activity log | Yes | FR-033-14 |

## Decision: one internal write, not a chain (amends ADR-002 rule 2)

Joining needs platform to make a person and an account while the person waits. The `joining` service may ask platform's internal function for **one** write per request, when all of these hold:

1. The write is complete by itself: platform saves everything or nothing.
2. It carries the invitation's id, and platform answers the same for a repeat, so a retry is safe.
3. Platform calls no other service while doing it.

The joining service marks the invitation accepted after platform answers. If that last step is lost, pressing Join again gets platform's same answer and finishes it. This is recorded in `specs/architecture-decisions.md` as ADR-007.

## Data (new schema `joining`)

- `invitations`: `id`, `tenant_id` (who invites), `kind` (`person`, `company`, `staff`), `email`, `first_name`, `last_name`, `details` (jsonb: role, licence and locations; or company name and trial days; or staff role), `message`, `invited_by`, `invited_by_name`, `state` (`to_confirm`, `waiting`, `accepted`, `withdrawn`), `confirmed_by`, `secret_hash`, `used_hash`, `new_tenant_id` (companies: the id the new tenant will have), `sent_at`, `opened_at`, `accepted_at`, `ends_at`, `reminded_at`. Expired is worked out from `ends_at`.
- `settings`: one row a tenant: `days`, `remind`, `domains`, `message`.
- `activity_log`, as in the other services. Rows are never deleted.
- Platform: `users.invitation_id`, unique, so a repeat finds the person it made.

## How it works

| Part | Where | What |
|---|---|---|
| Link | joining `links.py` | `/join#<tenant id>.<secret>`; the secret is 32 random bytes, stored as a keyed hash and found by that hash, so comparing times says nothing about it |
| Public API | joining `routes/public.py` | `POST /join/look` and `POST /join/accept`. No sign-in, a request limit per address, one answer for every unknown link |
| Company API | joining `routes/invitations.py` | Check, send, list, send again, copy, withdraw, settings. Access from the platform's grant (ADR-005) |
| Staff API | joining `routes/staff.py` | The same for companies and colleagues. Platform confirms the staff role and the second step on each request |
| Platform operations | platform `internal_app.py`, `joining.py` | `staff_invite` also says how many product owners there are, for FR-033-18. `may_invite` (reads: role, licence, locations, free licences, address in use, with the inviter's access), `staff_invite` (reads: staff role and limits), and the three writes `join_person`, `join_company`, `join_staff` |
| Account | platform `identity.py` | `create`: no email from Cognito, the chosen password set at once. An account that exists for the same organisation without a person, left by a failure, is taken up again (AC-033-13); any other is refused |
| Company | platform `sign_up.py` | Sign-up and `join_company` share the code that makes a company, with the trial's length passed in |
| Email | joining, `getaudits_shared.mail` | Sent after the invitation is saved. If sending fails the invitation stays, marked not sent, and can be sent again |
| Reminder | joining `sweeper_app.py` | Once a day, one reminder two days before the end, with a new link |
| Password | page, joining, platform | Rules come from one list in `getaudits_shared`, shown on the page and checked on the server, and match the user pool. Never logged, stored or put in an error |
| Invited the old way | platform `join_person` | The invitation names the person already there. Their account gets the chosen password; nothing else about them changes |
| Pages | `joining` remote | `JoinPage` for `/join`, outside sign-in like `/assignee`; Invitations, Invite people and settings in Setup; staff Invitations |
| Staff sign-in | host `/staff/sign-in`; platform `staff.py`, `second_step.py`, `sessions.py` | The password and code routes take `staff: true`: the caller must be staff, or the answer is the wrong password one. Staff routes refuse without a second step. Staff have two separate limits: 30 minutes without activity, and 12 hours in any case. Governance can make either shorter, never longer |

## Infrastructure

One API function, one migration function and one daily job for `joining`, as for the other services, a random key for the link hash, and permission for `joining` to call platform's internal function. Platform's function gains the two account calls in Q2. Applied through `cd/tf-dev.sh`; nothing is deleted.

## Order of release

1. Platform operations and the service, which nothing uses yet.
2. Infrastructure, then the pages.
3. The Users page's Invite button changes last. The old route stays for a release.

Staff sign-in is stricter from its first release: a member of staff without a second step is asked to set one up.

## Assumptions

| # | Assumption | Status |
|---|---|---|
| A1 | An invitation works for 7 days unless settings say otherwise | Decided |
| A2 | Staff may send 20 company invitations a day each, counted by the server | Decided |
| A3 | No new packages are needed | Decided |
| A4 | Company single sign-on comes later, so its button is left out | Deferred |
| A5 | GetAudits' own organisation on dev is named by the product owner | Pending |

## Risks

| Risk | What we do |
|---|---|
| Someone guesses links | 256 bits of randomness, a request limit, and one answer for all unknown links |
| Invitations used to send junk mail | Daily limits, the sender's name in the text, no links from the message, and "not for you" in the email |
| A forwarded email | The address is shown and cannot be changed; the inviter is told who joined |
| The only product owner loses their phone | The runbook's support steps (031) |
