# 018. Plan

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1) |
| Spec | [spec.md](spec.md) |
| Research | [research.md](research.md) |

## Summary

The standards (`specs/screen-standards.md`) become kit behaviour first, then the three areas adopt them:

- **Kit:** breakpoint tokens and touch sizes; a "More" action menu on `PageHeader`; a date range button, More filters and a phone Filters sheet on `FilterBar`; a segmented `Tabs` form; stacked rows on `DataTable`; `Dialog` and `SidePanel` as sheets on phones.
- **Analytics:** moves to the toolbar, opens the Dashboard on a figures strip from `/summary`, and puts chart or table switches on their cards.
- **Get started:** becomes choice cards and a template gallery.
- **Builder:** moves question settings from the dialog into the properties panel and lays out by width.
- **Visual suite:** photographs every touched screen at five widths.

No service changes.

## Constitution check

| Article | Complies | Notes |
|---|---|---|
| 1 Spec before code | Yes | This spec, research, plan and tasks |
| 2 Tenants never see each other | Not touched | |
| 3 Entitlement on the server | Not touched | Same reads, same checks |
| 4 A submitted audit is evidence | Not touched | |
| 5 Every change is logged | Yes | Builder edits keep using the draft save, which logs as today |
| 6 Field first | Yes | Phone layouts, 44 px targets, bottom action bar |
| 7 Times exact and local | Not touched | |
| 8 Report, never certify | Not touched | |
| 9 AI drafts, people decide | Not touched | Build it for me keeps its draft label |
| 10 Personal data minimised | Not touched | |
| 11 Boundaries of the build | Yes | Kit changes come from the host; remotes do not import each other |
| 12 Accessible basics | Yes | Axe at five widths, focus return, sheets with names, tables behind charts |

## Assumptions

| # | Assumption | Status |
|---|---|---|
| A1 | Breakpoints `--ga-bp-sm: 48rem`, `--ga-bp-md: 64rem`, `--ga-bp-lg: 96rem` are written as literal values in media queries (custom properties cannot be used there). A kit test fails on any other width in a media query across kit and remote CSS. | Decided |
| A2 | Coarse-pointer rule: `@media (pointer: coarse)` sets `min-block-size: 44px` on buttons, links in lists, inputs and menu rows. | Decided |
| A3 | `PageHeader` `more?: { label: string; onSelect: () => void; disabled?: boolean }[]` renders a `FilterButton`-based menu named "More actions". | Decided |
| A4 | `FilterBar` gains `dateRange?: { from; to; onChange; maxDays }` (a button with presets, Custom showing `DateRangeField`) and `more?: { content: ReactNode; activeCount: number; onApply; onClear }` (a `SidePanel`). Below 48rem the bar renders the search and a single Filters button that opens a sheet holding the date range, every `FilterButton`'s content and the More content. | Decided |
| A5 | `Tabs` `variant="segmented"` draws the options as a joined pill group; it keeps `role="tablist"`. | Decided |
| A6 | `DataTable` `stack?: { title: key; fields: key[] }` renders rows as cards below 48rem, via a container query on the table card. | Decided |
| A7 | `Dialog` and `SidePanel` fill the viewport below 48rem with `padding-bottom: env(safe-area-inset-bottom)`. | Decided |
| A8 | Analytics filters apply on popover close by writing the address (FR-007-02 kept); the draft and Apply and Reset in `FilterPanel` are removed; More filters keeps a draft until its Apply. | Decided |
| A9 | Dashboard figures: completed, average score (with `Instrument`), failed answers, in progress when returned; from `/summary` with the page's filters, loaded in parallel with the table. | Decided |
| A10 | Trends' chart or table choice is kept in the address as `view=table`, so a reload keeps it (AC-018-04). | Decided |
| A11 | Get started: the three choice cards replace the tabs; Request a template and Learn become links; template cards show `questionCount` from the template list read. If the read lacks a count, T4 stops and records it (no API change in 018). | Decided (T4: the list read has `questionCount`) |
| A12 | Builder: `FieldDialog`'s form body is extracted into `QuestionSettings` and rendered in the properties panel; each change goes through the existing `useDraft` edit path. The dialog is kept only for adding a new question. | Decided |
| A13 | Builder widths: three panes from 64rem; outline and canvas from 48rem with settings in a `SidePanel`; below 48rem the canvas with Outline and Settings buttons opening sheets. Done with container queries on `.ga-builder`. | Decided |
| A14 | Visual widths 360, 390, 820, 1280 and 1920 for the screens this feature touches; other screens keep their widths until their own feature. | Decided |

## API

None.

## Screens and parts

- Kit: `tokens.css` (breakpoints), `kit.css` (coarse pointer, sheets, segmented tabs, stacked table, toolbar phone mode), `PageHeader.tsx`, `data/FilterBar.tsx`, `Tabs`, `data/DataTable.tsx`, `Dialog`, `SidePanel`, kit tests.
- Analytics: `filters/FilterPanel.tsx` (toolbar), `pages/DashboardPage.tsx` (figures strip), `TrendsPage.tsx`, `PerformancePage.tsx` and `SummaryPage.tsx` (segmented switch, More menu with Export), `analytics.css`.
- Forms: `get-started/GetStartedPage.tsx` (cards, gallery), `library/TemplatePage.tsx` (sticky summary), `library/LibraryPage.tsx` and `checklists` (list standard), `builder/BuilderPage.tsx`, `builder/fields/QuestionSettings.tsx` (new), `builder/fields/Palette.tsx` (Add menu with answer sets first), `forms.css`.
- e2e: `web/e2e/tests/visual.spec.ts` (widths), `analytics.spec.ts` and `forms.spec.ts` (changed flows).

## Outputs

None.

## Packages

None new.

## Risks

- Host size: the kit grows (sheet mode, segmented tabs, stacked table). The host is at 182.9 of 184 KB, so T1 and T2 measure size and move rarely used parts behind a lazy import if needed.
- Builder settings saving as they change could save half-typed text. Text inputs commit on blur or after a short pause, like the draft save today.
- Changed analytics filter behaviour affects 007 e2e flows, which T3 updates.
