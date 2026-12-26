# 034. Forgot password

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1); open questions take the recommended option |
| Phase | 10 |
| Depends on | 013 (own sign-in page), 026 (request limits), 031 (sessions, second step), 033 (password rules, links in emails) |
| Business spec | Product owner, 26-12-2026: people who forget their password can get back in by themselves. Wireframes `forgot-password`, `set-password` |
| Rules used | Constitution articles 2, 3, 5 and 10 |
| Remote / service | host; platform service |

## Why

Someone who forgets their password cannot get back in. Messages in the app tell them to reset it on the sign-in page, but that page has no way to do it, and support has no tool for it either.

## What

- **FR-034-01:** Every page that asks for an email and password has a "Forgot your password?" link, the staff sign-in page included.
- **FR-034-02:** The person enters their email. The answer is always the same: if the address has an account, a link is on its way. It never says whether the address has one.
- **FR-034-03:** The link works once, for one hour. When a person has asked more than once, each unused link works until one of them is used; then all of them stop.
- **FR-034-04:** The page behind the link shows which address it is for and the password rules, which tick off while the person types. They can show or hide what they typed. The server checks the same rules.
- **FR-034-05:** After choosing the password they are signed in. Someone with a second step still needs their code, and their organisation's sign-in rules still apply.
- **FR-034-06:** Setting the password ends every session the person had, on every device, and starts the password's expiry clock again.
- **FR-034-07:** The person gets an email that their password was changed, with what to do if it was not them.
- **FR-034-08:** A person is sent at most 3 links an hour. One network address may make 20 requests in 15 minutes.
- **FR-034-09:** Setting a password this way is in the organisation's activity log. The link and the password are in no log.
- **FR-034-10:** An archived person gets no email and cannot use a link sent earlier.
- **FR-034-11:** The pages work at phone width, by keyboard and in dark mode.

## Acceptance criteria

- AC-034-01: Given an address with an account and one without, when each asks for a link, then status and body are the same, and only the first gets an email.
- AC-034-02: Given a used link, when it is opened or sent again, then it is refused and the password stays as it was.
- AC-034-03: Given a link older than one hour, then it is refused.
- AC-034-04: Given a changed, cut or unknown link, then the answer is the same as for a used or old one.
- AC-034-05: Given two unused links, when one is used, then the other no longer works.
- AC-034-06: Given a password that breaks a rule, when it is sent straight to the server, then it is refused with the rule named, and the link still works.
- AC-034-07: Given a person signed in on a phone, when they set a new password elsewhere, then the phone's next request is refused, also when that sign-in had made no request before.
- AC-034-08: Given a person with a second step, when they set a new password, then they are asked for their code before they are signed in.
- AC-034-09: Given a fourth request in an hour for one person, then no email is sent and the answer is the same.
- AC-034-10: Given the database copied by someone else, then no link can be made from what is in it: only a keyed hash is stored.
- AC-034-11: Given a person in tenant A, then no row about their links can be read or changed from tenant B.
- AC-034-12: Given a failure to send the email, then the answer is the same, and the failure is logged without the address or the link.

## Out of scope

Resetting a second step (031 has it), a reset started by an administrator or by support, and changing the email address of an account.

## Open questions

1. A code to type, as the wireframe draws, or a link? Recommended: a link, as in invitations (033). It cannot be guessed, there is nothing to copy, and people already know it.
2. How long should a link work? Recommended: one hour.
3. Should a mail scanner that opens links use them up? Recommended: no. Opening changes nothing; only setting the password uses the link.
