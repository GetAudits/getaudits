# 017. Plan

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1) |
| Spec | [spec.md](spec.md) |
| Research | [research.md](research.md) |

## Summary

Pages become part of each remote's manifest entry. The contract and the manifest tool accept an optional `pages` list; the kit's `Sidebar` learns nested items, folding sections and a dark navy look; the host builds each module's pages from the manifest with the same `can` check the remotes use, marks the current page, and draws a breadcrumb. Every remote lists its pages in `remote.json` and deletes its page bar; analytics remembers its filters for the session so menu links keep them.

## Constitution check

| Article | Complies | Notes |
|---|---|---|
| 1 Spec before code | Yes | This spec, research, plan and tasks |
| 2 Tenants never see each other | Not touched | |
| 3 Entitlement on the server | Yes | Menu filtering only hides; routes and APIs keep their checks |
| 4 A submitted audit is evidence | Not touched | |
| 5 Every change is logged | Not touched | Folding is a display preference in local storage |
| 6 Field first | Yes | The phone menu holds the same tree; 44 px rows |
| 7 Times exact and local | Not touched | |
| 8 Report, never certify | Not touched | |
| 9 AI drafts, people decide | Not touched | |
| 10 Personal data minimised | Yes | Saved analytics filters are ids and dates in session storage only |
| 11 Boundaries of the build | Yes | Host reads the manifest; remotes stay independent |
| 12 Accessible basics | Yes | `aria-expanded`, `aria-current`, breadcrumb landmark, AA contrast tests, axe |

## Assumptions

| # | Assumption | Status |
|---|---|---|
| A1 | `RemoteEntry.pages?: { path: string; label: string; anyAction?: string[]; ownerOnly?: boolean }[]`; `path` may hold slashes (for example `performance/auditors`) and may be empty for the module's own index | Decided |
| A2 | A page is shown when `ownerOnly` is false and `anyAction` is empty or any action passes `can`, or when `ownerOnly` and `session.owner` | Decided |
| A3 | The current page is the listed page whose full path is the longest prefix of the address; a module with pages and none matching marks the module only | Decided |
| A4 | Module entries with two or more allowed pages render as a button (`aria-expanded`) plus the nested list; with one page they link straight to it | Decided |
| A5 | Folded sections are saved in the existing per-user prefs as `menuFolded: string[]`; open modules are kept in component state for the session | Decided |
| A6 | Navy menu tokens in both themes: background `#0B1F3A`, text `#E2E8F0`, muted `#94A3B8`, hover `#132A4C`, active background `#1A3560`, accent `#60A5FA`, rule `#1E3A5F`; T2 proves AA in its contrast test | Decided |
| A7 | Breadcrumb is a kit `Breadcrumb` (`nav` named "Breadcrumb", ordered list, last item `aria-current="page"`), rendered by the host above the remote area | Decided |
| A8 | Analytics keeps the last filter query in session storage and, when a page opens with no filter parameters, replaces the address with it (FR-007-02 stays true: the address holds the filters) | Decided |
| A9 | Each remote with a page list has a test that every listed path is a route it serves (BR-017-02) | Decided |

## API

None.

## Screens and parts

- `host-contract`: `RemoteEntry.pages`, schema and validator (`REMOTE_KEYS`, item rules).
- `web/tools/manifest`: no code change expected (refresh spreads `remote.json`); a test that `pages` reaches the manifest.
- Kit `Sidebar`: `SidebarItem.children?: SidebarItem[]`, `activeId` may name a child, `foldedGroups` and `onToggleGroup` props; CSS for nested rows, chevrons, rules and the navy palette; kit `Breadcrumb`.
- Host: `buildMenu` adds children from `pages` (A2), `useMenu` returns the current page (A3), folding saved (A5), `Breadcrumb` above `<Outlet />`.
- Remotes: `pages` in each `remote.json`; delete `AnalyticsNav` and the `ga-subnav`/`ga-copilot-tabs` bars; configuration index still redirects to the first allowed screen; analytics session filters (A8).

## Outputs

None.

## Packages

None.

## Versions

Kit and contract changes raise the host and every remote (T1, T2); host (T3); each changed remote (T4).

## Risks

| Risk | Mitigation |
|---|---|
| A page list drifts from the routes | A9 tests in each remote |
| The host grows past 184 KB | Breadcrumb and nested items are small; T3 runs the size check and trims before any budget change |
| e2e tests click page bars | T4 and T5 move them to the menu (R8) |
| Folding hides the current page | The section holding the current page always shows its current module |
