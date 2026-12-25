# 026. Protect the services from bots, copies of the site and harmful files

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1); open questions take the recommended option and are listed at the end for the product owner's later review |
| Phase | 9 |
| Depends on | 001 (tokens, tenant isolation), 009 (sign-in), 012 (site), 021 (sign-up limits), 022 (billing webhook) |
| Business spec | Product owner, 25-12-2026: protect the APIs, the database and the site from bots and malware; a downloaded copy of the site's JavaScript must not get data; GetAudits works only through a browser; built in our own code, not a paid AWS security service |
| Rules used | Constitution articles 2, 3 and 5 |
| Remote / service | All services, `services/shared`, `deploy/terraform`. No screen changes |

## Why

Each service has its own public address, so a caller can go around the site. Nothing counts wrong passwords per visitor, and an uploaded file is judged only by its first bytes.

## What

- **FR-026-01:** A service answers only requests that came through the site's front door. A call to a service's own address is refused (403 `not_from_site`). The health check stays open.
- **FR-026-02:** A service answers only requests a page of the site sent. A copy of the JavaScript run from another address or from a file opens, but its calls are refused. A request that no browser page sent is refused.
- **FR-026-03:** Three kinds of address are used from outside the site and skip FR-026-02 only: the payment provider's webhook, which is signed; report links sent by email, which are signed and stop working after 7 days; and the public key list. The public API of 010 is a different front door with its own keys and is not affected.
- **FR-026-04:** One address may send 600 requests a minute to each running copy of a service. More are answered 429 with the time to wait.
- **FR-026-05:** Each service's gateway turns away more than 100 requests a second in total (bursts of 200), so a flood cannot use up the database's connections.
- **FR-026-06:** Wrong passwords and wrong codes are counted in the database for 15 minutes: 20 per account for passwords, 20 per account for codes, 60 per address. Over the limit, sign-in answers 429 and says to wait. Cognito's own lockout stays.
- **FR-026-07:** The database keeps scrambled values of the account and address, never the values themselves.
- **FR-026-08:** The visitor's address is the one CloudFront saw, written over anything the caller sent.
- **FR-026-09:** Uploaded evidence, attachments, logos, template requests, signatures and Copilot documents are opened and checked when the upload finishes. PDFs with scripts, launch commands or embedded files, Office files with macros, embedded programs or outside templates, archives that expand too far, and pictures with an archive hidden behind them are refused and removed from storage (`unsafe_file`).
- **FR-026-10:** The site tells the browser to run only its own scripts and to send forms only to itself.
- **FR-026-11:** Each rule is a setting, so a local run and the first deploy of a stage work without it.

## What this does not do

- A program can send any header it likes, so one that goes through the site and imitates a browser gets past FR-026-02. It still needs a signed token, and the server still checks what that person may do. Those two controls protect the data; this feature removes the easy routes.
- Nobody can stop a person reading JavaScript their own browser downloaded. It holds no secrets.
- FR-026-04 is counted per running copy, so it is a brake and not an exact limit.
- FR-026-09 looks for things that make a file dangerous. It is not a virus scanner and does not know every harmful file.
- Pictures attached to checklist questions are checked by their first bytes only.

## Acceptance criteria

- AC-026-01: Given a service's own address, when it is called with a valid token, then the answer is 403 `not_from_site` and no route runs.
- AC-026-02: Given a page on another address that runs the site's code, when it calls an API, then the answer is 403.
- AC-026-03: Given the site in a browser, then sign-in, sign-up, audits, uploads and Copilot work as before.
- AC-026-04: Given a signed payment webhook through the site's address, then it is accepted.
- AC-026-05: Given 20 wrong passwords for one account, then the next attempt is 429, even with the right password, until 15 minutes have passed.
- AC-026-06: Given a caller that changes `X-Forwarded-For` on every request, then its requests are still counted as one address.
- AC-026-07: Given a PDF with a script or a Word file with a macro, when the upload finishes, then it is refused and the stored file is gone.

## Out of scope

Paid AWS services (WAF, GuardDuty). Distributed floods large enough to need them.

## Open questions

1. Should sign-in also show a puzzle to suspected bots? Recommended: no, the limits come first; a puzzle needs an outside service and is hard for some people to use.
2. Is 600 requests a minute right for an office behind one address? Recommended: yes to start, and raise it if real customers reach it.
