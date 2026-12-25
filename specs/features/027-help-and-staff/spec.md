# 027. Help for customers, and the staff pages

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1); open questions take the recommended option and are listed at the end for the product owner's later review |
| Phase | 9 |
| Depends on | 001 (tenant isolation), 009 (people, billing), 021 (trial), 022 (plans), 025 (home page) |
| Business spec | Product owner, 25-12-2026: a view for the product owner and a support role for the product |
| Rules used | Constitution articles 2, 3, 4 and 5 |
| Remote / service | New remote `support`, service `platform`, host menu and banner |

## Why

A customer who is stuck has nowhere in GetAudits to ask. GetAudits' own people have no screen that shows who the customers are, whose trial is ending or who cannot sign in, so each of those needs a developer.

## What

For customers:

- **FR-027-01:** Everyone who signs in can open Help and ask: what it is about, a few words and a longer text. The page they came from is sent too, and the form says so.
- **FR-027-02:** A request is a conversation. The person reads the answers there and by email, replies, and says when it is solved. A reply opens a closed request again.
- **FR-027-03:** People see their own requests. The Owner sees all of the organisation's.
- **FR-027-04:** An answer shows the first name of the person who wrote it. Notes between staff never reach the customer.

For GetAudits staff:

- **FR-027-05:** Staff are people of GetAudits' own organisation, named by a setting. For everyone else the staff pages and their API do not exist (404). With the setting empty there are no staff.
- **FR-027-06:** Three roles. Support reads the pages and answers. Support lead also writes announcements. Product owner also changes plans and trials, and manages the team. The Owner of GetAudits' organisation is the first product owner, and at least one always remains.
- **FR-027-07:** Everything staff change is written to a staff log nobody can edit. A change to a customer is also in that customer's own activity log, under "GetAudits support".
- **FR-027-08:** Overview shows what needs a decision: overdue payments, ending trials and unanswered requests. Customers lists every organisation with its plan, licences, last use and health.
- **FR-027-09:** The product owner can lengthen a trial, or set a plan by hand for a customer who pays by invoice. Both need a reason.
- **FR-027-10:** Support can find a person by their whole email address, see why they cannot sign in, and send the invite again. There is no way to browse a customer's people.
- **FR-027-11:** The inbox puts urgent requests first, then unanswered ones. Staff take a request, answer, add a note, mark it urgent and close it.
- **FR-027-12:** An announcement shows at the top of the app between two dates, to everyone, to Owners or to trials. Each person can close it.
- **FR-027-13:** Staff see plans, counts and dates. They never see a customer's answers, photos, reports or actions, and no staff route returns them.

## What this does not do

- It does not let staff sign in as a customer or look inside an audit.
- It is not a live chat, and it promises no answer time.

## Acceptance criteria

- AC-027-01: Given a person who asked for help, then they see their request and a colleague does not.
- AC-027-02: Given an Owner, then they see every request of their organisation and none of another's.
- AC-027-03: Given anyone who is not staff, an Owner included, then every staff route answers 404 and the menu has no Staff area.
- AC-027-04: Given a support role, when it changes a plan, the team or an announcement, then the answer is 403.
- AC-027-05: Given an ending trial, then it is in the customer list and among the decisions on Overview.
- AC-027-06: Given a longer trial, then the staff log and the customer's activity log both say so, and the reminder emails follow the new date.
- AC-027-07: Given a plan set by hand, then the customer has it until the date given.
- AC-027-08: Given part of an email address, then no person is found.
- AC-027-09: Given an answer and a staff note, then the customer reads the answer, not the note, and gets one email.
- AC-027-10: Given an announcement for Owners, then only Owners see it, and only between its dates.

## Out of scope (later features)

Time-limited access to a customer's data with the Owner's consent; service health, background jobs and switches for staff; feature use, ideas and saved answers.

## Open questions

1. Should staff need a second step at sign-in? Recommended: yes, before the first real customer; it comes with the sign-in rules for large organisations.
2. Who sees the prices a customer pays? Recommended: every staff role sees the plan's name; amounts stay on the customer's Billing page.
