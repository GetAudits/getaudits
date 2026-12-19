# 005. Audits: start, run, score, evidence, submit and reopen

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1); open questions take the recommended option and are listed in Decisions for the product owner's later review |
| Phase | 2 |
| Depends on | 001 (host, UI kit, shared service package, infrastructure), 002 (companies, locations, users, departments, custom fields, associations, permission sets), 003 (published checklist versions, content model and scoring, access grants ADR-005), 004 (occurrences and the audit events handler) |
| Business spec | [product.md](../../product.md) Audits module. Recorded screens: live portal `screens/output-live/mapping/not-in-menu-start-audit.json` (Start a new audit: two start modes, template, company, locations, date, auditor) and `operations-audits-and-inspections-manage-reports.json` (Manage Reports: search, filters, Archived Reports, Start Audit, date range, sort, columns); live API shapes `/scg/audit/api/audits/reports`, `/scg/audit/api/audits/dashboard`, `/scg/platform/associations`, `/scg/platform/users/{id}/sync`; demo portal `screens/output-demo/flows/start-audit.json` (start modes, checklist picker grouped by department with versions, locations by company, checklist setup fields, sectioned audit pages with "Search sections" and "Back to setup") and `mapping/operations-audits-and-inspections-manage-reports.json` (columns Report no., Company, Checklist, Version, Department, Location, Date, Last updated, Auditor, Status, Score, Rating; filters); older admin recording `manage-reports*.json` (Reports and Archive/Delete tabs, company and date filters, Add Filter fields, Export data). |
| Rules used | none |
| Remote / service | web/remotes/audits (new); services/audits (new); services/shared (outbox, relay and consumer, checklist content and scoring moved from forms); services/forms (publish events); services/schedules (consumer for audit events); services/platform (catalogue row, grant dimensions, audit setup read) |

## Why

The audit is the product's core moment: an auditor stands at a location with a checklist, answers each question, takes photos as evidence, and submits a scored result that managers act on. Everything before it (setup, checklists, schedules) exists so that this happens correctly, and everything after it (reports, actions, analytics) reads what it records. Results must be trustworthy: scored by the server from the published checklist, tied to who did what and when, and never lost when the network drops.

## Users and goals

| Persona | Goal |
|---|---|
| Auditor (Lite or Full) | Start an audit at a location, from a scheduled occurrence or on the spot; answer page by page; add photos, notes and files; keep working through a poor connection; submit |
| Quality or compliance manager (Full) | See every audit in their scope with its status and score; reopen a submitted audit for correction; archive and restore |
| Area manager | Follow the audits at their locations; start audits for others when allowed |
| Guest | Read audits shared with them in scope |

## User stories

- **US-005-01** As an auditor, I want to start an audit by choosing a location first or a checklist first, so that I can begin from what I know.
- **US-005-02** As an auditor, I want to start an audit from my scheduled occurrence in one step, so that the plan and the result stay linked.
- **US-005-03** As an auditor, I want to answer every field type the checklist uses, with conditional questions appearing as I answer, so that I record exactly what the checklist asks.
- **US-005-04** As an auditor, I want my answers saved as I go, including while offline, so that I never lose work.
- **US-005-05** As an auditor, I want to attach photos and files to an answer and add notes, so that findings have evidence.
- **US-005-06** As an auditor, I want to see the running score and what is still required before I submit, so that I submit a complete audit.
- **US-005-07** As a manager, I want a list of audits with status, score and filters, so that I can follow results.
- **US-005-08** As a manager with the right access, I want to reopen a submitted audit with a reason, so that corrections are possible and recorded.
- **US-005-09** As a manager, I want each audit's history, so that I can see who changed what.

## Functional requirements

### Start

