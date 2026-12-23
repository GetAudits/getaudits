# 018. Tasks

RPI phase 2 output. Follow in order; one pull request per task group; every task test first. Each module a task touches raises its patch version (012). Starts after 016 and 017 have merged (their kit parts and the removed page bars).

Board: epic #496, feature #559, stories #560 to #562 (US-018-01 to 03), tasks below.

| # | Task | FR / AC | Files | Done when | Status |
|---|---|---|---|---|---|
| T1 | Kit: breakpoints, touch sizes, sheets on phones, segmented tabs, stacked table (#563) | FR-018-05 to 08 | `tokens.css`, `kit.css`, `Tabs`, `data/DataTable.tsx`, `Dialog`, `SidePanel`, kit tests | Kit tests for each part pass with axe; the width test refuses a stray media query; host within 184 KB | done |
| T2 | Kit: PageHeader More menu; FilterBar date range, More filters and phone Filters sheet (#564) | FR-018-02 to 04 | `PageHeader.tsx`, `data/FilterBar.tsx`, `kit.css`, kit tests | Kit tests for presets, More filters Apply and Clear, the phone sheet and focus return pass; host within 184 KB | done |
| T3 | Analytics: toolbar filters, Dashboard figures, chart or table on the card, Export in More (#565) | FR-018-09 to 11; AC-018-01 to 04 | analytics `filters`, `pages`, `analytics.css`, remote tests, `web/e2e/tests/analytics.spec.ts` | AC-018-01 to 04 pass in remote tests and e2e | to do |
| T4 | Forms: Get started cards and gallery, template page summary panel, lists to the list standard (#566) | FR-018-12, 13, 15; AC-018-05, 06, 09 | forms `get-started`, `library`, `checklists`, `forms.css`, tests, `forms.spec.ts`, `get-started.spec.ts` | AC-018-05, 06 and 09 pass | to do |
| T5 | Forms: builder settings in the properties panel, Add menu with answer sets, layout by width (#567) | FR-018-14, 17, 18; AC-018-07, 08, 11, 12 | forms `builder`, `builder/fields/QuestionSettings.tsx`, `Palette.tsx`, `forms.css`, tests, `forms.spec.ts` | AC-018-07, 08, 11 and 12 pass; builder suite passes | to do |
| T6 | Visual suite at five widths, standards in the handbook, coverage (#568) | FR-018-01, 16; AC-018-10 | `web/e2e/tests/visual.spec.ts`, `README.md`, `specs/screen-coverage.md`, handbook design page | Visual suite passes at 360, 390, 820, 1280, 1920 in both themes with no sideways scroll and no axe violation | to do |

## Implementation log

- 23-12-2026, T1 (#563): breakpoints are tokens (`--ga-bp-sm/md/lg`, 48, 64 and 96 rem); a test scans kit, host and remote CSS and refuses any other media width. Coarse pointers get 44 px controls. Dialogs open as full-height sheets under 48 rem. `DataTable` labels each cell and stacks rows as cards when its own container is under 48 rem (container query, `stack={false}` to opt out). The segmented `Tabs` already existed from 014, so nothing was added. Deviation: `SidePanel` is an inline aside, not an overlay, so its phone sheet moves to T5 with the builder layout. Forms' 1100 px rule now uses the 64 rem breakpoint. Kit suite 248 passes.
- 23-12-2026, T2 (#564): `PageHeader` takes `more` (label, onSelect, disabled) and shows a "More" disclosure menu after its actions; a choice or Escape closes it and focus returns. New `DateRangeFilter` (presets Today, Last 7 days, Last 30 days, This quarter, then Custom From and To; its button names the preset in use) and `presetRange`. `FilterBar` takes `onApply` and `onClearMore`: the More filters panel shows Clear and Apply (Done when no `onApply`). Below 48 rem (`useMediaQuery(NARROW_QUERY)`) it shows the search and one "Filters (n)" button opening every filter in a full-height `Dialog` with Clear all and Apply; chips scroll sideways. Kit suite 255 passes.
