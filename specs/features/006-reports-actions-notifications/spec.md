# 006. Reports, actions and notifications

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1); open questions take the recommended option and are listed in Decisions for the product owner's later review |
| Phase | 3 |
| Depends on | 001 (host, UI kit, shared service package, infrastructure), 002 (companies, locations, users, departments, tags, custom fields, people hierarchy), 003 (checklists and content model), 004 (occurrences), 005 (audits, failed answers, attachments, the event backbone) |
| Business spec | [product.md](../../product.md) Reports, Actions and Notifications modules. Recorded screens: live portal `screens/output-live/mapping/operations-tasks-and-actions-manage-actions.json` (Manage Actions: search, 17 filters, columns, Archived Actions, Create action, overview counts open, in progress, submitted, overdue, rejected, closed), `operations-tasks-and-actions-action-settings.json` (Action Settings list and the action configuration shape: priority choices with due times, evidence and resolution requirements, reopen permissions, extension approvers, repeat detection, assignment rules, duplicate rules), `operations-tasks-and-actions-assignee.json` (assignee rules by location, checklist, both or ad hoc), `not-in-menu-assignee-page.json` (Assigned Actions for a person by email, To do and Closed), `not-in-menu-action-extension.json` and `not-in-menu-extension-review.json` (Action Plan Extension Review: All, Pending Review, Approved, Rejected), `not-in-menu-reports*.json` (Configure Report Settings: logos and placement, confidentiality and description text, score by section table; report templates with components), `operations-audits-and-inspections-email-templates.json` (Distribution Rules per checklist and location, email templates); demo portal `screens/output-demo/mapping/` Manage actions, Action settings (Settings and Change log), Assignee (rules, all assignees, change log), Summary reports for audits and for actions, Audits settings (Message templates, Distribution list, Report templates), Notifications (System notifications, Custom notifications, Channels, Broadcast, Delivery log), and the assignee verification page (6-digit code by email); older admin recording (report styles, email templates, group audit, person seen). |
| Rules used | none |
| Remote / service | web/remotes/actions, web/remotes/reports, web/remotes/notifications (new); services/actions, services/reports, services/notifications (new); services/audits (raise action from a question, export, saved views, richer `audit.submitted`); services/platform (catalogue rows, grant dimensions, people lookups for routing); services/shared (event routes); web/host (in-app notification count and broadcast banner) |

## Why

An audit only matters if what it finds gets fixed and the right people hear about it. Today's result (005) is a score and a list of failed answers. This feature closes the loop: a failed answer becomes a corrective action with an owner, a priority and a due date; the owner fixes it and proves it with evidence; a reviewer closes it or sends it back; managers get a clear report of the audit, by email when they want it, and everyone is told when something needs them. Without it, problems found on site are lost in a list.

## Users and goals

| Persona | Goal |
|---|---|
| Auditor (Lite or Full) | Raise an action on a finding while auditing, with a description, photo and suggested owner |
| Action assignee (Full, Lite, or a third party without an account) | See what is assigned to them, fix it, add evidence and a resolution, ask for more time |
| Quality or compliance manager (Full) | Follow every action in scope; review submitted actions; approve or reject extensions; set action rules, assignee rules, report layouts and who receives reports |
| Area manager | Receive reports and alerts for their locations; see actions at their sites |
| Guest | Read reports and actions shared with them in scope |

## User stories