| ID | Requirement |
|---|---|
| FR-005-01 | The Start a new audit screen shall offer two modes, as recorded: **Start with location** (company and location first, then the checklist) and **Start with checklist** (company and checklist first, then the location). |
| FR-005-02 | Company shall default to the host's selected company. Locations shall be the active locations of the company in the user's audits scope. Checklists shall be the published checklists the user may see, grouped by department with their published version (for example "v2"), filtered by the associations that apply to the chosen location (002 FR-002-43), with a search. |
| FR-005-03 | Date shall default to today in the location's time zone. Auditor shall default to the user; choosing another person needs the others capability (FR-005-31). |
| FR-005-04 | Setup fields: the custom fields that associations attach to the chosen checklist and location (002 FR-002-41) shall be shown on the start screen with their type, options and mandatory flag; mandatory ones must be filled before Start. |
| FR-005-05 | Start shall create the audit on the server from the checklist's current published version and open its first page. The audit keeps that version even if a newer one is published later. |
| FR-005-06 | From a to-do, due soon or (when late start is allowed) missed occurrence assigned to the user, Start audit shall start with the occurrence's location and checklist filled in and link the audit to the occurrence. A skipped occurrence, an occurrence already started, or a locked occurrence outside its window shall not offer Start. |
| FR-005-07 | The start screen shall keep its choices while the user moves between modes and when returning with "Back to setup". |

### Run

| ID | Requirement |
|---|---|
| FR-005-08 | The audit screen shall show the checklist name and version, location, date, auditor, the running score (when scoring is on), progress (answered of required), and the pages as a list with "Search sections"; each page shows its sections and questions in order. |
| FR-005-09 | Each of the ten field types (003 FR-003-12) shall be answerable with an accessible control: Date and time, Dropdown, Email, Multiple choice (up to its maximum selections), Number (within its range and unit), Phone, Rating, Slider, Text (single or multi line, within its length), Single choice. Option colours from the checklist are shown with their labels. |
| FR-005-10 | Conditional questions shall appear and disappear as answers change (003 conditions); answers to questions that become hidden are kept but neither scored nor required. |
| FR-005-11 | An answer whose option requires a photo or a comment (003 FR-003-15) shall show that requirement on the question until it is met. |
| FR-005-12 | Every question shall accept a note (up to 2,000 characters) and attachments: photos (JPEG, PNG, WebP or HEIC from the camera or files) and documents (PDF), each up to 10 MB, at most 20 per question. Photos show as thumbnails that open larger; each attachment can be removed while the audit is in progress. |
| FR-005-13 | Answers, notes and attachments shall save automatically within 2 seconds of a change, with a visible save status (Saving, Saved, Offline: changes kept on this device, Could not save). |
| FR-005-14 | Offline: when the connection drops, changes shall be kept on the device and sent in order when it returns, without the user doing anything. Attachments taken offline shall wait on the device and upload when online. Closing the tab while changes are waiting shall warn. |
| FR-005-15 | If the audit changed on another device or tab since this one last saved, the newer save shall not overwrite it silently: the screen shall say so and offer to reload the latest answers. |
| FR-005-16 | The running score shall follow 003 BR-003-04 (choice questions; N/A and hidden questions excluded) and show as score, maximum and percentage; the server's score is the result of record. |

### Submit, reopen and archive

| ID | Requirement |
|---|---|
| FR-005-17 | Submit shall be refused while a visible mandatory question is unanswered, a required photo or comment is missing, or attachments are still waiting to upload; the screen lists each problem with a link to its question. |
| FR-005-18 | On submit the server shall check the answers against the checklist version, compute the score, maximum, percentage and failed answers count, record submitted by and at, and make the audit read only. |
| FR-005-19 | A submitted audit shall be reopened by a user with the reopen capability, with a reason (3 to 500 characters); it returns to in progress, keeps its answers, and its next submit records a new submission time. |
| FR-005-20 | An audit shall be archived and restored, never deleted. An in-progress audit may also be cancelled by its auditor or a user with archive access, which archives it with the reason "cancelled". |
| FR-005-21 | Each audit shall have an activity log: start, answer changes (batched per save), attachment added or removed, submit, reopen with reason, archive, restore, occurrence link refused. |

### Audits list (Manage reports)

| ID | Requirement |
|---|---|
| FR-005-22 | The audits list shall show columns Report no., Company, Checklist, Version, Department, Location, Date, Last updated, Auditor, Status, Score and Rating, with a Columns chooser, sorting, paging (10, 15, 25, 50, 100) and a search over report number, company, checklist, location and auditor. |
| FR-005-23 | Filters shall cover date range (default last 30 days, with Today and Last 30 days shortcuts), company, checklist, version, department, location, auditor, status (in progress, submitted), score range and last updated; filters show as removable chips. |
| FR-005-24 | Report no. shall be unique per tenant, readable and stable, for example `AUD-000123`. |
| FR-005-25 | Rating shall be a band from the percentage: 90 and above "Good", 70 to 89 "Needs improvement", below 70 "Poor", no score "Not scored" (see Decisions Q6). |
| FR-005-26 | The Archived toggle shall list archived audits, restorable by users with archive access. |
| FR-005-27 | Opening an audit shall show it read only when submitted (answers, notes, attachments, score per section and failed answers highlighted), with Reopen, Archive and Activity as allowed. |

