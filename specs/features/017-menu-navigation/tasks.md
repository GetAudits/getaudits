# 017. Tasks

RPI phase 2 output. Follow in order; one pull request per task group; every task test first. Each module a task touches raises its patch version (012).

Board: epic #496, feature #550, stories #551 and #552 (US-017-01 and 02), tasks below.

| # | Task | FR / AC | Files | Done when | Status |
|---|---|---|---|---|---|
| T1 | Contract and manifest tool: a remote's pages (#553) | FR-017-01 | `web/packages/host-contract/src/manifest.ts`, its tests, `web/tools/manifest/tests` | Validator accepts valid `pages` and refuses bad ones; `add-remote` carries `pages` to the manifest | done |
| T2 | Kit: dark side menu with expandable modules and folding sections, breadcrumb (#554) | FR-017-02 to 06; AC-017-06 | `web/packages/ui-kit/src/layout/AppShell.tsx`, `layout/Breadcrumb.tsx`, `kit.css`, `tokens.css`, kit tests | Kit tests for nesting, `aria-expanded`, current page, folding, the breadcrumb and AA contrast pass, with axe | done |
| T3 | Host: menu pages by permission, current page, folding saved, breadcrumb (#555) | FR-017-02 to 07, 10; AC-017-01 to 03 | `web/host/src/menu/menu.ts`, `shell/HostShell.tsx`, host tests | AC-017-01 to 03 pass in host tests; host within 184 KB | done |
| T4 | Remotes: pages in `remote.json`, page bars removed, analytics keeps filters (#556) | FR-017-08, 09; AC-017-04, 05 | each `web/remotes/*/remote.json` and `src/App.tsx`, analytics `shared/AnalyticsPage.tsx`, remote tests | Each remote's route test (A9) passes; AC-017-05 passes in analytics tests; remote suites pass | to do |
| T5 | e2e, visual suite and docs (#557) | AC-017-04, 06 | `web/e2e/tests`, `README.md`, handbook design page | Full e2e suite passes with menu navigation; menu photographed open and folded in both themes | to do |

## Implementation log

- T1 (23-12-2026): `RemoteEntry.pages` (`RemotePage`: `path`, `label`, optional `anyAction`, `ownerOnly`) in the type, the JSON Schema and the validator, which refuses a non-list, bad paths, empty labels, bad actions, non-boolean owner-only, unknown keys and repeated paths. Paths may hold slashes and may be empty (the module's index). The manifest tool needed no code change: its refresh (#536) carries `pages`. Tests: contract 24, manifest tool 45 (one new each group).
- T2 (23-12-2026): `Sidebar` takes `children` per item (a module with two or more pages renders as a button with `aria-expanded` over its page links; one page links straight to it; icons-only links to the first page), opens the module holding the current page, and folds sections through `foldedGroups` and `onToggleGroup` (a folded section keeps the current module). `Breadcrumb` (named landmark, ordered list, last item current). Navy menu tokens in both themes (plan A6) with their own text, muted, hover, rule and accent colours; the contrast test now checks the menu's own pairs instead of body text on the menu. Tests: `tests/sidebar-017.test.tsx` (7, with axe); kit suite 219 passed.
- T3 (23-12-2026): `buildMenu` adds each remote's allowed pages (plan A2) and links the module to its first; `activePage` names the current page by the longest listed path (plan A3); `breadcrumbFor` gives module then page; folded sections saved as `menuFolded` in the user's prefs; the shell passes the current page, folding and a `Breadcrumb` above the remote area. Tests: menu (4 new: AC-017-01 and 02, owner pages, current page), prefs (1). Host suite 108 passed; host 182.9 KB of 184 KB. Every remote and the host raised one patch version for the kit and contract changes.
