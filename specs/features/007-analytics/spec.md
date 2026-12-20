# 007. Analytics and dashboards

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1); open questions take the recommended option and are listed in Decisions for the product owner's later review |
| Phase | 4 |
| Depends on | 001 (host, UI kit, shared service package, infrastructure), 002 (companies, locations, location tags and custom fields, users, access), 003 (checklists and content model), 004 (occurrences), 005 (audits, scores, failed answers), 006 (actions, reports, the event consumers) |
| Business spec | [product.md](../../product.md) Analytics module. Recorded screens: the analytics recording (Analytics dashboard with the Question, Answered, Score, Comments table; Summary with Export; Trends with Choice Pattern and Choice Text, chart and table views; Performance with Date and Previous; Performance analysis by Auditors; Action plan with Location, Audit Date, Status, Assignee, Priority, Due Date, Delayed by, Req Due Date, Take Action, Download, Link, Priority filter, Show Only and Resend Email; Incident summary and Incident dashboard with Category, Severity, Locations, Initial Classification, Incident Template, Reporters, Status; Smart search with Select Filter, Condition, Add Filter, Clear; Dynamic search with Sections, Search Property, Search By; Export page with Report Type and Report List, View and Export; Data export run report; Analytics settings with In Progress, Submitted, Approved, Rejected; every page filters by Company, Audit Name, Location, Auto Fail, Custom Fields and a date calendar); live portal `screens/output-live/mapping/` Home ("Overview of performance and activities across your account", Start Audit, and the dashboard shape: audits summary, score summary, score trend, checklist scores, locations needing attention, top failures); demo portal Home (my upcoming schedules and my actions); admin recording menu Insights with Audits, Actions, Schedules, Locations, and "Build your Dashboard". |
| Rules used | none |
| Remote / service | web/remotes/analytics, services/analytics (new); services/forms and services/shared (checklist kind and incident question roles); services/audits (internal reads for backfill); services/schedules (internal occurrence summary); services/platform (catalogue row, internal location lookup); services/actions (manual reminder); web/host (home page loads the analytics home) |

## Why

Audits, actions and schedules produce a lot of results. One audit tells a site manager what went wrong today; analytics tells an operations or quality manager where things go wrong again and again, which sites slip, which questions fail most, which auditors find what, and whether actions get closed on time. Without it, managers export lists and build their own spreadsheets, and the data that would justify a change is never looked at.

## Users and goals

| Persona | Goal |
|---|---|
| Quality or operations manager (Full) | See scores, failures, trends and action follow-up across every company and location in scope; compare periods; export data |
| Area or site manager (Full or Lite) | See how their own locations do, which questions fail and which actions are late |
| Auditor (Lite) | See their own upcoming work and open actions on the home page |
| Health and safety lead (Full) | See incidents by category, severity, location and classification |
| Guest | Read dashboards for the data shared with them |

## User stories

- **US-007-01** As any user, I want a home page that shows my upcoming audits, my open actions and a summary of results in my scope, so that I know what needs me today.
- **US-007-02** As a user, I want to choose and order the panels on my home page, so that it shows what matters to me.
- **US-007-03** As a manager, I want an analytics dashboard of every question with how often it was answered, its average score and its comments, so that I can see which questions fail.
- **US-007-04** As a manager, I want a summary by checklist, location and company with an export, so that I can report results.
- **US-007-05** As a manager, I want trends of answer choices over time, so that I can see whether a problem is growing or fading.
- **US-007-06** As a manager, I want to compare a period with the previous one, so that I can see improvement.
- **US-007-07** As a manager, I want results by auditor, so that I can see differences in how audits are done.
- **US-007-08** As a manager, I want a list of actions with how late each is, with a way to remind the assignee and open the action or the report, so that I can chase late work.
- **US-007-09** As a health and safety lead, I want incidents counted by category, severity, location and classification, so that I can see where incidents happen.
- **US-007-10** As a manager, I want to search audit results by several conditions and find answers by question and value, so that I can answer one-off questions.
- **US-007-11** As a manager, I want to export audit results, answers or actions for a filter, so that I can use the data elsewhere.
- **US-007-12** As an administrator, I want to choose whether audits still in progress count in analytics, so that figures match how we work.
- **US-007-13** As a manager, I want insight pages for audits, actions, schedules and locations, so that each area has a clear overview.

