# 004. Schedules: recurring audits and their occurrences

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1); open questions take the recommended option and are listed in Decisions for the product owner's later review |
| Phase | 2 |
| Depends on | 001 (host, UI kit, shared service package, infrastructure), 002 (locations, users, tags, departments, permission sets, feature catalogue row `feat:schedules`), 003 (published checklists, access grants ADR-005) |
| Business spec | [product.md](../../product.md) Schedules module. Recorded screens: live portal `screens/output-live/mapping/operations-audits-and-inspections-schedules.json` (list, columns, status tabs, views); live API shapes `screens/output-live/api/*schedule-api-v1-schedules-instances*.json` and the entitlement response (`feat:schedules`, `feat:schedules_skip`, `feat:schedules_lock`, `feat:schedules_others`, `feat:schedules_calendar`, `feat:schedules_missed_status`); demo portal `screens/output-demo/mapping/operations-audits-and-inspections-schedules.json` (filters, sample rows, row menu, archived view, New schedule step 1); older admin recording `schedule-*.json` screens (Download Template, Import, Create Schedule fields, status filter). |
| Rules used | none |
| Remote / service | web/remotes/schedules (new); services/schedules (new); services/platform (catalogue capabilities, grant dimensions); web/remotes/configuration (capabilities in the permission builder) |

## Why

A checklist only helps if someone runs it at the right place and time. Managers plan audits that repeat (daily opening checks, weekly hygiene sweeps, monthly safety audits) across many locations, and need to see at a glance what is due, what is running late, what was missed and what was skipped and why. Each planned occurrence is what an auditor opens to start an audit in feature 005, so schedules decide which audits happen.

## Users and goals

