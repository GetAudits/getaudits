# 014. Plan

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1) |
| Spec | [spec.md](spec.md) |
| Research | [research.md](research.md) |

## Summary

The redesign is a design-system change first: every component already reads `tokens.css` and every remote takes the UI kit from the host, so new tokens and a restyled `kit.css` change every screen at once. Then three named fixes (side menu, tabs, filters) and four new kit parts (`Tabs`, filter toolbar, `Instrument`, command palette), adopted by each remote. No service, API or data change.

## Constitution check

| Article | Complies | Notes |
|---|---|---|
| 1 Spec before code | Yes | This spec, research, plan and tasks |
| 2 Tenants never see each other | Not touched | No data access |
| 3 Entitlement on the server | Yes | The palette lists only what `buildMenu` already allows; the server still checks every call |
| 4 A submitted audit is evidence | Yes | The seal is shown only after the submit succeeds; it changes nothing |
| 5 Every change is logged | Not touched | |
| 6 Field first | Yes | Phone sheet menu, 44 px targets in Comfortable density |
| 7 Times exact and local | Yes | The seal shows the location's time with `DateTimeText` |
| 8 Report, never certify | Yes | FR-014-09 wording and test |
| 9 AI drafts, people decide | Not touched | |
| 10 Personal data minimised | Yes | Preferences keyed by user id only, kept on the device |
| 11 Boundaries of the build | Yes | New parts in the kit; remotes import nothing from each other |
| 12 Accessible basics | Yes | Contrast test, WAI-ARIA patterns, axe in e2e |

## Assumptions

| # | Assumption | Status |
|---|---|---|
| A1 | Brand palette as below (product owner, 22-12-2026: vibrant blue and navy, with dark slate and white; exact hex values not given, so these are chosen in those families and swap in `tokens.css` alone). Navy for actions in light, vibrant blue for the accent, dark slate surfaces in dark (research R6) | Decided |
| A2 | Fonts: `@fontsource-variable/inter` and `@fontsource-variable/newsreader`, weight axis Latin files only (research R2, R3). Inter is preloaded; Newsreader loads on first use with `font-display: swap` | Decided |
| A3 | New `fonts` budget of 110 KB in `web/budgets.json`, measured over the woff2 files a host build emits, in bytes as served. The host budget rises from 180 to 182 KB (recorded decision, 014 T2): the shared react-router singleton is 62 KB gzip because federation shares the whole package, server parts included, and the new tokens and font faces add about 0.4 KB, which took the host to 180.3 KB. It rises again to 184 KB (recorded decision, 014 T10): the side menu groups, `Tabs` and the filter toolbar now live once in the shared UI kit, which the host loads for every remote, in place of the copies six remotes kept; with them the host reached 182.1 KB, and the command palette itself is a lazy chunk (1.3 KB gzip) that adds only its shortcut and button. Slimming the shared router is a follow-up, not part of 014 | Decided |
| A4 | Menu group and icon are optional fields of `remote.json` and `RemoteEntry` (minor, additive host-contract change); the manifest tool copies them | Decided |
| A5 | Preferences in local storage under `ga:prefs:<user id>`; no server profile field | Decided |
| A6 | The command palette is a lazy chunk of the host, so the host first load does not grow by more than its trigger | Decided |
| A7 | The Brief (new home) and the report PDF restyle are feature 015 | Deferred |
| A8 | Visual snapshots: one viewport (1280 x 800) per theme for each built screen, plus a phone viewport (390 x 844) for the audit run and the menu sheet, on the e2e stack's fixed data. As built (T4): tenant b's admin signs in, since no other spec writes to tenant b; every screen also gets axe (no serious or critical issue), the reduced motion check (AC-014-08) and a no-sideways-scroll check, and a phone sweep runs that check on every screen. Snapshots are compared on Linux only, where CI renders them; they live in `web/e2e/tests/__screenshots__/visual.spec.ts/` with no platform suffix. A new or changed look is approved by a person: a screen with no approved snapshot does not fail, it leaves its shot in `test-results/unapproved` (the visual-unapproved CI artifact) and is marked in the report; a screen that differs from its approved snapshot fails and leaves `-actual.png` (the e2e-results artifact); `pnpm --filter @getaudits/e2e approve-snapshots <folder>` copies either kind in. Elsewhere (Windows, Edge) the checks run and every shot goes to `test-results/unapproved` | Decided |

## Tokens

