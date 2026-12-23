# 016. Tasks

RPI phase 2 output. Follow in order; one pull request per task group; every task test first. Each module a task touches raises its patch version (012).

Board: epic #496, feature #538, stories #539 to #541 (US-016-01 to 03), tasks below.

| # | Task | FR / AC | Files | Done when | Status |
|---|---|---|---|---|---|
| T1 | Kit: header parts, select rule, `FilterButton` content, wider canvas (#542) | FR-016-01, 02, 04 | `web/packages/ui-kit/src` (`kit.css`, `tokens.css`, `forms/*`, `data/FilterBar.tsx`), kit tests | Kit tests for the select class, `FilterButton` content and accessible name, and the token pass; kit suite passes | to do |
| T2 | Host: composed header with the account menu (#543) | FR-016-01 to 03; AC-016-01, 02 | `web/host/src/shell/HostShell.tsx`, `host.css`, host tests, e2e helpers | AC-016-01 and 02 pass in host tests; host within 184 KB | to do |
| T3 | Kit: `Stat`, card header, chart empty line (#544) | FR-016-05 to 07 | `web/packages/ui-kit/src` (`data/Stat.tsx`, `layout/Card.tsx`, `charts/charts.tsx`), kit tests | Kit tests for each part, with axe, pass | to do |
| T4 | Analytics Home: figure strip, kit cards, one-row filters (#545) | FR-016-08 to 10; AC-016-03, 04 | `web/remotes/analytics/src/home`, `filters/FilterPanel.tsx`, `analytics.css`, tests | AC-016-03 passes in remote tests; existing Home and filter tests pass | to do |
| T5 | The Brief: figures, compact all-clear, balanced columns (#546) | FR-016-11 to 13; AC-016-05 | `web/remotes/analytics/src/brief`, `analytics.css`, tests | AC-016-05 passes in remote tests; 015 Brief tests pass | to do |
| T6 | Visual suite at four widths, e2e, docs (#547) | FR-016-14; AC-016-04, 06 | `web/e2e/tests/visual.spec.ts`, e2e helpers, `README.md`, handbook design page | Full e2e suite passes; header, Home and the Brief photographed at 390, 820, 1440 and 1920 in both themes; docs updated | to do |

## Implementation log