### Events and links

| ID | Requirement |
|---|---|
| FR-005-28 | Starting, submitting and reopening an audit linked to an occurrence shall move the occurrence to in progress, completed and back to in progress in feature 004, through the outbox and queue (ADR-002 rule 2), within one minute in AWS. |
| FR-005-29 | If feature 004 refuses the link (occurrence skipped, already started by another audit, or locked outside its window), the audit shall carry on unlinked and its activity log shall record why. |
| FR-005-30 | Published checklist versions shall reach the audits service through events from feature 003, so that audits are started and scored from the published content without calling another service. |

### Access

| ID | Requirement |
|---|---|
| FR-005-31 | The feature catalogue row `feat:audits` shall be turned on with levels off, read, edit and full, licence ceilings Full: full, Lite: edit, Guest: read (see Decisions Q3), and extras `others` (see and act on audits of other auditors; Full, Lite), `reopen` (Full) and `archive` (Full). |
| FR-005-32 | The audits service shall check every request against the access grant: the audit's company and location must be in the user's scope and its checklist in the user's checklist selection; without `others`, a user sees and acts only on audits where they are the auditor. |
| FR-005-33 | Edit allows starting and answering one's own audits; read allows viewing only. |

## Business rules

- **BR-005-01** An audit belongs to one company, one location and one published checklist version, chosen at start and never changed.
- **BR-005-02** Statuses: in progress, submitted, archived (archived keeps the status it had, shown as archived). Only in-progress audits accept answers.
- **BR-005-03** The auditor is the person recorded at start; only the auditor (or a user with `others` and edit) answers an in-progress audit.
- **BR-005-04** Score of record is computed on the server at submit from the stored answers and the audit's checklist version (003 BR-003-04); the running score in the browser is a preview.
- **BR-005-05** An answer is checked against its question: choice answers use the question's option ids and its maximum selections; numbers lie within the range; text within its length; email and phone match their formats; dates are valid. Invalid answers are refused with the question named.
- **BR-005-06** Answers saved offline carry the revision they were based on; the server accepts a save only on the current revision (FR-005-15).
- **BR-005-07** Attachments are stored privately; links to them are signed and short lived; files are checked for type by content, not by name.
- **BR-005-08** Times are stored in UTC; the audit date and times show in the location's time zone.

## Data

| Entity | Fields | Source |
|---|---|---|
| Audit | id, tenant, report number, company id and name, location id, code, name and time zone, checklist id, name, department ids, version id and number, occurrence id, auditor user id and name, audit date, status, answers, setup field answers (with field names and types copied), score, maximum, percentage, failed count, revision, started at and by, submitted at and by, reopened count, archived, timestamps | live `audits/reports` and `audits/dashboard` endpoint names; demo list columns (Report no., Company, Checklist, Version, Department, Location, Date, Last updated, Auditor, Status, Score, Rating); live and demo start screen fields |
| Answer (within the audit) | question id, value (option ids, number, text or date and time), note, attachment ids, answered at and by | 003 content model |
| Attachment | id, audit, question, kind (photo, document), content type, size, file name, storage key, state (pending, stored), added by and at, removed | demo "Photos" and "Documents" filter names |
| Checklist version copy | checklist id, version id and number, name, department ids, content, maximum score | 003 version (received by event) |

## Outputs

- Audit result (score, percentage, rating, failed answers) for feature 006 (reports and actions) and 007 (analytics), sent as `audit.submitted` events.
- Occurrence status changes for feature 004.

## Acceptance criteria