| Token | Light (white, navy) | Dark (dark slate) |
|---|---|---|
| `--ga-color-bg` | #FFFFFF | #0F172A |
| `--ga-color-surface` | #F5F7FA | #162032 |
| `--ga-color-surface-raised` | #FFFFFF | #1E293B |
| `--ga-color-text` | #0F172A | #F8FAFC |
| `--ga-color-text-muted` | #475569 | #94A3B8 |
| `--ga-color-hairline` (new, decorative) | #E2E8F0 | #243049 |
| `--ga-color-border-strong` (controls) | #64748B | #7C8BA1 |
| `--ga-color-link` | #1D4ED8 | #7DB2FF |
| `--ga-color-primary` (navy in light) | #0B1F3A | #60A5FA |
| `--ga-color-on-primary` | #FFFFFF | #0F172A |
| `--ga-color-accent` (new, vibrant blue marks) | #2563EB | #60A5FA |
| `--ga-color-accent-text` (new) | #1D4ED8 | #7DB2FF |
| `--ga-color-focus` | #2563EB | #7DB2FF |
| `--ga-color-success-text` | #067647 | #5FD39A |
| `--ga-color-danger-text` | #B42318 | #FF8F85 |
| `--ga-color-sidebar-bg` | #F5F7FA | #0B1220 |
| `--ga-color-sidebar-active-bg` | #E6EEFF | #1E2A44 |

Every other existing token keeps its name and gets a value in the same family; the contrast test gains pairs for the new tokens (accent and control border on surface at 3:1, accent text at 4.5:1). Type scale 12, 14, 16, 20, 28, 40, 56 px; spacing 4, 8, 12, 16, 24, 32, 48, 64 px; radius 8 px controls, 10 px cards; three shadow levels; motion 150, 200, 250 ms with `cubic-bezier(0.2, 0, 0, 1)`; density sets `--ga-control-height` (44 px Comfortable, 36 px Compact) and table row padding.

## Screens and parts

| Part | Where | Notes |
|---|---|---|
| Side menu (rail) | `AppShell.tsx` `Sidebar` gets `groups`, `collapsed`, `onToggle`; host `buildMenu` groups by `group` | Vibrant blue bar on the active item; collapsed shows icons, the label kept as the link's accessible name (visually hidden) and a `title` tooltip only as a supplement; under 48rem the menu folds into a "Menu: <current module>" disclosure button (changed in T5 from a sheet: a disclosure needs no focus trap and keeps the menu in the page order) |
| Tabs | `ui-kit/src/navigation/Tabs.tsx` | Props: `tabs` (id, label, count?), `value`, `onChange`, `variant` (`line`, `segmented`), `activation` (`auto`, `manual`), `label`; renders tablist and leaves panels to the caller with `tabPanelProps(id)` |
| Filter toolbar | `FilterBar.tsx` keeps its props and adds `search`, `chips`, `resultCount`, `more`; new `FilterButton` (popover holding any field), `FilterSelect` (one select as a filter button), `FilterChips` (label, onRemove) | The popover is a disclosure (button with `aria-expanded` and `aria-controls`); focus moves into it on open and back to the button on Escape or Done; contents stay mounted while closed |
| Command palette | host `shell/CommandPalette.tsx`, lazy | Lists modules from `buildMenu` plus screens each remote declares later; Ctrl+K or Cmd+K; combobox pattern |
| Instrument | `ui-kit/src/data/Instrument.tsx` | SVG ring, value 0 to 100, figure in the serif with tabular figures as visible text (ring hidden from assistive technology), optional detail; sizes sm, md, lg |
| Seal | `web/remotes/audits` submit confirmation | Embossed mark plus "Submitted and recorded", time and name; motion stops under reduced motion |
| Empty and loading | `states.tsx` `EmptyState` (serif title), new `Skeleton` (line, block, table) | Remotes replace spinners on list and detail loads |
| Preferences | `ThemeProvider` gains density and collapse, persisted per A5 | Theme menu in the header: Light, Dark, Match device |

## Outputs

None new (A7).

## Packages

`@fontsource-variable/inter` 5.3.x and `@fontsource-variable/newsreader` 5.3.x, OFL-1.1 (research R1, R2), added to `web/host`. `@axe-core/playwright` 4.14.x, MPL-2.0, added to `web/e2e` as a dev dependency for the accessibility check in the visual suite (T4; quality gate 12 already names axe in e2e, this names the package). No other package.

## Risks

| Risk | Handling |
|---|---|
| Restyle breaks a screen's layout | Visual snapshots per screen and theme (A8) before and after each task |
| Fonts slow the first paint | A2 and A3; swap never blocks text |
| Host budget (180 KB) | Palette lazy (A6); measure after T9 and T10 |
| Many remotes change at once | One task per part; each remote raises its patch version (012) |
