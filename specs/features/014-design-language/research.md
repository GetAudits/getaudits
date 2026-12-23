# 014. Research

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1) |
| Spec | [spec.md](spec.md) |

## Inputs read

- spec.md (22-12-2026), constitution.md (Articles 8, 11, 12)
- Code: `web/packages/ui-kit/src/tokens.css`, `kit.css`, `layout/AppShell.tsx`, `layout/Brand.tsx`, `data/FilterBar.tsx`, `states/Icon.tsx`, `theme/contrast.ts`, `tests/tokens.contrast.test.ts`; `web/host/src/menu/menu.ts`, `shell/pages.tsx`; `web/packages/host-contract/src/manifest.ts`; `web/remotes/*/src/shared/Tabs.tsx`, `configuration/src/hierarchy/HierarchyPage.tsx`; `web/budgets.json`
- External (accessed 22-12-2026): Inter licence, github.com/rsms/inter LICENSE.txt; Newsreader README, github.com/productiontype/Newsreader; npm registry metadata and tarballs for `@fontsource-variable/inter` and `@fontsource-variable/newsreader` (registry.npmjs.org); W3C Understanding WCAG 2.2, Non-text Contrast and Focus Appearance

## Questions to answer

| # | Question | Answer | Source | Confidence |
|---|---|---|---|---|
| R1 | Under what licence are the candidate fonts? | Inter: SIL Open Font License 1.1 ("This Font Software is licensed under the SIL Open Font License, Version 1.1."). Newsreader: SIL Open Font License 1.1 ("Newsreader is available under the SIL Open Font License v1.1"). Both allow bundling in a commercial product. | Inter LICENSE.txt; Newsreader README (OFL.txt itself not opened) | High for Inter; high for Newsreader from the README |
| R2 | Which packages deliver them self-hosted, and at what version and licence? | `@fontsource-variable/inter` 5.3.2, OFL-1.1; `@fontsource-variable/newsreader` 5.3.1, OFL-1.1. Both ship Latin-only woff2 files and per-axis CSS (`index.css`, `wght.css`, `opsz.css`). | npm registry `/latest` metadata and tarball listing | High |
| R3 | How large are the Latin font files? | Inter Latin weight axis 48,368 bytes; Newsreader Latin weight axis 58,084 bytes (about 106 KB together). The optical-size files are larger (72,920 and 132,000 bytes) and are not needed. woff2 is already compressed, so gzip saves little. | Tarball listing, `files/*-latin-wght-normal.woff2` | High |
| R4 | What contrast must control boundaries and focus rings meet? | 3:1 against adjacent colours (WCAG 2.2 SC 1.4.11, level AA); the threshold is not rounded. | W3C Understanding SC 1.4.11 | High |
| R5 | Is the stricter focus appearance rule required? | No: SC 2.4.13 Focus Appearance is level AAA; Article 12 requires AA. The kit's 3 px focus ring stays and meets 1.4.11. | W3C Understanding SC 2.4.13 | High |
| R6 | Does the proposed palette pass? | Yes, every pair, computed with the kit's own formula (`contrast.ts`) for the brand palette (vibrant blue and navy, dark slate and white; product owner, 22-12-2026). Light: text on background 17.85, muted on surface 7.06, white on navy primary 16.52, control border on surface 4.43, vibrant blue accent on surface 4.82, accent text on surface 6.24. Dark: text on background 17.06, muted on surface 6.36, dark slate on light blue primary 7.02, control border on surface 4.71, accent on surface 6.42. The lowest text pair in either theme is 5.69. (A first warm palette with a brass accent also passed, but brass failed 4.5:1 as text; it was replaced by the brand colours the same day.) | Script run 22-12-2026 over the values in plan.md | High |
| R7 | How are tabs built today? | Six remotes have `src/shared/Tabs.tsx` (actions, analytics, media, notifications, reports, workflows) in three different versions (file hashes differ), and `HierarchyPage.tsx` writes its own tablist. Inactive tabs are styled as links; there is no hover state or count. | Code read | High |
| R8 | How are filters built today? | `FilterBar` wraps full labelled fields (min width 12rem) that wrap into tall rows; 21 remote source files use it; nothing shows the applied filters. | Code read | High |
| R9 | How is the menu built? | `buildMenu` returns a flat list in manifest order; `RemoteEntry` has no group or icon; the home route redirects to the first menu item. | `menu.ts`, `manifest.ts`, `pages.tsx` | High |
| R10 | Can deployed builds carry fonts? | Yes: `.woff2` is on the deploy allow list of `check-deploy-files` (#494). | `web/tools/checks/bin/check-deploy-files.mjs` on the fix branch | High |

## Compliance rules touched

| Rule | Finding |
|---|---|
| Article 8, report never certify | The seal must record the act only; wording fixed in FR-014-09 and tested (AC-014-07) |
| Article 11, boundaries | Remotes keep taking the UI kit from the host; the new `Tabs`, `Instrument` and filter parts live in the kit, so remotes import nothing from each other |
| Article 12, accessible basics | R4 to R6; the tabs and filter popovers follow WAI-ARIA patterns and are tested by keyboard |

## Existing code and reuse

- `contrast.ts` and the token contrast test: extend the pairs, keep the method.
- `SidePanel` for "More filters"; `Dialog` focus handling for the command palette.
- `Icon` already holds place icons; menu icons are added beside them.
- `check-size.mjs` and `web/budgets.json`: add a `fonts` budget.
