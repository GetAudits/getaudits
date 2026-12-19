# 004. Research

RPI phase 1. Facts with sources for spec.md. No code.

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1) |
| Feature | 004 Schedules: recurring audits and their occurrences |

## Inputs read

- Live portal mapping `screens/output-live/mapping/operations-audits-and-inspections-schedules.json`: description "Plan recurring audits across companies, locations and checklists, then track every occurrence in a list, calendar or summary"; search "Search title, location, checklist or assignee"; columns Date, Timeframe, Company, Title, Location, Frequency, Checklist, Assignees, Status, Started; actions Archived schedules, Add schedule, status tabs In progress, To do, Due soon (with "About Due soon"), Missed, Completed, Skipped, Columns, List view, Calendar view, Summary view. APIs called: `/scg/schedule/api/v1/schedules/instances`, `.../instances/archived` (empty in the crawl), plus users, forms, checklists, business units and locations lists.
- Live entitlement response (key names only): `feat:schedules`, `feat:schedules_skip`, `feat:schedules_lock`, `feat:schedules_others`, `feat:schedules_calendar`, `feat:schedules_missed_status`, and `audit:webapp:scheduled`, `allowScheduled`.
- Demo portal mapping `screens/output-demo/mapping/operations-audits-and-inspections-schedules.json`: filters Date, Timeframe, Title, Company, Location, Department, Category, Frequency, Checklist, Assignees, Started By, Status, Started, Created by, Reason; default range "Next 14 days"; page sizes 10, 15, 25, 50, 100; sample rows show date with weekday, window "07:00 - 09:30" and "22:00 - 04:00 (+1d)", frequencies Daily, Weekly, Monthly, assignees with "(any)" or "(each)", statuses To do, Not started; row menu View schedule, Activity log, Edit this event, Edit this and following events, Clone and edit, Reassign, Skip with reason, Lock schedule, Archive. New schedule overlay: steps 1 Details, 2 Configuration, 3 Reminders and access, 4 Review; links "How do time zones work?" and "How do schedules work?"; Company, Title ("Auto-generated from frequency, checklist and date. Edit it to customise the name.", example "Weekly - Fire Safety - Mon 09:00"), Category ("e.g. Food Safety"), Description ("Optional context for the auditor"); "Choose what gets audited": Locations "By tag" or "Individual locations" with Select all and location tags shown per row; Checklists "Checklists come from Template Builder", "By department" or "Individual checklists" with status and version shown; Assignees "Search users or tags", checkbox "Only create for users responsible for each location". Steps 2 to 4 were not opened in the crawl.
- Older admin recording `schedule-*.json` screens: Download Template, Import (Beta), Create Schedule with Schedule Title, Schedule Category (Optional), Description; list columns Title, Where, Who, When, Status, Enabled; filters by site, user, start and end date, status (Scheduled, In Progress).
- This repository: 002 `features.py` (`feat:schedules` coming soon, Lite and Guest off), 002 spec FR-002-23 (extra capabilities per row, not built yet), screen coverage note (capabilities arrive with 004 and 005), 003 access grants (ADR-005) and the forms published-checklists endpoint (FR-003-35), `services/shared` time helpers.

## Questions to answer

| # | Question | Answer | Source | Confidence |
|---|---|---|---|---|
| R1 | What does a schedule list row show? | Date with weekday, time window (with "(+1d)" when it ends the next day), company, title, location, frequency, checklist, assignees with mode, status, started state. | live and demo mappings | High |
| R2 | Which statuses and how many? | In progress, To do, Due soon, Missed, Completed, Skipped as tabs with counts; Started column "Not started". The meaning of Due soon has its own explanation link; its text was not captured. | live and demo mappings | High for names; Medium for Due soon rule (spec Q6) |
| R3 | What can be done to one occurrence or a series? | View, Activity log, Edit this event, Edit this and following events, Clone and edit, Reassign, Skip with reason, Lock schedule, Archive. | demo row menu | High |
| R4 | Which capabilities exist? | Skip, lock, others (see other people's schedules), calendar, missed status, as separate recorded keys. | live entitlement response | High for names; Medium for exact meaning |
| R5 | What is chosen when creating? | Company, title, category, description, locations (by tag or individual), checklists (by department or individual), assignees (users or tags), responsible-only option; steps 2 and 3 not captured. | demo New schedule overlay; admin Create Schedule | High for step 1; Low for steps 2 and 3 (spec Q1) |
| R6 | Assignment modes | "(any)" and "(each)" after assignee names: one occurrence any listed person can do, or one per person. | demo sample rows | Medium |
| R7 | Bulk creation | Download Template and Import (Beta) in the admin recording. | admin `schedule.json` | High for presence; columns not captured |
| R8 | Recurrence rules and time zones | Python's `zoneinfo` handles daylight saving: a wall time is built with `datetime.combine(date, time, tzinfo=ZoneInfo(tz))`; a nonexistent time is detected by a round trip through UTC (the local time comes back different), an ambiguous one by `fold` (0 is the first). No new package is needed; recurrence (daily, weekly weekdays, monthly day or nth weekday, yearly, interval, until or count) is a small, testable function. | Python docs: `zoneinfo`, `datetime` fold (PEP 495) | High |
| R9 | How do services learn of audit starts and submits? | ADR-002 rule 2: through an outbox and a queue, not calls during a change. No outbox exists yet; feature 005 adds it on the producing side. 004 adds an idempotent handler for `audit.started` and `audit.submitted` that the queue consumer calls. | ADR-002; this repository | High |
| R10 | Daily extension of occurrences | 001 infrastructure has a Lambda per service; an EventBridge schedule rule can invoke a function daily. | 001 plan (infra); AWS EventBridge Scheduler docs | High for the mechanism; AWS-only check |
