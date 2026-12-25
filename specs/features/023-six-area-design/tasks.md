# 023. Tasks

RPI phase 2 output. Every task test first. Delivered as a series of small pull requests (product owner, 25-12-2026): the services, the shared parts, the new look with the menu, then one per module. Each module a task touches raises its patch version (012).

Board: epic #496, feature #626. Stories: #627 (menu; T1, T2), #628 (one look on every screen; T1, T4 to T11), #629 (audit strip; T3 and the strip in T5 to T7 and T9).

| # | Task | FR / AC | Files | Done when | Status |
|---|---|---|---|---|---|
| T1 | Type, colours and kit styles | FR-023-06; AC-023-06 | ui-kit `tokens.css`, `kit.css`, contrast tests; host `fonts.css`; `screen-standards.md` | Contrast tests pass in both themes; fonts within 110 KB; full visual suite looked at | todo |
| T2 | Six-area menu: rail, page column, phone bar, breadcrumb, palette | FR-023-01 to 05, 10; AC-023-01 to 04, 07 | ui-kit `layout/`; host `menu/areas.ts`, `menu.ts`, `HostShell.tsx`, `CommandPalette.tsx`; `remote.json` of audits, schedules, workflows, media, forms; e2e helpers | Every listed page is in exactly one area; AC tests and axe pass; host within 184 KB | todo |
| T3 | Audit strip and `marks` | FR-023-07, 08; AC-023-05 | audits service, shared checklist, ui-kit `AuditStrip`, audits list; tests | AC-023-05 passes; a cross-tenant test covers `marks`; list timing recorded | todo |
| T4 | Getting in and Today screens | FR-023-09 | host sign-in and account pages, analytics Brief, actions Mine, notifications Mine, copilot | Each screen matches its wireframe's order; suites pass | todo |
| T5 | Audits screens: start, run, report, groups, schedules, approvals, media | FR-023-04, 07, 09 | audits, schedules, workflows, media remotes | As T4; the area bar is hidden in a run | todo |
| T6 | Report outputs: summary reports, report settings, report PDF | FR-023-07, 09 | reports remote and service | As T4; the PDF holds the same content as before | todo |
| T7 | Actions screens | FR-023-07, 09 | actions remote | As T4 | todo |
| T8 | Checklists screens, with a Guides index | FR-023-09 | forms and workflows remotes | As T4 | todo |
| T9 | Insights screens; `Instrument` removed | FR-023-07, 09 | analytics remote, ui-kit | As T4; no use of `Instrument` is left | todo |
| T10 | Setup screens | FR-023-09 | configuration and notifications remotes, copilot settings | As T4 | todo |
| T11 | End to end, visual suite and docs | all; AC-023-06, 07 | `web/e2e/tests`, README, `screen-coverage.md` | Full suites pass at five widths in both themes | todo |

## Implementation log

- 25-12-2026: spec, research, plan and tasks written together (constitution amendment 1).