- **US-006-01** As an auditor, I want to raise an action on a question while auditing or from a submitted audit, so that the finding has an owner.
- **US-006-02** As a manager, I want actions raised automatically for failed answers when a checklist's action settings say so, so that no failure is left without follow-up.
- **US-006-03** As a manager, I want actions routed to the right person by location and checklist, so that I do not assign each one by hand.
- **US-006-04** As an assignee, I want a list of my actions with what to do and by when, so that I can work through them.
- **US-006-05** As an assignee, I want to add evidence and a resolution and submit the action for review, so that I can show it is fixed.
- **US-006-06** As a reviewer, I want to close an action or reject it with a reason, so that only real fixes are closed.
- **US-006-07** As an assignee, I want to ask for more time with a reason, and as an approver I want to approve or reject that request, so that due dates stay honest.
- **US-006-08** As a person outside the organisation (a contractor), I want to open my assigned actions with a code sent to my email, so that I can respond without an account.
- **US-006-09** As a manager, I want repeated failures of the same question at the same location to be flagged, so that I can see recurring problems.
- **US-006-10** As a manager, I want a clear report of each audit (score, sections, failed answers, photos, actions) on screen and as a PDF, so that I can share results.
- **US-006-11** As an administrator, I want to set the report layout (logos, confidentiality text, which parts appear), so that reports look like ours.
- **US-006-12** As an administrator, I want distribution rules that email the report to chosen people when an audit of a checklist at a location is submitted, so that the right people see results without asking.
- **US-006-13** As a manager, I want summary reports of audits and of actions across companies, locations, checklists and dates, so that I can see the bigger picture.
- **US-006-14** As a manager, I want to export the audits list and the actions list, and save my filters as views, so that I can reuse and share them.
- **US-006-15** As a user, I want to be told in the product and by email when something needs me (an action assigned or due, an extension to decide, a low score), and to see a log of what was sent, so that nothing is missed and delivery can be checked.
- **US-006-16** As an administrator, I want to switch system notifications on and off, add custom notifications (for example a low score alert) and post broadcast messages, so that the organisation is told what matters.

## Functional requirements

### Actions: raising

