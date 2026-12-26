# 031. Who is signed in, and a second step at sign-in

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1); open questions take the recommended option |
| Phase | 10 |
| Depends on | 009 (sign-in and governance), 013 (email and password), 026 (limits), 027 (Help and staff) |
| Business spec | Product owner, 25-12-2026: what a large organisation needs. Wireframes `sessions` and `security-rules` |
| Rules used | Constitution articles 2, 3, 5 and 10 |
| Remote / service | Host, `configuration`, platform service |

This describes a design. It is not a statement that GetAudits meets any security standard.

## Why

When a phone is lost, nobody can end its session: archiving the person is the only way, and it locks them out everywhere. A password alone also protects Owners and administrators, who can change everyone's access.

## What

### Who is signed in

- **FR-031-01:** Each sign-in is a session with the person, device, country when known, start and last activity. The device is a plain name such as "Safari on iPhone". The network address is not kept.
- **FR-031-02:** My account lists a person's own sessions, marks this one, and lets them end any other or all others.
- **FR-031-03:** Setup has "Who is signed in" for people who may change governance: search, filter by status, end one session, or end all of one person's.
- **FR-031-04:** An administrator cannot end an Owner's session; an Owner can.
- **FR-031-05:** An ended session gets no new tokens and no new access. The platform refuses it at once. Other services stop when the access they were last given runs out, 5 minutes at most. The screen says so.
- **FR-031-06:** The Owner can set how often people must sign in again whatever their activity: never (today's behaviour, until the 30 day limit), 12 hours, 1 day or 7 days.

### A second step

- **FR-031-07:** Anyone who signs in with a password can add a second step: a six digit code from an authenticator app, set up by scanning a picture or typing a key. It starts only after a right code.
- **FR-031-08:** With it on, a right password asks for the code. Wrong codes count towards the limits of 026.
- **FR-031-09:** The Owner chooses who needs it: nobody, Owners and administrators, or everyone. A person who needs it and has not set it up can do nothing else until they have. The server enforces this.
- **FR-031-10:** An Owner must have their own second step on before requiring it of others.
- **FR-031-11:** Where the rule covers a person, or they have a second step of their own, signing in by mobile code alone is not enough: they are told to use their email and password.
- **FR-031-12:** A person can turn theirs off with their password and a code, unless the rule covers them.
- **FR-031-13:** When someone loses their phone, a person who may edit users resets their second step. It ends all their sessions and emails them. Only an Owner can reset an Owner; nobody resets their own.
- **FR-031-14:** Every end, setting, set-up, removal and reset is in the activity log. Codes, keys and tokens never are.

## Acceptance criteria

- AC-031-01: Given two signed-in browsers, when one ends the other's session, then the other's next request to the platform is refused and it shows the sign-in page.
- AC-031-02: Given an ended session, when its token is used on the platform or its cookie is used to renew, then both are 401 and no access grant is issued.
- AC-031-03: Given a person in tenant A, then no session of tenant B can be read or ended.
- AC-031-04: Given a second step, when the password is right, then no token is given until the code is right.
- AC-031-05: Given the rule covers a person without a second step, then every platform route except their own details, set-up and sign-out answers 403 `second_step_needed`.
- AC-031-06: Given an administrator, when they end an Owner's session or reset an Owner's second step, then it is refused.
- AC-031-07: Given an Owner without a second step, when they require it of others, then it is refused with the reason.
- AC-031-08: Given a session older than the limit of FR-031-06, then it must sign in again.

## Out of scope

Single sign-on, creating people from a company directory, office network rules, data keeping rules: each is its own feature. Codes by SMS or email. Passkeys.

## Open questions

1. Should a known device skip the code? Recommended: no, ask at each sign-in to start.
2. What if an organisation's only Owner loses their phone? Recommended: GetAudits support resets it by a runbook step after checking who they are; organisations are advised to have two Owners.
3. Should an ended session stop within seconds everywhere? Recommended: no. That needs a lookup on every request in every service; 5 minutes is the most it can take.
