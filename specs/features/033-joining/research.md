# 033. Research

| # | Question | Finding | Source |
|---|---|---|---|
| Q1 | How is a person invited today? | `POST /users/invite` writes the person, then makes the Cognito account, which emails a temporary password. A failure rolls the person back | `services/platform/.../routes/users.py`, `identity.py` |
| Q2 | Can an account be made without Cognito's own email? | Yes. `AdminCreateUser` with `MessageAction=SUPPRESS` sends nothing, and `AdminSetUserPassword` with `Permanent=true` sets the chosen password | Amazon Cognito API reference, `AdminCreateUser` and `AdminSetUserPassword`; to be proved on dev in T8 |
| Q3 | How can a page with no sign-in find an invitation under row-level security? | The link carries the tenant id and a secret. The lookup runs in that tenant's transaction, so no function reads across tenants. A tenant id is not a secret, and it gives nothing without the secret | `services/shared/.../db.py`, constitution article 2 |
| Q4 | May one service ask another to change data? | ADR-002 forbids chains while changing data, because a half finished chain leaves two services disagreeing. Joining cannot wait for a queue: the person is at the screen and must be signed in | `specs/architecture-decisions.md` |
| Q5 | How do services call each other today? | An internal function with named operations, reached only by the functions the infrastructure names | `services/shared/.../internal.py` |
| Q6 | How is a company made by a sign-up? | One transaction under the new tenant's id: tenant, defaults, Owner, first company, licences, then the account last | `services/platform/.../sign_up.py` |
| Q7 | How are staff recognised? | People of the tenant named in `GETAUDITS_STAFF_TENANT`; its Owner is the first product owner | `services/platform/.../staff.py` |
| Q8 | What does 031 already give? | The second step rule per organisation, the refusal until it is set up, idle and longest session limits, and one session list | `services/platform/.../second_step.py`, `sessions.py`, `context.py` |
| Q9 | Can a remote serve a page outside sign-in? | Yes: `/assignee` comes from the actions remote with no session and no host API | `web/host/src/remotes/AssigneeRoute.tsx` |
| Q10 | Can dev send to any address? | Yes, the email service has production access. Mail from a personal address may land in junk, so a domain of our own is still needed before customers | Checked on dev, 26-12-2026 |

A link in an email can be opened by a mail scanner before the person sees it. So opening never uses it up: only the Join button does, and it is a POST. The secret is in the part of the address after `#`, which browsers do not send to servers, so it stays out of access logs.
