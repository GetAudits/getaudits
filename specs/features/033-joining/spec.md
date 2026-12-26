# 033. Joining by invitation

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1); open questions take the recommended option |
| Phase | 10 |
| Depends on | 001 (tenants), 002 (people, roles, licences), 021 (trial sign-up), 022 (plans), 026 (request limits), 027 (staff), 031 (second step) |
| Business spec | Product owner, 26-12-2026: new screens for invitations, built as their own web module and service; the product owner, staff and sign-up users can all invite; sign-in managed properly for the product owner and staff. Wireframes `invite-*`, `invitations`, `staff-invit*`, `staff-sign-in` |
| Rules used | Constitution articles 2, 3 and 5; ADR-001, ADR-002, ADR-005 |
| Remote / service | `joining` (new), `joining` service (new); platform service; host |

## Why

Today an invited person gets a plain email with a temporary password, which they copy, then replace. The account exists before they agree, nobody can see how far they have got, and a wrong address leaves a stray account. Staff cannot invite a company at all: it has to sign itself up. The staff pages, which show every customer, are reached by the same sign-in as a customer's.

## Who invites whom

| Who invites | Whom | What the person gets | Limits |
|---|---|---|---|
| Product owner (GetAudits) | Colleagues, in any staff role | The staff pages, after a second step | Another product owner needs a second product owner to confirm, once there are two |
| Product owner (GetAudits) | Companies | A new company, with them as its Owner | A trial of 1 to 60 days |
| Staff: support, support lead | Companies | A new company, with them as its Owner | A 14 day trial; 20 invitations a day each |
| Sign-up user: Owner of a trial or paid company | Their team, in any role but Owner | Their company only | Free licences |
| Administrator who may create users | Their team, up to their own access | Their company only | Free licences |

## What

- **FR-033-01:** An invitation is an email with one button. The link works once, until its end date (7 days unless changed: 3, 7, 14 or 30), and only for the address it was sent to.
- **FR-033-02:** No account, person, company or licence use exists until the person accepts. Waiting invitations count against free licences when a new one is sent.
- **FR-033-03:** The page behind the link shows who invited them, to what, in which role and where. They check their name, choose a password and accept the terms. Someone who may not join sees why and what to do: expired, withdrawn, already used, signed in as someone else, no free licence, or not recognised.
- **FR-033-04:** After accepting they are signed in. When their organisation asks for a second step, they set it up before anything else. Then a short welcome page leads to their first work.
- **FR-033-05:** Invite people takes one or many addresses, or a CSV file of up to 200, with a role, licence and locations. Each address is checked before anything is sent, with a reason for any that cannot be invited.
- **FR-033-06:** Invitations lists each one with who asked, how far it has got (sent, opened, joined) and when it ends. A waiting one can be sent again, copied as a link, or withdrawn. Sending again makes a new link and ends the old one.
- **FR-033-07:** Nobody can give more access than they have. The role, licence and locations are checked by the same rules as when a person is edited, both when inviting and when they join.
- **FR-033-08:** Straight after signing up, an Owner is offered to invite their team, and can skip it.
- **FR-033-09:** Settings hold how long invitations work, whether people are reminded once two days before the end, which email domains may be invited, and the usual message.
- **FR-033-10:** Staff with the right role invite a company with its name, its Owner and the length of the trial. The company is made when the Owner accepts, and the trial starts then.
- **FR-033-11:** The product owner invites colleagues in a staff role. The staff pages open to them only after a second step.
- **FR-033-12:** Staff have their own sign-in page. Every staff sign-in needs a second step, whatever GetAudits' own organisation has chosen in Governance. Staff are signed out after 30 minutes without activity and after 12 hours in any case.
- **FR-033-13:** The staff sign-in page gives the same answer for a wrong password and for someone who is not staff.
- **FR-033-14:** Every invitation sent, sent again, withdrawn, opened and accepted is logged. Staff actions are also in the staff log.
- **FR-033-15:** All pages work at phone width, by keyboard and in dark mode.
- **FR-033-16:** Every invited person, whoever invited them, chooses their own password on the page behind the link. The rules show while they type and tick off as each is met, they can show or hide what they typed, and the server checks the same rules. No temporary password is ever sent.
- **FR-033-18:** When GetAudits already has two or more product owners, an invitation for another one waits until a product owner other than the sender confirms it. Nothing is sent before that.
- **FR-033-17:** Someone invited the old way who has not signed in yet can be sent a link too. It lets them choose a password, and their temporary one stops working.

## Acceptance criteria

- AC-033-01: Given a waiting invitation, then no person, account or company exists for it.
- AC-033-02: Given an accepted link, when it is opened again, then it says the person has already joined, and nothing changes.
- AC-033-03: Given a double click on Join, then one account is made.
- AC-033-04: Given a changed, cut or unknown link, then the answer is "not recognised", the same for all three.
- AC-033-05: Given an invitation sent again, then the first link no longer works.
- AC-033-06: Given an administrator without the right to give a role, when they invite someone to it, then it is refused on the server.
- AC-033-07: Given an inviter who has lost their access since, when the person accepts, then it is refused and the inviter's organisation can invite again.
- AC-033-08: Given one free licence and two waiting invitations sent earlier, when both accept, then the second is told there is no free licence, and can try again.
- AC-033-09: Given a person in tenant A, then no invitation of tenant B can be read, sent again or withdrawn.
- AC-033-10: Given a member of support, when they invite a colleague, or a company with a 30 day trial, then it is refused on the server.
- AC-033-11: Given a member of staff without a second step, then every staff route answers `second_step_needed`, whatever Governance says.
- AC-033-12: Given the database copied by someone else, then no invitation can be accepted with what is in it: only a keyed hash of each secret is stored.
- AC-033-13: Given a failure after the sign-in account is made, when the person presses Join again, then they join.
- AC-033-14: Given more than 10 tries a minute from one address on the public routes, then the rest are refused for a while.
- AC-033-15: Given a password that breaks a rule, when it is sent past the page straight to the server, then it is refused, with the rule named, and the link still works.
- AC-033-16: Given a person invited the old way, when they join by link, then their role, licence and locations are as they were, and no second person is made.
- AC-033-17: Given two product owners, when one invites a third, then no email is sent until the other confirms, and the sender cannot confirm it themselves.

## Out of scope

Company single sign-on (drawn in the wireframes, a later feature), invitations by text message, approval of an administrator's invitation by a second person, and inviting people outside GetAudits to a single action (006 has it).

## Open questions

1. Should the old way of inviting stay? Recommended: the Users page's Invite button opens the new page. The old route stays for a release so an older open tab still works.
2. Should an invitation hold a licence? Recommended: no. Waiting ones are counted when a new one is sent, but a licence is used only on joining, so an unanswered invitation costs nothing.
3. May staff offer an agreed paid plan in the invitation? Recommended: not yet. They invite with a trial, and the product owner sets the plan on the customer's page (027).
4. Who is the first product owner? Recommended: the Owner of the organisation named as GetAudits' own, as in 027. Naming it is the product owner's choice, made in the infrastructure settings and never in this repository.
