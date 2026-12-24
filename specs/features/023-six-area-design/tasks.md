# 023. Tasks

RPI phase 2 output. Follow in order; one pull request per task; every task test first. Each module a task touches raises its patch version (012).

Board: epic #496, feature #626. Stories: #627 (menu; T1, T2), #628 (one look on every screen; T1, T4 to T11), #629 (audit strip; T3 and the strip in T5 to T7 and T9).

| # | Task | FR / AC | Files | Done when | Status |
|---|---|---|---|---|---|
| T1 | Type, colours and kit styles | FR-023-06; AC-023-06 | ui-kit `tokens.css`, `kit.css`, contrast tests; host `fonts.css`; `screen-standards.md` | Contrast tests pass in both themes; fonts within 110 KB; full visual suite looked at | done |
| T2 | Six-area menu: rail, page column, phone bar, breadcrumb, palette | FR-023-01 to 05, 10; AC-023-01 to 04, 07 | ui-kit `layout/`; host `menu/areas.ts`, `menu.ts`, `HostShell.tsx`, `CommandPalette.tsx`; `remote.json` of audits, schedules, workflows, media, forms; e2e helpers | Every listed page is in exactly one area; AC tests and axe pass; host within 184 KB | done |
| T3 | Audit strip and `marks` | FR-023-07, 08; AC-023-05 | audits service, shared checklist, ui-kit `AuditStrip`, audits list; tests | AC-023-05 passes; a cross-tenant test covers `marks`; list timing recorded | done |
| T4 | Getting in and Today screens | FR-023-09 | host sign-in and account pages, analytics Brief, actions Mine, notifications Mine, copilot | Each screen matches its wireframe's order; suites pass | in progress |
| T5 | Audits screens: start, run, report, groups, schedules, approvals, media | FR-023-04, 07, 09 | audits, schedules, workflows, media remotes | As T4; the area bar is hidden in a run | in progress |
| T6 | Report outputs: summary reports, report settings, report PDF | FR-023-07, 09 | reports remote and service | As T4; the PDF holds the same content as before | in progress |
| T7 | Actions screens | FR-023-07, 09 | actions remote | As T4 | in progress |
| T8 | Checklists screens, with a Guides index | FR-023-09 | forms and workflows remotes | As T4 | in progress |
| T9 | Insights screens; `Instrument` removed | FR-023-07, 09 | analytics remote, ui-kit | As T4; no use of `Instrument` is left | in progress |
| T10 | Setup screens | FR-023-09 | configuration and notifications remotes, copilot settings | As T4 | in progress |
| T11 | End to end, visual suite and docs | all; AC-023-06, 07 | `web/e2e/tests`, README, `screen-coverage.md` | Full suites pass at five widths in both themes | in progress |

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
- 24-12-2026, T4 to T10: every screen has the new menu, colours, font and shared parts. The screens rebuilt to their wireframes are sign-in, the audits list, run, view and groups, the report, actions, the checklist library and builder, the Brief and Performance, schedules and media. The Setup, notification and settings screens keep their layout until they are compared with their wireframes one by one (#628).