## Functional requirements

### Filters (every analytics page)

- **FR-007-01** Every analytics page has one filter bar: date range (audit date, a calendar with Today; default the last 30 days), company, checklist (the recording's "Audit Name"), location, location tags, location custom field values, and "Failed only" (the recording's "Auto Fail": only audits with at least one failed answer). Each list filter offers search and All. Apply runs the filter; Reset returns to the defaults.
- **FR-007-02** Filters are kept in the page address, so a filtered page can be bookmarked and shared, and back and forward work.
- **FR-007-03** Results are always limited to the user's access scope (companies, locations, checklists, departments, checklist tags; union per dimension; empty means no restriction), on the server, whatever the filter says.
- **FR-007-04** Dates are audit dates in the location's own time zone (the date the audit belongs to), as stored by 005. Periods are whole days.
- **FR-007-05** When the analytics settings exclude audits in progress (the default), only submitted audits count. When they include them, in progress audits count in volume figures but never in scores.

### Home

- **FR-007-06** The home page (the host's `/`) shows, in this order by default: Start audit; My upcoming audits (the next 7 days of occurrences assigned to me, from 004, with a link to start or continue); My open actions (from 006, overdue first, with a link); Audits summary (total, completed, in progress, missed, scheduled, and the change against the previous period of the same length); Score summary (average score, change against the previous period, and counts above 90, 70 to 89, below 70, and locations not audited); Score trend (average score and completed audits by month for the last 12 months); Checklist scores (average per checklist, lowest first); Locations needing attention (the lowest average scores, at most 10); Top failures (the questions failed most often, at most 10).
- **FR-007-07** "Customise" lets a user hide, show and reorder home panels; the layout is saved per user and per tenant. "Reset layout" restores the default. Panels the user may not see (for example actions without action access) are never offered.
- **FR-007-08** Every home figure links to the analytics page that explains it with the same filter (for example Top failures opens the analytics dashboard filtered to failed answers).

### Analytics dashboard

- **FR-007-09** A table of questions for the filter: question text, section, checklist, times answered, times failed, failure rate, average score (where scored), and comment count. Sorted by failure rate by default; every column sorts; paging on the server.
- **FR-007-10** Opening a question shows its answer distribution (each choice with its count and share, drawn as a bar chart with the numbers also shown as text) and its comments, newest first, each with the audit report number, location and date, linked to the audit.

### Summary

- **FR-007-11** Summary groups audits by company, location or checklist (a choice): audits completed, average score, lowest and highest score, failed answers, and the rating bands. A total row. Export downloads the same table as CSV.

### Trends

- **FR-007-12** Trends shows how often answer choices were picked per week or per month (a choice) for the filter. "Choice pattern" limits to All, Failed, Passed or Not applicable choices; "Choice text" limits to choices whose label contains the text. Chart view (a line per choice, at most 10, the rest grouped as Other) and table view (one row per choice and period).

### Performance

- **FR-007-13** Performance compares the chosen period with the previous period of the same length ("Previous"): per location (or checklist or company, a choice) the audits completed, average score and failed answers for both periods and the change, with a rising or falling marker that also has text.
- **FR-007-14** Performance analysis groups by auditor: audits completed, average score, average failed answers per audit, average duration from start to submit, and share of audits submitted on the scheduled day. An "Auditors" filter limits the auditors.

### Action plan analytics

- **FR-007-15** A list of actions for the filter (plus assignee, priority and "Show only": Overdue, Due this week, Open, Closed): number, title, location, audit date, status, assignees, priority, due date, "Delayed by" (days past due, blank when not late), requested due date (from a pending extension), and links to take action (opens the action in the actions module), download (the audit report PDF from 006) and copy link.
- **FR-007-16** Counts above the list: open, in progress, submitted, overdue, rejected, closed, and average days to close.
- **FR-007-17** "Resend email" on one or more selected actions sends the assignment reminder again through the actions service (FR-007-36); at most once per action per hour, and the page says which were sent and which were skipped and why.

### Incidents

- **FR-007-18** A checklist can be marked as an incident form (FR-007-34). Its audits are incidents: the reporter is the auditor, the template is the checklist, the status is the audit status.
- **FR-007-19** Incident dashboard: for the filter (plus incident form, reporter and status), counts by category, by severity, by location and by initial classification, each as a bar chart with a table of the same numbers; and a list of incidents (report number, date, location, category, severity, classification, reporter, status) with a link to each. Selecting a bar filters the list.
- **FR-007-20** Incident summary: the same counts grouped by company or location tag (the recording's Sector and Region are location tags or hierarchy levels in GetAudits), with Reset.

### Search

- **FR-007-21** Smart search finds audits by conditions: Add filter picks a field (score, rating, failed answers count, checklist, location, auditor, audit date, report number, status), a condition (equals, not equal, greater than, less than, between, contains, is empty) and a value; conditions combine with AND; Clear removes them. Results list audits with report number, checklist, location, date, auditor and score, linked to each audit.
- **FR-007-22** Dynamic search finds answers: choose a checklist, then optionally sections, then a question ("Search property") and a value or text ("Search by"); results list each matching answer with its audit, location, date and comment.

### Export

- **FR-007-23** Export page: choose a report type (Audit results, Answers, Actions, Incidents) and press View to see the first 100 rows, or Export to download CSV for the whole filter. Up to 50,000 rows per export; above that the page asks the user to narrow the filter. Each export writes the activity log.
- **FR-007-24** CSV files follow 006's export rules (UTF-8 with a byte order mark, dates in ISO form with the location's time zone, values that start with `=`, `+`, `-` or `@` made safe).

### Insights

- **FR-007-25** Audit insights: audits completed and average score by week for the period, by company, and by checklist; rating bands; the share of failed audits.
- **FR-007-26** Action insights: actions raised and closed by week, open and overdue by priority, average days to close by priority, repeat actions (006 repeat detection), and the 10 locations with the most open actions.
- **FR-007-27** Schedule insights: for the period, occurrences planned, completed on time, completed late, missed and skipped, the completion rate by location and by checklist, and the 10 locations with the most missed occurrences.
- **FR-007-28** Location insights: every location in scope with audits completed, average score, last audit date, open actions and missed occurrences; locations not audited in the period are listed first.

### Settings

- **FR-007-29** Analytics settings (full access): include audits in progress in volume figures (default off). Approved and Rejected appear when 009 workflow and approvals adds those statuses. Changes write the activity log and apply on the next page load.

### Data

- **FR-007-30** The analytics service keeps its own copy of what it needs (ADR-002): a row per submitted audit, a row per answer, a row per action, built from `audit.started`, `audit.submitted`, `audit.reopened`, `audit.archived` and `action.changed`, and the submitted audit's answers read once through the audits internal function. A reopened or archived audit leaves analytics until it is submitted again or restored.
- **FR-007-31** Schedule figures come from the schedules service through an internal function at the time the page asks (FR-007-37); analytics keeps no copy of occurrences.
- **FR-007-32** Location tags and the list of locations (for "not audited") come from the platform internal function (FR-007-38); custom field answers come from the audit facts.
- **FR-007-33** A backfill command loads every submitted audit and every action that existed before analytics was turned on, per tenant, safely repeatable.

### Changes to other modules

- **FR-007-34** Forms (003): a checklist has a kind, Audit (default) or Incident. In an incident checklist, a single choice or dropdown question can carry an incident role: Category, Severity or Initial classification (one question per role). The builder shows the kind on the checklist settings and the role on such questions. Publishing an incident checklist with no Category question is refused with a clear message.
- **FR-007-35** Audits (005): an internal function lists submitted audit ids per tenant in pages, for the backfill.
- **FR-007-36** Actions (006): a reminder endpoint resends the assignment email to an action's assignees, at most once per hour per action, writing the activity log.
- **FR-007-37** Schedules (004): an internal function returns occurrence counts (planned, completed on time, completed late, missed, skipped) grouped by location or checklist and by day, week or month, for a tenant and period, and each user's next occurrences.
- **FR-007-38** Platform (002): an internal function returns a tenant's locations with company, tags and status, filtered by ids or tags. (Custom field values are answers on audits, not location data; changed in T6.)

### Access

- **FR-007-39** A new catalogue row `feat:analytics` replaces the coming soon Dashboards row: read for Full, Lite and Guest (ceiling), with extras `export` (Full only) and the full level for settings. Analytics results are cut to the user's scope; action figures need action access and schedule figures need schedule access, else those panels and pages are hidden.
- **FR-007-40** The analytics service gets access grants with the analytics row and the company, location, checklist, department and checklist tag dimensions (ADR-005).

## Business rules

- **BR-007-01** Scores in analytics are the scores 005 calculated at submit; analytics never re-scores.
- **BR-007-02** An answer counts as failed when 005 marked its choice failed. Not applicable answers count as answered but not in averages or failure rates.
- **BR-007-03** Average score is the mean of audit percentages, not of points.
- **BR-007-04** An action is overdue when it is not closed and its due date has passed in the location's time zone. "Delayed by" counts whole days.
- **BR-007-05** A location is "not audited" in a period when it is active, in scope and has no submitted audit with an audit date in the period.
- **BR-007-06** Analytics pages and exports never claim compliance or certification (constitution).
- **BR-007-07** Charts always show their numbers as text or in a table too; colour is never the only signal (WCAG 2.2 AA).

## Data

New schema `analytics` (service-owned, forced row-level security on every table):

| Table | Holds |
|---|---|
| `audit_facts` | one row per submitted audit: ids and names of company, location, checklist, version, departments, auditor; audit date, time zone, started and submitted times, scheduled occurrence and its start, percentage, score, maximum, rating, failed count, checklist kind, incident category, severity and classification (labels and option ids), status |
| `answer_facts` | one row per answered question: audit id, question id, text, section id and title, question type, chosen option ids and labels, text or number value (trimmed to 500 characters), score and maximum, failed, not applicable, comment text |
| `action_facts` | one row per action: number, title, status, priority, due date, time zone, company, location, checklist, audit and report number, question, assignees, raised and closed times, repeat flag, pending extension date, archived |
| `dashboard_layouts` | per user: ordered list of home panels and hidden panels |
| `settings` | per tenant: include in progress |
| `processed_events` | event ids applied once (shared consumer) |

## Outputs

- The analytics remote: Home (exposed for the host), Analytics dashboard, Summary, Trends, Performance, Performance analysis, Action plan, Incident dashboard, Incident summary, Smart search, Dynamic search, Export, Insights (audits, actions, schedules, locations), Settings.
- CSV exports per FR-007-23.

## Acceptance criteria

- **AC-007-01** Given two submitted audits at two locations in scope and one at a location out of scope, when a Lite user with that scope opens Summary by location, then only the two in scope appear and the total row counts two.
- **AC-007-02** Given a question failed in 3 of 4 audits, when the analytics dashboard is opened for that checklist, then the question shows answered 4, failed 3, failure rate 75%, and its comments link to their audits.
- **AC-007-03** Given an audit is reopened, when analytics pages reload, then it no longer counts; when it is submitted again, it counts once with the new score.
- **AC-007-04** Given an action due yesterday and not closed, when the action plan page opens, then it shows "Delayed by 1 day" in the Overdue count; Resend email sends one email, and a second press within the hour is skipped with the reason.
- **AC-007-05** Given an incident checklist with Category and Severity questions and three submitted incidents, when the incident dashboard opens, then the category and severity counts match, and selecting a category bar filters the list.
- **AC-007-06** Given a period with 10 planned occurrences, 6 completed on time, 1 late, 2 missed and 1 skipped, when schedule insights open for that period, then those counts and a 70% completion rate show.
- **AC-007-07** Given a user hides two home panels and moves one, when they sign in again, then the layout is kept; Reset layout restores the default.
- **AC-007-08** Given a filter matching 120 audits, when Export Audit results runs, then the CSV has 120 rows plus a header, opens in a spreadsheet with the right characters, and a value starting with `=` is made safe.
- **AC-007-09** Given a tenant A user, when any analytics endpoint is called with tenant B ids, then nothing from tenant B is returned (cross-tenant test for every table and endpoint).
- **AC-007-10** Given submitted audits that existed before analytics was deployed, when the backfill runs twice, then each audit and action appears once.
- **AC-007-11** Every analytics page passes an automated accessibility check with no serious or critical issues, and every chart has a table or text with the same numbers.
- **AC-007-12** Given analytics settings include audits in progress, when Summary loads, then in progress audits count in audits completed figures labelled "in progress" but not in average score.

## Out of scope

- Embedding a third-party BI tool: the recordings call one, but its pages did not render and GetAudits builds its own pages (Decision Q1).
- Copilot (AI assistant) (Decision Q2).
- Role switching (Decision Q4) and the help menu.
- Management view, approvals statuses and group audit or person seen: feature 009.
- Scheduled email of analytics (006 distribution covers report emails).

## Decisions (recommended options, approved by merge)

| # | Question | Decision |
|---|---|---|
| Q1 | The recorded Insights and Analytics menus load a third-party BI tool (token endpoints) whose pages did not render. Embed one or build our own? | Build our own pages on GetAudits data. No new licence, no data leaves our AWS account, and tenant isolation stays in our database. |
| Q2 | Copilot (AI assistant) was listed under 007 with a clarification mark. | Not in 007. Product owner, 20-12-2026: AI uses Amazon Bedrock. Copilot becomes feature 010 (with Create with AI and Convert document from 003, and AI insights from 009), specified on its own with data handling rules; AI output is always labelled as a draft. |
| Q3 | Where do incidents come from? GetAudits has no incident module. | An incident is an audit of a checklist marked as an incident form, with Category, Severity and Initial classification questions (FR-007-34). One flow for capture, scoring, actions and reports. |
| Q4 | The recording has "Switch Role". | Not needed: a GetAudits user has one role (002 Q4). |
| Q5 | Person seen filter on the recorded dashboard. | Left to 009 with group audit and person seen (006 Q9). |
| Q6 | A new service or extend reports? | A new analytics service and remote (one module = one remote + one service). It consumes the same events as reports; reports keeps its 006 summaries. |
| Q7 | Copy occurrences into analytics? | No. Schedule figures come from a schedules internal function at read time (FR-007-37), because occurrences are many and change often. |
| Q8 | Export size. | Up to 50,000 rows, downloaded directly; larger filters are refused with advice to narrow them. A background export can come later if needed. |
| Q9 | Statuses in analytics settings (In Progress, Submitted, Approved, Rejected). | In progress and submitted now; approved and rejected arrive with 009 approvals. |
| Q10 | Charts library. | No library: SVG charts drawn in our own UI kit components, like the 006 report chart, to keep the remote under its size budget. |
| Q11 | "Reorder" screens in the recording show pages with panels collapsed. | Covered by the home page Customise (FR-007-07); analytics pages keep a fixed layout with a collapsible filter bar. |
