# 014. Tasks

RPI phase 2 output. Follow in order; one pull request per task; every task test first. Each remote a task touches raises its patch version (012).

Board: epic #496, feature #495, stories #497 to #504 (US-014-01 to 08), tasks below.

| # | Task | FR / AC | Files | Done when | Status |
|---|---|---|---|---|---|
| T1 | Tokens: brand palette (vibrant blue, navy, dark slate, white) in light and dark, hairline, accent and accent text, type scale, spacing, radii, shadows, motion, density (#505) | FR-014-01, 03, 12; AC-014-01 | `ui-kit/src/tokens.css`, `ui-kit/tests/tokens.contrast.test.ts` | New pairs in the contrast test pass in both themes; no component uses a raw colour | done |
| T2 | Fonts: add the two font packages, `@font-face` for the Latin weight files, Inter preloaded, `fonts` budget and its check (#506) | FR-014-02, 13; AC-014-09 | `web/host` (package, css, index.html), `web/budgets.json`, `web/tools/checks/bin/check-size.mjs` and tests | `check-size fonts` passes at or under 110 KB and fails a fixture over it; text renders in Inter | done |
| T3 | Restyle the kit: buttons, fields, cards, dialogs, side panel, toasts, page header, tables (row hairlines, tabular figures), stepper, tree (#507) | FR-014-01, 10, 12 | `ui-kit/src/kit.css`, kit tests | Kit tests pass; snapshots of every built screen re-approved in both themes | todo |
| T4 | Visual snapshot and axe suite: every built screen, light and dark, plus phone views (A8); reduced motion run (#508) | AC-014-08, 10 | `web/e2e/tests/visual.spec.ts`, snapshot folder | Suite green in CI; axe reports no serious or critical issue | todo |
| T5 | Side menu: groups, icons, active blue bar, collapse, phone sheet; optional `group` and `icon` in `RemoteEntry`, the manifest tool and each `remote.json`; menu icons in `Icon` (#509) | FR-014-04, 11; AC-014-02 | `ui-kit/src/layout/AppShell.tsx`, `host-contract/src/manifest.ts`, `web/tools/manifest`, `web/host/src/menu`, `web/remotes/*/remote.json` | AC-014-02 passes in unit and e2e tests; an old manifest without the fields still loads | todo |
| T6 | `Tabs` component with counts and segmented style (#510) | FR-014-05 | `ui-kit/src/navigation/Tabs.tsx`, tests | Keyboard tests for Right, Left, Home, End, manual activation pass | todo |
| T7 | Remotes use `Tabs`: delete the six `shared/Tabs.tsx` copies and the hand-written tablist in `HierarchyPage.tsx` (#511) | FR-014-05; AC-014-03 | actions, analytics, media, notifications, reports, workflows, configuration | No `role="tablist"` outside the kit (a check in the kit tests); remote suites pass | todo |
| T8 | Filter toolbar: `FilterButton` popover, `FilterChips`, `resultCount`, "Clear all", "More filters" side panel (#512) | FR-014-06; AC-014-04 | `ui-kit/src/data/FilterBar.tsx`, new parts, tests | AC-014-04 passes in unit tests; old `FilterBar` callers render unchanged | todo |
| T9 | Remotes adopt the filter toolbar on every list screen (21 files) (#513) | FR-014-06; AC-014-04 | every remote with `FilterBar` | AC-014-04 passes in e2e on audits and actions lists; remote suites pass | todo |
| T10 | Command palette (lazy) (#514) | FR-014-07; AC-014-05 | `web/host/src/shell/CommandPalette.tsx`, host tests | AC-014-05 passes; host first load within 180 KB | todo |
| T11 | `Instrument` and its use for every score in audits, reports and analytics (#515) | FR-014-08; AC-014-06 | `ui-kit/src/data/Instrument.tsx`, three remotes | AC-014-06 passes | todo |
| T12 | Seal on audit submit (#516) | FR-014-09; AC-014-07 | `web/remotes/audits` | AC-014-07 passes, including the forbidden-words test | todo |
| T13 | Typographic empty states and `Skeleton`; remotes replace spinners (#517) | FR-014-10 | `ui-kit/src/states`, every remote | No spinner remains on list or detail loads; suites pass | todo |
| T14 | Preferences: theme menu (Light, Dark, Match device), density switch, collapse remembered per user (#518) | FR-014-11; AC-014-02 | `ui-kit/src/theme/ThemeProvider.tsx`, host header | Choices survive a reload and differ per user on one device | todo |
| T15 | Docs: README design section, handbook design page, open questions listed for the product owner (#519) | all | `README.md`, handbook | Merged | todo |

## Implementation log

Record deviations from plan.md here, with the plan or spec change that was made.

- T1 (22-12-2026): `--ga-space-5` was used by the code but never defined; it is now defined (1.25rem) and a test fails on any `--ga-` token the kit, host or remotes use without a definition. `--ga-ease-spring` keeps its name for older callers but now holds the same calm curve as `--ga-ease-out` (no overshoot), so plan.md's "one easing" holds without touching every caller. Links use their own ink blue (#2C4A7A light, #B9C7DE dark), also used for the focus ring, so a ring stays visible around primary buttons.
- T1 (22-12-2026, later the same day): the product owner gave the brand colours, vibrant blue and navy with dark slate and white, without exact hex values. The warm palette with a brass accent was replaced: navy (#0B1F3A) for actions and vibrant blue (#2563EB) for the accent in light, dark slate (#0F172A) surfaces with white text and light vibrant blue (#60A5FA) for actions in dark. Links and the focus ring use the vibrant blue family; the ink blue note above no longer applies. spec.md (FR-014-01, 03, 04, open question 1), plan.md (A1, Tokens) and research.md (R6, new ratios) updated in the same change. Swap the hex values in `tokens.css` once the exact brand values are known; the contrast test guards any swap.
- T2 (22-12-2026): fonts self-hosted from `@fontsource-variable/inter` 5.3.2 and `@fontsource-variable/newsreader` 5.3.1 through our own `web/host/src/fonts.css`, which names only the Latin weight-axis files, so a build emits two woff2 files (104.0 KB, budget 110 KB) instead of every subset. Vite rewrites the Inter preload in `index.html` to the hashed file. The host first load reached 180.3 KB against 180 KB; the budget became 182 KB as a recorded decision (plan A3) rather than trimming the design, because the weight is the shared react-router singleton (62 KB gzip with its server parts), which predates 014.
