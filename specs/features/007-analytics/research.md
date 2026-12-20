# 007. Research

RPI phase 1. Facts with sources for spec.md. No code.

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1) |
| Feature | 007 Analytics and dashboards |

## Inputs read

- The analytics recording (105 screens, 52 API paths), read through a digest of interface text and API path shapes only. Pages: analytics dashboard, summary, trends (chart and table), performance, performance analysis, action plan (with priority variants and "my actions"), incident summary, incident dashboard, smart search, dynamic search, export page, data export (run report), settings, and "reorder" variants of each page.
- Live portal `screens/output-live/mapping/` Home: title "Home", description "Overview of performance and activities across your account.", action Start Audit, and the dashboard API shape (`auditsSummary` with total, growth, completed, inProgress, missed, scheduled; `scoreSummary` with average, growth, above90, between70And89, below70, notAudited; `scoreTrend` by month with score and completed; `checklistScores`; `locationsNeedingAttention`; `topFailures`). Copilot page (title only, "Generate a fire safety inspection template", Attach File).
- Demo portal Home (tabs New and Reassigned, upcoming schedules with date, time, checklist, location and status, actions with number, due and overdue days, priority) and Management view (columns Manager, Region, Audits, Avg score, Overdue, Repeat failures, Satisfaction; tabs Management, Contracts, Benchmarking and compliance, AI insights).
- The admin recording: `navigation.json` (menu Insights with Audits, Actions, Schedules, Locations), `screens/route-insightslocations.json` (page shell only, no content), `screens/route-mydashboard-new-dashboard.json` (heading "Build your Dashboard", no content).
- This repository: `services/audits/src/getaudits_audits/routes/lifecycle.py` (`submitted_data`), `internal_app.py` (`submitted_audit`), `routes/audits.py` (`AUDIT_COLUMNS`); `services/actions/src/getaudits_actions/raising.py` (`event_data`, `send_changed`); `services/schedules/src/getaudits_schedules/notices.py` (`occurrence.changed` payload); `services/shared/src/getaudits_shared/events.py` (`ROUTES`), `checklist.py` (content model, `Option.failed`, `Option.na`); `services/reports` (consumer copies `audit_results` and `action_facts`, summary routes); `services/platform/src/getaudits_platform/features.py` (catalogue, `feat:dashboards` coming soon), `internal_app.py` (operations recipients, user, place, custom_fields, audience); `web/host/src/shell/pages.tsx` (`HomePage`).

## Questions to answer

| # | Question | Answer | Source | Confidence |
|---|---|---|---|---|
| R1 | What filters does every analytics page share? | Company, Audit Name (checklist), Location, Auto Fail, Custom Fields and a date calendar (Today, month and year pickers), with Apply; action plan adds Assignee, Priority, Show Only and Reset; dashboard adds Person seen and Switch Role; performance analysis adds Auditors; trends adds Choice Pattern and Choice Text; dynamic search adds Sections, Search Property, Search By. | analytics digest, every page's fields | High |
| R2 | What does the analytics dashboard table show? | Columns Question, Answered, Score, Comments. | `analytics-dashboard*` screens | High |
| R3 | What does the action plan list show? | Columns #, Location, Audit Date, Status, Assignee, Priority, Due Date, Delayed by, Req Due Date, Take Action, Download, Link; buttons Apply, Reset, Resend Email; priority filter All, Low, Medium, High. | `route-analytics-actionplan*` | High |
| R4 | What do the incident pages show? | Headings Category, Severity, Location or Locations, Sector, Region, Initial Classification, "List- Select for more details"; filters Company, Category, Incident Template, Location, Reporters, Status. | `route-analytics-incident-summary`, `route-analytics-incidentdashboard*` | High |
| R5 | What does smart search do? | Select Filter, Condition, Add Filter, Clear, Search, over the shared filters. The recording does not list the filter fields or conditions. | `route-analytics-smartsearch*` | Medium (fields chosen in the spec) |
| R6 | What does export offer? | Report Type and Report List with View and Export; data export "run report" with View, Export, Back. The recorded lists of report types were empty. | `route-analytics-export-page*`, `route-analytics-dataexport*` | Medium (types chosen in the spec) |
| R7 | What are the analytics settings? | Four status checkboxes: In Progress, Submitted, Approved, Rejected. | `route-analytics-settings*` | High |
| R8 | What do the recorded Insights pages and analytics menu load? | Token endpoints for a third-party BI tool (`/analytics/api/auth/...-token/{id}`, a session check, a flag for it); the Insights pages show only the shell. The content is not recorded. | analytics API paths; `route-insightslocations.json` | High |
| R9 | What does the home dashboard compute? | Audits summary with growth, score summary with bands 90 and above, 70 to 89, below 70 and not audited, score trend by month, checklist scores, locations needing attention, top failures. | live Home API shape | High |
| R10 | Does `audit.submitted` carry answers? | No. It carries ids, names, scores, rating, failed question ids and texts, departments, auditor and dates (event size limit, 006 R5). Answers come from the audits internal function `submitted_audit`, which refuses unsubmitted or archived audits and other tenants. | `lifecycle.py` `submitted_data`, `internal_app.py` | High |
| R11 | Do audits record start time and the scheduled occurrence? | Yes: `started_at`, `submitted_at`, `occurrence_id`, `audit_date`, `time_zone`. | `AUDIT_COLUMNS` | High |
| R12 | Does `action.changed` carry what analytics needs? | Number, title, status, archived, source, type, priority, due date, time zone, company, location, checklist, audit and report number, question, raised by, repeat of, assignees, change and actor. Not carried: the time it was raised and closed, and a pending extension's requested date. | `raising.py` `event_data`, `send_changed` | High |
| R13 | Can analytics read schedules now? | No internal function exists in schedules; `occurrence.changed` is sent only for skip, missed and completed changes, not for every planned occurrence. | `services/schedules`, `notices.py` | High |
| R14 | Can analytics read locations with tags and custom fields? | The platform internal app has `place` (one location) and `custom_fields`, not a filtered list of locations. | platform `internal_app.py` | High |
| R15 | How do incidents fit the content model? | The content model has no checklist kind or question role. Choice options already carry `failed` and `na`. | `checklist.py` | High |
| R16 | How does the 006 report draw charts? | Plain SVG in the reports remote, no chart library. | `web/remotes/reports` | High |

## Not found in the recordings

- The fields and conditions of smart search, and the report types of the export page (lists were empty): chosen in the spec from the data GetAudits holds.
- The content of the Insights pages and "Build your Dashboard" (third-party BI frames that did not render): designed in the spec from the home dashboard shape and the data of 004 to 006.
- What Sector and Region mean: read as location tags or hierarchy levels, which 002 already provides.
- Copilot behaviour beyond its title.
