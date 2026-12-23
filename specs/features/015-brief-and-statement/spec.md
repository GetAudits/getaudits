# 015. The Brief and the Statement

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1); open questions take the recommended option and are listed at the end for the product owner's later review |
| Phase | 8 |
| Depends on | 005 (audits), 006 (report PDF), 007 (analytics home and scores), 014 (design language) |
| Business spec | Product owner, 22-12-2026: "user has to feel rich and sophisticated when using this GetAudits system"; 014 spec, Out of scope: the Brief and the report PDF restyle are this feature |
| Rules used | none |
| Remote / service | `services/audits` (one internal operation), `services/analytics` (`GET /brief`), `web/remotes/analytics` (the Brief screen), `web/host` (landing), `services/reports` (the PDF) |

## Why

014 gave every screen the same calm look, but the first thing a user sees after signing in is still whichever module comes first in the menu, and the report PDF, the one thing that leaves the product, still looks like a default document. The private-ledger idea says the product prepares and the user decides: a short brief of what needs this person today, and a report that reads like a statement from a firm that takes care.

## Users and goals

| Persona | Goal |
|---|---|
| Owner or manager | Opens GetAudits and knows in ten seconds how things stand and what needs them |
| Auditor | Picks up the audit they left unfinished, or starts the one due today, in one click |
| Client or regulator reading a report | Receives a report that is clear, consistent and looks as considered as the product |

## User stories

- **US-015-01** As a user who works in GetAudits every day, I want a Brief when I sign in that lists what needs me (actions assigned to me, audits I left unfinished, audits due for me), so that I start work in one click.
- **US-015-02** As a manager, I want the Brief to state the position in one line (average score and its change, audits completed, the location that needs attention), so that I know how things stand without reading a dashboard.
- **US-015-03** As anyone who receives a report, I want the PDF to carry the same calm, branded look, so that the report feels as considered as the product.

## Functional requirements

| ID | Requirement |
|---|---|
| FR-015-01 | The Brief is a screen of the analytics module at `/analytics/brief`. A user who may view analytics lands on it after sign in and when they open `/` (after get started, 008, when that applies); any other user lands where they do today (the first module in their menu). |
| FR-015-02 | The Brief opens with a greeting by part of day in the browser's time (Good morning before 12:00, Good afternoon before 18:00, Good evening otherwise) and the user's first name, and today's date written out. |
| FR-015-03 | "Needs you" lists, in this order and each only when it has items and the user may see its source: open actions assigned to the user, overdue first; audits the user started and has not submitted (including reopened ones), most recently changed first, each linking to continue it; audits due for the user today and in the next 7 days, each linking to start it. Each list shows at most 5 items and, when there are more, a link to the full list. |
| FR-015-04 | "The position" states, for the last 30 days in the user's analytics scope: the average audit score with the `Instrument`, its change from the 30 days before in points, the number of audits completed, and the location with the lowest average (at least one audit) as the one that needs attention. It links to the analytics home. With no submitted audit in the period it says so plainly. |
| FR-015-05 | When no list has items, the Brief says "Nothing needs you today." and, when the user may start audits, offers "Start an audit". When a list could not be loaded, it says "Nothing to show from the lists that loaded." instead, because that list is unknown, not empty. |
| FR-015-06 | A source that cannot be reached leaves its list out and shows one quiet line naming it; the rest of the Brief still shows. The Brief never fails because one source is down. |
| FR-015-07 | The audits service answers an internal operation `my_drafts` (`user_id`, `limit` 1 to 50): the user's in-progress, not archived audits, most recently changed first, with report number, location, checklist, time zone, start time, last change and whether it was reopened. Only the analytics function calls it. |
| FR-015-08 | The report PDF (the audit report and the summary tables) uses the brand palette: a navy title band with the title in white, dark slate text, hairline table rules, a pale header fill, brand blue for the score bars and the score ring, and the existing red only for failed answers. |
| FR-015-09 | The audit report shows the score as a ring (the PDF form of the `Instrument`) beside the percentage, and, for a submitted audit, the line "Submitted and recorded" with the submit time in the location's time zone. It never says certified, compliant or approved. |
| FR-015-10 | Every PDF page carries a footer with the report title, the report number when there is one, and "Page N of M". |
| FR-015-11 | The Brief fits every screen: the position sits beside the lists only when the Brief itself is at least 48rem wide (so an open side menu counts), and below them otherwise; long names wrap; nothing scrolls sideways on a phone or a tablet. |

## Business rules

- BR-015-01: The Brief shows only what the user's grants already allow: actions only with action view, upcoming audits only with schedule view, the position only within the analytics scope (007 BR-007-01). Drafts are the user's own audits.
- BR-015-02: Scores in the position never include audits in progress (007 FR-007-05) or audits pending approval (009 FR-009-04).
- BR-015-03: The PDF wording follows constitution Article 8: it reports, it never certifies.

## Data

No new table. `my_drafts` reads `audits.audits` (index `audits_auditor`). The Brief reads `analytics.audit_facts` and `analytics.action_facts`, and calls the schedules `upcoming` and audits `my_drafts` operations.

## Outputs

`GET /analytics/v1/brief` (new, in the analytics OpenAPI schema). The audit report PDF and the summary tables PDF change look, not content.

## Acceptance criteria

- AC-015-01: Given a user with analytics view, when they sign in, then they land on the Brief; given a user without it, then they land on the first module in their menu, as before.
- AC-015-02: Given one overdue action assigned to the user, one reopened audit of theirs and one audit due tomorrow, when the Brief loads, then all three show in the order of FR-015-03 with links to `/actions/{id}`, `/audits/{id}` and the start page.
- AC-015-03: Given a user without schedule view, when the Brief loads, then no upcoming list shows and the server made no schedules call.
- AC-015-04: Given the schedules service is down, when the Brief loads, then the other lists and the position show and one line names Schedules as unavailable.
- AC-015-05: Given another tenant's audits and actions, when the Brief loads, then none of them appear (row-level security test).
- AC-015-06: Given nothing needs the user, when the Brief loads, then it says "Nothing needs you today."
- AC-015-07: Given a submitted audit, when its PDF is made, then the text holds "Submitted and recorded", the percentage and "Page 1 of", and holds none of certified, compliant, approved.
- AC-015-08: The Brief passes the 014 visual, axe and motion suite in light and dark on a desktop, a phone (390 px) and a tablet (820 px), and nothing on it scrolls sideways.

## Out of scope

- New fonts in the PDF: the PDF keeps the built-in Helvetica family, so no font files ship with the reports function (open question 2).
- Customising the Brief (hiding or reordering parts): the analytics home keeps its own customisation.
- Notifications in the Brief: the notifications bell already shows them in the header.
- Empty-state next actions on other screens (014 open question 6).

## Open questions

Each took the recommended option; the product owner may change any of them later.

1. Who lands on the Brief: users with analytics view (taken; the position needs analytics data and the analytics service builds the Brief), or every user with a reduced Brief.
2. PDF fonts: built-in Helvetica (taken; nothing to ship or license), or embed Inter and Newsreader as TrueType files in the reports function.
3. Brief period: the last 30 days (taken, the analytics default), or the current month.