| Persona | Goal |
|---|---|
| Quality or compliance manager (Full) | Plan recurring audits across companies, locations and checklists; track every occurrence; skip, reassign, lock or change occurrences |
| Area manager (Full or Lite with others' schedules) | See and manage the schedules of the locations they look after |
| Auditor (Lite) | See the occurrences assigned to them, with their time windows |
| Guest | See occurrences assigned to them (read only) |

## User stories

- **US-004-01** As a manager, I want to create a schedule with a title, category, description, locations, checklists, assignees, a frequency and a time window, so that the right audits are planned without retyping them.
- **US-004-02** As a manager, I want each occurrence listed with date, time window, company, title, location, frequency, checklist, assignees, status and started state, so that I can track the plan.
- **US-004-03** As a manager, I want status tabs with counts (in progress, to do, due soon, missed, completed, skipped), so that I see what needs attention.
- **US-004-04** As a manager, I want list, calendar and summary views, so that I can read the plan in the way that suits the question.
- **US-004-05** As a manager, I want to change one occurrence, or this and the following ones, or clone a schedule, so that changes do not rewrite history.
- **US-004-06** As a manager with the right capability, I want to skip an occurrence with a reason, reassign it, or lock it, so that exceptions are recorded.
- **US-004-07** As a manager, I want to import many schedules from a spreadsheet template, so that a large rollout does not mean hundreds of forms.
- **US-004-08** As an auditor, I want to see only my occurrences unless I may see others', so that my list is short.

## Functional requirements

### Schedules (the plan)

| ID | Requirement |
|---|---|
| FR-004-01 | The system shall let a user with Create on Schedules create a schedule in four steps (Details; Configuration; Reminders and access; Review), as recorded. |
| FR-004-02 | Details shall hold company (required, defaulting to the host's selected company), title (required; suggested from frequency, checklist and start, editable), category (optional free text) and description (optional). |
| FR-004-03 | Details shall pick locations by tag or individually (only active locations of the chosen company in the user's scope), checklists by department or individually (only published checklists the user may see), and assignees as users or user tags. |
| FR-004-04 | Assignees shall work in one of two modes: **any** (one occurrence per location and checklist, which any assignee may start) or **each** (one occurrence per assignee). An option "Only create for users responsible for each location" shall limit assignees at each location to those responsible for it: the location is in their responsible locations (002 FR-002-09) and their schedules access covers it. |
| FR-004-05 | Configuration shall hold the frequency (once, daily, weekly on chosen weekdays, monthly on a day of the month or an nth weekday, yearly), an interval (every n days, weeks, months or years), a start date, an end (never, on a date, or after n occurrences), and a time window (start time and duration; a window may end on the next day, shown as "(+1d)"). |
| FR-004-06 | Times shall be wall clock times in each location's time zone; each occurrence shall be stored in UTC and shown in the location's time zone, with a "How do time zones work?" explanation. |
| FR-004-07 | Reminders and access shall hold a "due soon" lead time (default 24 hours, see Decisions), reminder lead times before start and before the window ends (sent by feature 006), whether occurrences are locked to their window by default, and whether a late start is allowed after the window ends (default no). |
| FR-004-08 | Review shall show what will be created: number of occurrences in the first 90 days, per location and checklist, and refuse to save a schedule that would create none. |
| FR-004-09 | The system shall create occurrences for the next 90 days on save and extend them each day, so that occurrences always exist 90 days ahead while the schedule runs. |
| FR-004-10 | A schedule shall be archived and restored, never deleted. Archiving removes its future to-do occurrences from the lists (kept for history); started, completed, missed and skipped occurrences stay. |
| FR-004-11 | Clone and edit shall open a new schedule prefilled from an existing one. |
| FR-004-12 | Each schedule shall have an activity log of create, edit, archive, restore, skip, reassign and lock. |

### Occurrences

| ID | Requirement |
|---|---|
| FR-004-13 | An occurrence shall have a status: **to do** (not started, window not over), **due soon** (to do and the window starts within the due soon lead time, or the window is open), **in progress** (an audit started), **completed** (the audit submitted), **missed** (window over and never started, unless late start is allowed and it is still within the late period), **skipped** (skipped with a reason). Due soon and missed are worked out from the time, not stored. |
| FR-004-14 | "Edit this event" shall change one to-do occurrence (date, window, assignees, checklist); "Edit this and following events" shall end the series at that occurrence and start a new schedule from it with the changes, keeping earlier occurrences unchanged. |
| FR-004-15 | Reassign shall change the assignees of one to-do occurrence (capability `schedule:portal:reassign`). |
| FR-004-16 | Skip with reason shall mark a to-do or missed occurrence as skipped with a required reason (capability `schedule:portal:skip`, recorded `feat:schedules_skip`). The reason shows in the list and can be filtered. |
| FR-004-17 | Lock schedule shall lock or unlock one occurrence so that its audit can only start inside its window (capability `schedule:portal:lock`, recorded `feat:schedules_lock`). |
| FR-004-18 | Started and completed states shall come from feature 005 through events (ADR-002 rule 2); until 005 ships, occurrences move only between to do, due soon, missed and skipped. The schedules service shall accept those events idempotently. |

### Views

| ID | Requirement |
|---|---|
| FR-004-19 | The list shall show columns Date, Timeframe, Company, Title, Location, Frequency, Checklist, Assignees (with "(any)" or "(each)"), Status and Started, with a Columns chooser, sorting, paging (10, 15, 25, 50, 100) and a search over title, location, checklist and assignee. |
| FR-004-20 | Filters shall cover date range (default next 14 days), timeframe, title, company, location, department, category, frequency, checklist, assignees, started by, status, started, created by and reason. |
| FR-004-21 | Status tabs shall show counts for the current filters: in progress, to do, due soon (with an "About due soon" explanation), missed, completed and skipped. |
| FR-004-22 | The calendar view shall show occurrences by month and week, coloured by status (capability recorded as `feat:schedules_calendar`; in this build it is part of View). |
| FR-004-23 | The summary view shall show counts by status per location, per checklist and per assignee for the date range. |
| FR-004-24 | Archived schedules shall be listed separately and restorable. |
| FR-004-25 | Without the others capability (`schedule:portal:others`, recorded `feat:schedules_others`), a user shall see and act on only occurrences assigned to them; with it, every occurrence in their scope. |

### Import

| ID | Requirement |
|---|---|
| FR-004-26 | The system shall offer a downloadable CSV template and import schedules from it, checking every row first and creating nothing if any row is invalid, with row-by-row errors. |

### Access

| ID | Requirement |
|---|---|
| FR-004-27 | The feature catalogue row `feat:schedules` shall be turned on with levels off, read, edit and full and licence ceilings Full: full, Lite: read, Guest: read (see Decisions), plus extra capabilities on the row: skip, lock, reassign, others. |
| FR-004-28 | The permission builder shall show a row's extra capabilities as checkboxes under the row; a capability needs at least read on the row and is capped by the licence tier (Lite: skip and others; Guest: none). |
| FR-004-29 | The schedules service shall check every request against the access grant: the schedule's company and locations must be in the user's scope, its checklists in the user's checklist selection. |

## Business rules

- **BR-004-01** An occurrence belongs to exactly one location and one checklist; a schedule with 3 locations and 2 checklists in "any" mode makes 6 occurrences per date.
- **BR-004-02** Wall clock times follow the location's time zone across daylight saving changes; a start time that does not exist on a change day moves forward to the first valid time; one that repeats uses the first.
- **BR-004-03** Changing a schedule changes only to-do occurrences that have not been edited one by one; started, completed, missed, skipped and individually edited occurrences keep their values.
- **BR-004-04** A skipped occurrence cannot be started; a locked one can only be started inside its window.
- **BR-004-05** A schedule with an end "after n occurrences" counts dates, not occurrences per location.
- **BR-004-06** Titles are suggested as "Frequency - Checklist - Day Time" (for example "Weekly - Fire Safety - Mon 09:00") until the user edits the title.

## Data

| Entity | Fields | Source |
|---|---|---|
| Schedule | id, tenant, company id, title, category, description, location ids and location tag ids, checklist ids and department ids, assignee user ids and user tag ids, assignee mode (any, each), responsible only flag, frequency rule (kind, interval, weekdays, month day or nth weekday, start date, end kind, end date or count), window start time and duration, due soon lead, reminder leads, lock by default, late start, status, timestamps, created by | demo New schedule step 1 fields; list columns; admin Create Schedule fields |
| Occurrence | id, schedule id, location id and name, company id and name, checklist id and name, assignee user ids, mode, window start and end (UTC), time zone, status (to do, in progress, completed, skipped), skip reason, locked, edited, audit id, started by, started at, completed at, archived | live `schedules/instances` endpoint name; demo list rows (date, timeframe with "(+1d)", assignees "(any)" and "(each)", status, started) |

Location, checklist and company names are copies kept with each occurrence for search and display, refreshed when the schedule is edited (see Decisions Q4).

## Outputs

- CSV template for import (columns listed in plan).
- Occurrence status for feature 005 (start an audit from an occurrence) and feature 007 (insights).

## Acceptance criteria

- **AC-004-01** Given a weekly schedule on Monday 09:00 for 2 hours at 2 locations with 1 checklist in "any" mode, when it is saved on a Wednesday, then each location has one occurrence every Monday for the next 90 days, shown as "09:00 - 11:00" in that location's time zone.
- **AC-004-02** Given a location in Europe/London and a daily 01:30 schedule, when the clocks change in March and October, then every occurrence starts at 01:30 local time, or at the first valid time when 01:30 does not exist.
- **AC-004-03** Given an occurrence whose window ended an hour ago and that was never started, when the list loads, then it shows as Missed and counts under the Missed tab.
- **AC-004-04** Given a user without the skip capability, when they try to skip an occurrence, then the server refuses with 403 and nothing changes; with it, a reason is required and the occurrence shows Skipped with the reason.
- **AC-004-05** Given a series with one occurrence edited individually, when the series' time is changed, then the edited occurrence keeps its own time and later unedited to-do occurrences move.
- **AC-004-06** Given "Edit this and following events" on the 5th occurrence, when saved, then occurrences 1 to 4 are unchanged, the old schedule ends before the 5th, and a new schedule holds the 5th onward.
- **AC-004-07** Given an auditor without the others capability, when they open Schedules, then they see only occurrences assigned to them.
- **AC-004-08** Given a CSV with one invalid row among ten, when imported, then nothing is created and the invalid row's errors are listed.
- **AC-004-09** Given a user limited to one company, when they create a schedule with a location of another company, then the server refuses with out_of_scope.
- **AC-004-10** Given a permission set with Schedules at read and the skip capability for a Lite tier, when saved, then it is accepted; with the lock capability for Lite, it is refused as above the tier.

## Out of scope

- Starting, running and submitting audits from an occurrence (feature 005); 004 accepts the started and completed events.
- Sending reminders and missed notifications (feature 006 notifications); 004 stores the reminder settings.
- Action plan schedules ("Tasks and actions > Schedules", recorded as Coming soon) belong to feature 006.
- Mobile app screens; the web screens work on a phone browser.
- The recorded "Dev Notes" overlay (demo only, empty).

## Decisions (recommended options, approved by merge)

| # | Question | Decision |
|---|---|---|
| Q1 | Steps 2 and 3 of New schedule were not captured. What do they hold? | Frequency, interval, start, end and window in step 2; due soon, reminders, lock and late start in step 3 (FR-004-05, FR-004-07), following the recorded list columns and capabilities. |
| Q2 | Store every occurrence or work them out on read? | Store occurrences 90 days ahead and extend daily (FR-004-09): status changes, skips, edits and audits need a row to point at. |
| Q3 | Licence ceilings for `feat:schedules`? | Full: full; Lite: read; Guest: read. Lite may also get skip and others (FR-004-28). Creating schedules is a manager task. |
| Q4 | The schedules service may not read locations, users or checklists (ADR-002). How are names, time zones and tag members known? | The remote sends the chosen locations (id, name, company, time zone), checklists (id, name) and resolved assignees (user ids per location) with the schedule; the service checks them against the access grant and keeps copies. Tag based picks are resolved when the schedule is saved or edited, not later (plan A6). |
| Q5 | Calendar and missed status were separate recorded capabilities. | Both are part of View in this build; missed status is always worked out (FR-004-13). |
| Q6 | Due soon lead time? | 24 hours by default, settable per schedule (FR-004-07). |