- **AC-005-01** Given a published checklist with one page, one section and Single choice questions scored 1, 0 and N/A, when an auditor starts an audit at a location, answers "Yes" to two and "No" to one, and submits, then the audit shows Submitted with score 2 of 3 (66.7%), rating Poor and 1 failed answer.
- **AC-005-02** Given a to-do occurrence assigned to the auditor, when they start the audit from it, then the occurrence shows In progress in Schedules, and after submit it shows Completed.
- **AC-005-03** Given a visible mandatory question left unanswered, when the auditor submits, then the server refuses with `incomplete` listing that question and the audit stays in progress.
- **AC-005-04** Given a question whose answer requires a photo, when the auditor chooses that answer without a photo and submits, then submit is refused naming the question; after adding a photo it succeeds.
- **AC-005-05** Given the browser goes offline during an audit, when the auditor answers three questions and the connection returns, then the three answers reach the server in order without user action and the status shows Saved.
- **AC-005-06** Given the same audit open in two tabs, when one saves and the other then saves an older revision, then the second is refused with `stale_revision` and the screen offers to reload.
- **AC-005-07** Given a conditional question shown by answer "No", when the auditor answers "No", fills the conditional question, then changes to "Yes", then the conditional question is hidden, not required and not scored.
- **AC-005-08** Given a submitted audit, when a user without the reopen capability tries to reopen it, then the server refuses with 403; with it and a reason, the audit is in progress again and the activity log shows the reason.
- **AC-005-09** Given an auditor without `others`, when they open the audits list, then they see only audits where they are the auditor.
- **AC-005-10** Given a user limited to one company, when they start an audit at a location of another company, then the server refuses with `out_of_scope`.
- **AC-005-11** Given a file named `photo.jpg` that is not an image, when it is uploaded, then it is refused as `unsupported_file`.
- **AC-005-12** Given a checklist published as version 2 while an audit on version 1 is in progress, when the audit is submitted, then it is scored against version 1.
- **AC-005-13** Given audits in two tenants, when a user of one tenant lists, reads or answers audits, then they never see or change the other tenant's audits (cross-tenant test).

## Out of scope

- The audit report document (PDF), report styles and templates, export, saved views, email distribution, group audits and person seen (feature 006).
- Actions raised from failed answers (feature 006); 005 records failed answers.
- Audit approval workflows (feature 009).
- The tenant-wide audit trail screen of the older admin portal (Timestamp, User Name, Action Type, Description, IP Address, Status): feature 009 (governance); 005 keeps each audit's own activity log.
- "Audits settings" in the live portal is recorded as "Coming soon"; the demo's settings (message templates, distribution list, report templates) belong to feature 006.
- Signature and the older admin-only field types (003 Out of scope).
- A native mobile app; the audit screens work in a phone browser and are built for touch.

## Decisions (recommended options, approved by merge)

| # | Question | Decision |
|---|---|---|
| Q1 | The audits service may not call forms while starting an audit (ADR-002 rule 2). How does it know the checklist content? | Forms sends a `checklist.changed` event with the checklist's current state and its published version's content whenever either changes; the audits service keeps the state and a copy of every published version (published content never changes). A backfill command sends events for versions published before this feature (FR-005-30). |
| Q2 | How does an audit start from an occurrence when the audits service cannot read schedules? | The remote offers Start only for startable occurrences (FR-005-06). The audits service records the occurrence id and sends `audit.started`; the schedules service applies it, or refuses and sends `occurrence.link_refused`, after which the audit carries on unlinked (FR-005-29). |
| Q3 | Licence ceilings for `feat:audits`? | Full: full; Lite: edit (auditors run audits); Guest: read. Extras: `others` (Full, Lite), `reopen` (Full), `archive` (Full). |
| Q4 | Offline depth: full offline start, or keep working on an open audit? | Keep working on an audit already open: answers, notes and photos are kept on the device and sent when online (FR-005-14). Starting a new audit needs a connection, because the server issues the report number and checks access. |
| Q5 | Where do setup fields (for example "Current FSA rating") come from? | Custom fields attached by associations to the checklist and location (002). The platform offers a read for the start screen; the audits service stores the answers with copies of the field names and types. |
| Q6 | Rating bands were shown but not defined. | Good (90 and above), Needs improvement (70 to 89), Poor (below 70), Not scored; the same bands as the recorded dashboard score summary (above 90, 70 to 89, below 70). Configurable bands are left to feature 006 report settings. |
| Q7 | Attachments: where stored? | Amazon S3, private, with short-lived signed upload and download links issued by the audits service; locally a file store behind the same interface. |
| Q8 | Report number format? | `AUD-` and a 6-digit sequence per tenant (`AUD-000001`), wider when needed. |
