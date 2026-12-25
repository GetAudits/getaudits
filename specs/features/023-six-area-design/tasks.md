# 023. Tasks

RPI phase 2 output. Follow in order; one pull request per task; every task test first. Each module a task touches raises its patch version (012).

Board: epic #496, feature #626. Stories: #627 (menu; T1, T2), #628 (one look on every screen; T1, T4 to T11), #629 (audit strip; T3 and the strip in T5 to T7 and T9).

| # | Task | FR / AC | Files | Done when | Status |
|---|---|---|---|---|---|
| T1 | Type, colours and kit styles | FR-023-06; AC-023-06 | ui-kit `tokens.css`, `kit.css`, contrast tests; host `fonts.css`; `screen-standards.md` | Contrast tests pass in both themes; fonts within 110 KB; full visual suite looked at | done |
| T2 | Six-area menu: rail, page column, phone bar, breadcrumb, palette | FR-023-01 to 05, 10; AC-023-01 to 04, 07 | ui-kit `layout/`; host `menu/areas.ts`, `menu.ts`, `HostShell.tsx`, `CommandPalette.tsx`; `remote.json` of audits, schedules, workflows, media, forms; e2e helpers | Every listed page is in exactly one area; AC tests and axe pass; host within 184 KB | done |
| T3 | Audit strip and `marks` | FR-023-07, 08; AC-023-05 | audits service, shared checklist, ui-kit `AuditStrip`, audits list; tests | AC-023-05 passes; a cross-tenant test covers `marks`; list timing recorded | done |
| T4 | Getting in and Today screens | FR-023-09 | host sign-in and account pages, analytics Brief, actions Mine, notifications Mine, copilot | Each screen matches its wireframe's order; suites pass | done |
| T5 | Audits screens: start, run, report, groups, schedules, approvals, media | FR-023-04, 07, 09 | audits, schedules, workflows, media remotes | As T4; the area bar is hidden in a run | done |
| T6 | Report outputs: summary reports, report settings, report PDF | FR-023-07, 09 | reports remote and service | As T4; the PDF holds the same content as before | done |
| T7 | Actions screens | FR-023-07, 09 | actions remote | As T4 | done |
| T8 | Checklists screens, with a Guides index | FR-023-09 | forms and workflows remotes | As T4 | done |
| T9 | Insights screens; `Instrument` removed | FR-023-07, 09 | analytics remote, ui-kit | As T4; no use of `Instrument` is left | done |
| T10 | Setup screens | FR-023-09 | configuration and notifications remotes, copilot settings | As T4 | done |
| T11 | End to end, visual suite and docs | all; AC-023-06, 07 | `web/e2e/tests`, README, `screen-coverage.md` | Full suites pass at five widths in both themes | done |

## Implementation log

- 24-12-2026: spec, research, plan and tasks written together (constitution amendment 1) from the accepted wireframes.
- 24-12-2026: T1 to T10 built together in one working copy, not one pull request each, so every screen could be looked at in the new look at once.
- 24-12-2026, T1: tokens are `--ga-color-mark`, `--ga-color-mark-fail` and `--ga-color-mark-na`, with `--ga-color-sidebar-mark*` for the navy sign-in panel. There is no `--ga-color-fail`.
- 24-12-2026, T2: the brand sits on the rail. The menu names of pages live in the host area map. The host went 1.8 KB over its budget, so the signed-in frame (`HostShell`) is now its own chunk, fetched while the session loads; the host is 183.8 of 184 KB and the first load 217.2 of 220 KB.
- 24-12-2026, T3: `.` in `marks` separates each question group, sub-sections included. Group runs return `marks` for each audit. `Instrument` is replaced by `Score` (with `marks`) for one audit and `ScoreBar` for a score over many.
- 24-12-2026, T4: the sign-in panel holds one audit strip and one line of text. It replaces the points, steps and looping example of 020 (FR-020-02).
- 24-12-2026, T5: the audits list hides company, version, department and updated by default; the column chooser brings them back. Answers no longer show the name of their colour.
- 24-12-2026, T6: the report PDF draws the strip in place of the ring; the rest of its content is unchanged.
- 24-12-2026, T8: "Template builder" is now "Checklist builder", and "My forms" and "Archived forms" are "My checklists" and "Archived checklists".
- 24-12-2026, T4 to T10: every screen is compared with its wireframe and rebuilt where it differed: Setup, notifications, settings, workflows and approvals, media, starting an audit, schedules, import and billing. Shared parts are a row menu for two or more row actions, a status pill, joined switches for active and archived, settings sections and a save bar. Buttons that add a record say "Add".
- 24-12-2026, T5: starting an audit keeps a select for the location, not one card per location, because an account can have hundreds. Schedules keep their List view beside Calendar and Summary.
- 24-12-2026, T4 to T10: List and Grid (FR-023-11) are built into the kit `DataTable`, with `ViewSwitch` and `useListView` for the galleries.
- 24-12-2026, T1: charts, the stepper, the reorder list, the column chooser and the card are now a small workspace package, `web/packages/ui-parts`, bundled by the remotes that use them, so the host stays within 184 KB. It holds no kit code, so the kit still comes only from the host (`check-federation`). The tree view and CSV helpers moved to the configuration remote, their only user.
- 24-12-2026, T9: Insights is rebuilt (product owner request). Home leads with the average score, then charts by month, lowest locations and the user's actions; "Start audit" is a header button and the default panel order changed in the analytics service (saved layouts are kept). Summary shows each group's scores as one split bar. Dashboard leads with failed answers. Trends shows each answer's share as well as its count. Incidents, Action plan, Insights by module, Incident summary and Performance analysis follow the same pattern.
- 24-12-2026, T9: "Clear all" on an Insights page now stays cleared; before, the last filters came straight back.
- 24-12-2026, T9: the Dashboard no longer sorts by section or checklist, since both now sit under the question's name; the checklist filter does that job.
- 25-12-2026, T10: the configuration module's styles were loaded by four pages only, so Billing and Departments opened directly were unstyled; the module now loads them once, in `App.tsx`. Billing leads with the plan as large figures; its details form is in a dialog.
- 25-12-2026, T8: Get started shows its three ways in as columns under a strip, then "After that" and "Need something else?". The links under "After that" show only to those who can open them. My requests leads with the request, not its reference.
- 25-12-2026, T5: the schedule page lists the schedule's own dates (a week back, three months on), from the existing `scheduleId` filter; no API change.
- 25-12-2026, T11: browser tests follow the new layouts. Real faults they found and this change fixes: the media tabs widened the page on a phone, links in empty messages differed by colour only, and tag and chart buttons had names that did not match their text.
- 25-12-2026, T1 to T10: the build was split into 14 stacked review pull requests (#632 to #645) for CodeAnt. Fixes from that review: marks for not applicable and not answered reach 3:1; the open menu keeps the Tab key; the command palette scrolls to the chosen page; what sticks on a page stays below the header; the switch wraps on a phone; the media gallery's List and Grid switch sits outside the filters; the hierarchy tree always has a tab stop; exports made in the browser keep a formula behind spaces as text.
- 25-12-2026: the List and Grid switch (FR-023-11, AC-023-08) belongs to T1 (the kit) and T4 to T10 (each module), and the `ui-parts` package (plan A9) to T1. The Guides entry in the menu and its index page ship together, so no menu entry leads nowhere.
- 25-12-2026, T2: the menu styles are their own file, `ui-kit/menu.css`, loaded with the signed-in frame, which keeps the host at 183.5 KB of 184 KB. The header measures its height, so sticky parts stay below it when it wraps (CodeAnt, #647).
