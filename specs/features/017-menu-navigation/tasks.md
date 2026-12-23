# 017. Tasks

RPI phase 2 output. Follow in order; one pull request per task group; every task test first. Each module a task touches raises its patch version (012).

Board: epic #496, feature #550, stories #551 and #552 (US-017-01 and 02), tasks below.

| # | Task | FR / AC | Files | Done when | Status |
|---|---|---|---|---|---|
| T1 | Contract and manifest tool: a remote's pages (#553) | FR-017-01 | `web/packages/host-contract/src/manifest.ts`, its tests, `web/tools/manifest/tests` | Validator accepts valid `pages` and refuses bad ones; `add-remote` carries `pages` to the manifest | to do |
| T2 | Kit: dark side menu with expandable modules and folding sections, breadcrumb (#554) | FR-017-02 to 06; AC-017-06 | `web/packages/ui-kit/src/layout/AppShell.tsx`, `layout/Breadcrumb.tsx`, `kit.css`, `tokens.css`, kit tests | Kit tests for nesting, `aria-expanded`, current page, folding, the breadcrumb and AA contrast pass, with axe | to do |
| T3 | Host: menu pages by permission, current page, folding saved, breadcrumb (#555) | FR-017-02 to 07, 10; AC-017-01 to 03 | `web/host/src/menu/menu.ts`, `shell/HostShell.tsx`, host tests | AC-017-01 to 03 pass in host tests; host within 184 KB | to do |
| T4 | Remotes: pages in `remote.json`, page bars removed, analytics keeps filters (#556) | FR-017-08, 09; AC-017-04, 05 | each `web/remotes/*/remote.json` and `src/App.tsx`, analytics `shared/AnalyticsPage.tsx`, remote tests | Each remote's route test (A9) passes; AC-017-05 passes in analytics tests; remote suites pass | to do |
| T5 | e2e, visual suite and docs (#557) | AC-017-04, 06 | `web/e2e/tests`, `README.md`, handbook design page | Full e2e suite passes with menu navigation; menu photographed open and folded in both themes | to do |

## Implementation log