| ID | Requirement |
|---|---|
| FR-006-01 | A user with `action` create access shall raise an action from a question of an in-progress or submitted audit, giving action type (from the action configuration that applies), description, priority, due date (filled from the priority's due time), assignees (photos are added as evidence on the action page once it is raised; changed in T13, 20-12-2026); the action records the audit, report number, checklist, version, question id and text, company and location. |
| FR-006-02 | A user with create access shall raise an action without an audit ("ad hoc") at a company and location of their scope. |
| FR-006-03 | When an audit is submitted, the actions service shall raise one action per failed answer whose checklist has an action configuration with apply mode "automatic on failure" that applies to it, unless an open action already exists for the same audit and question. |
| FR-006-04 | The action configuration that applies to an audit question is the most specific active one: a configuration scoped to the checklist, then one scoped to the checklist's department, then the default configuration. |
| FR-006-05 | Assignees shall be filled from assignee rules (FR-006-24) when the raiser does not choose them; an action without an assignee is allowed only when the configuration allows it, and then shows "Unassigned". |
| FR-006-06 | Repeat detection: when repeat detection is on in the configuration, an action raised for the same checklist question at the same location as an earlier action within the window (a number of days, or a number of audits of that checklist at that location) shall be marked as a repeat with a link to the earlier action, and its priority raised one level when the configuration says so. |
| FR-006-07 | Action numbers shall be `ACT-` and a 6-digit sequence per tenant. |

### Actions: working and closing

| ID | Requirement |
|---|---|
| FR-006-08 | Statuses: open, in progress, submitted, rejected, closed; overdue is shown, not stored: an open, in progress or rejected action past its due date. |
| FR-006-09 | An assignee shall move an action to in progress, add notes, photos and PDF files as evidence, fill the resolution fields the configuration requires (for example root cause and resolution summary) and submit it; submit is refused, naming each missing item, while required evidence or resolution fields are missing. |
| FR-006-10 | A reviewer (a user with `action` full access, or the raiser when the configuration lets raisers review) shall close a submitted action or reject it with a reason of 3 to 500 characters; a rejected action returns to its assignees. |
| FR-006-11 | A closed action may be reopened with a reason only when the configuration allows reopening and the user holds the reopen permission it names. |
| FR-006-12 | An assignee shall request a due date extension with a new date and a reason when the configuration allows extension requests; the configuration's approvers approve or reject it with a reason; an approved request changes the due date; an action has at most one pending request. |
| FR-006-13 | The extension review screen shall list requests in scope with tabs All, Pending review, Approved and Rejected, and search by action number, title, assignee or reason. |
| FR-006-14 | Every action shall keep an activity log of who did what and when (raised, assigned, status changes, evidence added or removed, extension requested and decided, reopened, archived, restored). |
| FR-006-15 | Actions may be archived and restored by users with `action` full access; archived actions are read only. |

### Actions: screens

| ID | Requirement |
|---|---|
| FR-006-16 | Manage actions shall list actions in scope, paged on the server, with search (action number, checklist, question, location, assignee), filters (action number, action type, source, company, checklist, question, location, department, created, audit date, status, assignee, priority, due date, closed date, report number, repeat), a column chooser, sorting, the overview counts by status, the toggles Assignment (all, assigned to me, raised by me) and Repeat (all, repeats only), Archived actions, Create action and Export. |
| FR-006-17 | The action page shall show the action's details, source audit and question (with a link to the audit), assignees, priority, due date with time zone, evidence, resolution fields, extension requests and activity, with the buttons the user's access and the status allow. |
| FR-006-18 | Assigned actions ("My actions") shall list a person's actions in tabs To do and Closed. |
| FR-006-19 | The audit run and view screens (005) shall show the actions raised on each question and offer "Raise action" where the user may raise one. |

### Actions: third-party assignees

| ID | Requirement |
|---|---|
| FR-006-20 | An assignee may be an email address without an account (a third party) when the configuration allows independent assignees. |
| FR-006-21 | A third party shall open their assigned actions at the assignee page by entering their email and the 6-digit code sent to it; the code lasts 10 minutes, allows 5 attempts and is stored only as a hash; a verified session lasts 8 hours and reaches only that email's actions in that tenant. |
| FR-006-22 | A third party may view their actions, move them to in progress, add evidence and resolution, submit, and request an extension when the configuration allows third-party extensions; they cannot see other actions, audits or people. |

### Action settings and assignee rules

| ID | Requirement |
|---|---|
| FR-006-23 | Action settings shall list action configurations (name, action type, source, custom fields, scope, priority levels, status) with Archived, Add configuration, a change log tab, and an editor for: name, action type, description, apply mode (manual, automatic on failure), scope (all checklists, departments, checklists), priority choices (label, colour, due in a number of hours, days or weeks, one default), whether due date and priority are used, mandatory and system fields, custom fields from 002, evidence requirements (photo, file, note), resolution requirements (fields to fill before submit), reopen (on or off, who may), extension requests (on or off, approvers, third parties allowed), repeat detection (on or off, window by days or audits, raise priority), assignment rules (several assignees, independent assignees, choose assignees while raising, allow unassigned) and duplicate rule (when an open action exists for the same audit question: do not raise, or raise and link). One configuration is the default; it cannot be archived. |
| FR-006-24 | Assignee rules shall route actions: each rule has a name, a type (by location, by checklist, by checklist and location, ad hoc), the locations and checklists it covers, one or more assignees (users, or third-party emails) and whether it is the default; the most specific active rule that matches the action's checklist and location applies, then the default rule. The screen lists rules with tabs by type, All assignees, Archived, Add, edit, archive and restore, and a change log. |

### Reports

| ID | Requirement |
|---|---|
| FR-006-25 | The report of a submitted audit shall show: header with logos and title, checklist, location and address, audit date in the location's time zone, auditor, score and percentage and rating, history of the last 4 scores of that checklist at that location, a summary sentence, score by section (chart and table of actual, target and percentage), failed answers, every answer with its notes and photos, actions raised, setup answers, and the confidentiality text, as the report settings choose. |
| FR-006-26 | The report shall be downloadable as a PDF that matches the screen layout; the PDF is made when the audit is submitted or the settings change and is kept until the audit is reopened or archived. |
| FR-006-27 | Report settings shall set, per tenant with an optional override per checklist: primary and secondary logo (PNG or JPEG up to 1 MB) and their placement, confidentiality text (on or off), description text (on or off), and which parts appear and in what order (from the parts in FR-006-25), with a preview on a sample audit. |
| FR-006-28 | Summary reports shall take a checklist, company, location, department and date range (audits) or the same plus status and priority (actions), and show totals, average score, scores by location and by checklist, top failed questions (audits) or counts by status, priority and location and overdue (actions), with a PDF and CSV download. |
| FR-006-29 | The audits list (005) shall offer Export (CSV of the filtered rows and chosen columns, up to 10,000 rows) and saved views (a named set of filters, columns and sort, private or shared with the tenant). |
| FR-006-30 | The actions list shall offer the same Export and saved views. |

### Distribution and notifications

| ID | Requirement |
|---|---|
| FR-006-31 | Distribution rules shall send the report of a submitted audit by email: each rule names checklists and locations (or all), recipients (users, roles, the location's users at a level of the people hierarchy, and email addresses), and an email template; when an audit is submitted, every active matching rule sends once to each distinct recipient. |
| FR-006-32 | Email templates shall have a name, subject and body with placeholders (audit date, location code, location, checklist, score, rating, auditor, report number, report link, status), Active and Archived tabs, edit and preview; two templates ship by default (completion notice, critical findings alert). |
| FR-006-33 | Report emails shall carry a link to the PDF that works without signing in for 7 days and then expires; recipients with an account also find the report in the product. |
| FR-006-34 | System notifications shall be listed with feature, when it fires, channels (in-app, email), status and whether users may turn it off for themselves: action assigned, action due soon (24 hours before), action overdue, action submitted for review, action rejected, action closed, extension requested, extension decided, schedule missed, schedule skipped, audit submitted for a linked occurrence's assignees; an administrator may switch each on or off and choose channels. |
| FR-006-35 | Custom notifications shall let an administrator define: feature (audits, actions), trigger (audit submitted with score below a value, audit with a failed answer on chosen questions, action overdue by more than a number of days), scope (companies, locations, checklists, departments), recipients (users, roles, the location's people at a hierarchy level), channels, and an escalation (a second recipient list after a number of hours without the action moving); with enable, archive and restore. |
| FR-006-36 | In-app notifications shall appear in the host as a count on a Notifications menu entry and a list (newest first, unread marked) where each item opens the thing it is about; items may be marked read singly or all at once; items older than 90 days are removed. |
| FR-006-37 | The delivery log shall list every notification sent (time, notification, recipient, channel, status sent, delivered, bounced or failed, with the reason), filtered by feature, channel, status and period (last 7, 30 or 90 days), searchable by recipient or notification, with CSV export. |
| FR-006-38 | Channels shall show email and in-app with how many notifications use each and whether each is enabled for the tenant. |
| FR-006-39 | Broadcasts shall let an administrator post a header message with start and end date, time, frequency (once, daily until acknowledged), audience (everyone, roles, locations) and status; the host shows it as a banner the person acknowledges; the list shows the percentage acknowledged. |
| FR-006-40 | Every person shall be able to turn off, for themselves, notifications the administrator marked as user-controlled. |

### Events

| ID | Requirement |
|---|---|
| FR-006-41 | `audit.submitted` shall carry what the other services need: score, maximum, percentage, rating, failed question ids and texts, checklist and version ids and names, department ids, company, location and time zone, audit date, auditor, report number, occurrence id; `audit.reopened` and a new `audit.archived` tell reports and actions. |
| FR-006-42 | The reports service shall receive the audit's full answers and content for the report from the audits service's internal read of one submitted audit (see Decisions Q2), never by reading the audits schema. |
| FR-006-43 | The actions service shall send `action.changed` (created, assigned, status, due date, extension) for notifications and reports; the notifications service consumes audit, action, schedule and report events. |

### Access

| ID | Requirement |
|---|---|
| FR-006-44 | Catalogue rows shall be turned on: `feat:actions` (levels off, read, edit, full; ceilings Full: full, Lite: edit, Guest: read; extras `others` (see actions not assigned to or raised by them; Full, Lite), `review` (Full), `reopen` (Full), `approve_extension` (Full)), `feat:action_settings` (Full only), `feat:reports` (read for all tiers, full for Full: report settings), `feat:distribution` (Full only), `feat:notifications_admin` (Full only). |
| FR-006-45 | Every service shall check requests against the access grant: company and location in scope, checklist in the checklist selection; without `others`, a user sees actions where they are an assignee or the raiser. |

## Business rules

- **BR-006-01** An action belongs to one company and one location for its life; an action raised from an audit also keeps its audit, checklist version and question.
- **BR-006-02** Due dates are stored in UTC and shown in the location's time zone; "due soon" is within 24 hours; an action is overdue when its due time has passed and it is open, in progress or rejected.
- **BR-006-03** Only assignees (or users with `others` and edit) work an action; only reviewers close or reject it; nobody reviews an action they submitted.
- **BR-006-04** An action configuration change applies to actions raised after it; each action records the configuration version it was raised under.
- **BR-006-05** A report shows only what the audit recorded at submit; a reopened audit's report is withdrawn until it is submitted again.
- **BR-006-06** Report and email texts never claim compliance or certification (constitution); placeholders are filled with escaped values.
- **BR-006-07** Email goes only to addresses that a rule, template or notification names, and each distinct address once per event; addresses that bounced are skipped for 30 days and shown in the delivery log.
- **BR-006-08** Third-party access codes and links are single purpose, short lived and tied to one tenant and one email; codes are never logged.

## Data

| Entity | Fields | Source |
|---|---|---|
| Action | id, tenant, number, configuration id and version, action type, title, description, source (audit, ad hoc), audit id, report number, checklist id, version and name, question id and text, company, location (id, name, time zone), department ids, priority, due at, status, assignees (users or emails), raised by and at, submitted by and at, closed by and at, rejected reason, repeat of, resolution values, custom field values, archived, timestamps | live Manage Actions columns and filters, overview counts, action configuration shape |
| Evidence | id, action, kind (photo, file, note), content type, size, file name, storage key, added by and at, removed | live evidence requirements; 005 attachments |
| Extension request | id, action, requested by, requested due at, reason, status (pending, approved, rejected), decided by and at, decision reason | live Action Plan Extension Review tabs |
| Action configuration | id, name, action type, description, apply mode, scope (all, departments, checklists), priority choices, uses due date and priority, mandatory and system fields, custom fields, evidence and resolution requirements, reopen and who may, extensions (on, approvers, third parties), repeat detection, assignment rules, duplicate rule, default, version, status | live `action-configurations` shape |
| Assignee rule | id, name, type, locations, checklists, assignees, default, status | live `action-assignee-rules`, Assignee screen |
| Third-party session | tenant, email, code hash, expires at, attempts, session id, session expires at | demo verification page |
| Report | audit id, version, layout used, PDF storage key, made at, withdrawn | live report settings and preview |
| Report settings | tenant or checklist, logos and placements, confidentiality and description texts and switches, parts and order | live `report-templates` shape |
| Saved view | id, owner, list (audits, actions), name, filters, columns, sort, shared | demo "Add view" |
| Email template | id, name, subject, body, kind, status | live and demo templates |
| Distribution rule | id, name, checklists, locations, recipients, template, status | live Distribution Rules |
| Notification setting | system notification key or custom notification (feature, trigger, scope, recipients, channels, escalation), enabled, user-controlled | demo system and custom notifications |
| In-app notification | id, user, title, body, link, read at, created at | demo In-app channel |
| Delivery | id, notification, recipient, channel, status, reason, provider message id, sent at, updated at | demo Delivery log |
| Broadcast | id, message, starts, ends, time, frequency, audience, status, acknowledgements | demo Broadcast |
| User preference | user, notification key, off | demo "User control" |

## Outputs

- Actions and their state for feature 007 (analytics) through `action.changed`.
- PDF reports and CSV exports for people.
- Email and in-app notifications.

## Acceptance criteria

- **AC-006-01** Given a checklist whose action configuration applies automatically on failure, when an audit with one failed answer is submitted, then one action is raised for that question at that location, numbered `ACT-` and 6 digits, with the configuration's default priority and its due date, assigned by the matching assignee rule, and the audit view shows it on the question.
- **AC-006-02** Given an assignee with an open action whose configuration requires a photo and a root cause, when they submit without a photo, then submit is refused naming the missing photo; with the photo and root cause it moves to submitted.
- **AC-006-03** Given a submitted action, when a reviewer rejects it without a reason, then it is refused; with a reason it returns to rejected and its assignees are notified in the product and by email.
- **AC-006-04** Given an action due in 3 days whose configuration allows extensions, when the assignee requests 5 more days with a reason and an approver approves, then the due date moves by 5 days, the request shows Approved on the review screen, and a second pending request is refused while one is pending.
- **AC-006-05** Given a third-party email assignee, when they enter their email on the assignee page, then a 6-digit code is sent; a wrong code 5 times locks the code; the right code within 10 minutes opens only their actions.
- **AC-006-06** Given repeat detection on with a 30-day window, when the same question fails at the same location twice within 30 days, then the second action is marked as a repeat of the first and its priority is one level higher.
- **AC-006-07** Given a submitted audit, when a manager opens its report, then it shows score, rating, score by section, failed answers, photos and actions, and the PDF download has the same parts in the same order.
- **AC-006-08** Given a distribution rule for a checklist at all locations with two users and one email address, when an audit of that checklist is submitted, then three emails are sent once each with a working PDF link, and the delivery log lists all three.
- **AC-006-09** Given the system notification "Action assigned" is on for in-app and email, when an action is assigned to a user, then their Notifications count goes up by one and they receive one email; when they turn it off for themselves (user-controlled), neither happens for the next action.
- **AC-006-10** Given a custom notification "score below 70" for a location, when an audit there scores 65%, then its recipients are notified; at 75% they are not.
- **AC-006-11** Given filters on the actions list, when the user exports, then the CSV holds exactly the filtered rows and the chosen columns, with times in each location's time zone.
- **AC-006-12** Given a tenant A action, when a tenant B user requests it by id, then the service returns 404 (every new table has a cross-tenant test).
- **AC-006-13** Given a broadcast for everyone today, when a user signs in, then the banner shows until they acknowledge it, and the broadcast list shows the acknowledged percentage.
- **AC-006-14** Given report settings with a confidentiality text and the secondary logo off, when a report is opened, then the text shows and the secondary logo does not, on screen and in the PDF.

## Out of scope

- Action plan schedules (recurring task rounds), API and webhooks, configuration health and automations: recorded only as "Coming soon" concept pages; they move to feature 009 (Could tier), see Decisions Q8.
- Push, WhatsApp, SMS, Slack and Microsoft Teams channels: recorded as channel switches without settings; email and in-app only in this feature (Decisions Q6).
- Audit approval workflows and pending approvals (feature 009).
- Group audits and person seen (older admin recording): feature 009 (Decisions Q9).
- Analytics dashboards (feature 007); summary reports here are fixed tables, not configurable dashboards.
- Report template components editor with free layout: report settings choose parts and their order (FR-006-27), not a free canvas (Decisions Q4).

## Decisions (recommended options, approved by merge)

| # | Question | Decision |
|---|---|---|
| Q1 | One service for all three modules or one each? | One each: actions, reports, notifications (product.md modules; constitution: one module = one remote + one service). Each owns its schema and talks to the others by events (ADR-002). |
| Q2 | How does the reports service get an audit's full answers and photos without reading the audits schema? | The audits service offers one internal read of a submitted audit (answers, content, attachment links valid 10 minutes) as its own function, which only the reports function may invoke (IAM `lambda:InvokeFunction`, no public route, no token); reports calls it when `audit.submitted` arrives. Locally the same app answers on a local port. Events stay small (SNS limit 256 KB). |
| Q3 | PDF: made in the browser or on the server? | On the server (reports service), because emails need a file that exists without a browser. The PDF is drawn from the same report model as the screen. The library is chosen in research (R3). |
| Q4 | Report templates: a free layout canvas or fixed parts? | Fixed parts with switches and order, logos and texts (what the recorded settings screen edits); a free canvas is out of scope. |
| Q5 | Report link in emails: sign-in required or a signed link? | A signed link valid 7 days, because distribution lists include people without accounts (recorded "email addresses"). The link reaches only that report's PDF. Recipients with accounts also see it in the product. |
| Q6 | Channels beyond email and in-app? | Email and in-app only. Push, WhatsApp, SMS, Slack and Teams need contracts and setup the product owner has not chosen; the channels screen shows only what works. |
| Q7 | Third parties: accounts or email codes? | Email codes (the recorded verification page): no Cognito user is made; the actions service issues a session limited to that email's actions in that tenant (FR-006-21). |
| Q8 | "Coming soon" pages (action schedules, API and webhooks, configuration health, automations)? | Not built here; they were concepts in the recordings, not working screens. Moved to feature 009 with the other demo-only modules. |
| Q9 | Group audit and person seen (older admin recording only)? | Feature 009; neither appears in the live or demo portal. |
| Q10 | Where do in-app notifications and broadcasts show? | In the host: a Notifications menu entry with an unread count, and a banner area above the module; the notifications remote owns the list and the settings screens. |
| Q11 | Email sending service? | Amazon SES in the deployment account, with bounce and complaint events into the delivery log; locally a file log like the fake identity's. The product owner sets SES up (runbook). |
| Q12 | Default action configuration on a new tenant? | One default configuration: manual raise, priorities High (due in 1 day), Medium (3 days, default), Low (7 days), photo evidence optional, root cause and resolution summary required, reopen by Full users, extensions on with Full users as approvers, repeat detection off. |
