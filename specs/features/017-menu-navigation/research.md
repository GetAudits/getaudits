# 017. Research

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1) |
| Spec | [spec.md](spec.md) |

## Inputs read

- spec.md (23-12-2026); the product owner's two reference pictures (23-12-2026), read for layout only (a dark menu, modules opening to their pages, folding sections, a breadcrumb); 014 spec and plan (A4, T5); 016 plan; 007 spec (FR-007-02).
- Code: `web/packages/host-contract/src/manifest.ts`, `entitlement.ts`; `web/tools/manifest/src/operations.ts` (`addRemote`, refreshed details since #536); `web/packages/ui-kit/src/layout/AppShell.tsx` (`Sidebar`), `kit.css` (sidebar), `tokens.css` (sidebar colours); `web/host/src/menu/menu.ts`, `shell/HostShell.tsx`; each remote's `remote.json` and `src/App.tsx`; `web/remotes/analytics/src/shared/AnalyticsPage.tsx` (`PAGES`, `AnalyticsNav`); `web/remotes/configuration/src/App.tsx` (`SCREENS`, `useAllowedScreens`).

## Questions to answer

| # | Question | Finding | Source |
|---|---|---|---|
| R1 | Where are module pages listed today? | Inside each remote: analytics `PAGES` (16, some needing full analytics), configuration `SCREENS` (17, each with a view action, billing owner only), and page bars in actions, forms, notifications, reports and copilot (`ga-subnav`, `an-nav`, `ga-copilot-tabs`). Audits, media, schedules and workflows have no page bar. | each remote's `src/App.tsx`; `AnalyticsPage.tsx` |
| R2 | How do remotes decide which pages a user sees? | By action: `useCan(action)` per page, which is `can(entitlement, action)`, true when any policy grants the action; billing by `session.owner`. | `host-contract/src/entitlement.ts` (`can`); configuration `useAllowedScreens` |
| R3 | Can the host make the same decision? | Yes. The host holds the entitlement and session and already filters modules with `hasAnyFeature` and `licenceAllowed`; `can` is in the same package. | `web/host/src/menu/menu.ts` (`buildMenu`) |
| R4 | Will new manifest fields reach the live site? | Yes since #536: `add-remote` refreshes a listed remote's details from `remote.json` on every deploy. The validator must accept the new key: `REMOTE_KEYS` and the JSON schema list allowed keys. | `web/tools/manifest/src/operations.ts`; `host-contract/src/manifest.ts` (`REMOTE_KEYS`, `remotesManifestSchema`) |
| R5 | What does the menu support today? | Groups with headings, an icon and label per module, an accent bar on the active module, collapse to icons, a Menu button on phones. No nested items, no folding sections. | `AppShell.tsx` (`Sidebar`), `kit.css` |
| R6 | How did analytics keep filters between pages? | `AnalyticsNav` copied the filter parameters into each page link; filters live in the address (FR-007-02). Menu links from the host carry no query, so the remote must restore the last filters when a page opens without any. | `AnalyticsPage.tsx` (`filterSearch`) |
| R7 | Sidebar colours today | Light theme `#f5f7fa` background with `#e6eeff` active; dark theme `#0b1220` with `#1e2a44` active. A navy menu in both themes needs its own text, muted text, hover and accent tokens checked for AA. | `tokens.css` |
| R8 | Tests that rely on page bars | 16 references in 10 files: e2e `configuration-access`, `copilot`, `get-started`, `menu-role`, `remote-failure`; remote tests in analytics, configuration, copilot, forms, notifications. | `grep` over `web/e2e/tests`, `web/remotes/*/tests` |

## Compliance rules touched

| Rule | How |
|---|---|
| Article 3, entitlement on the server | The menu hides; each route and API still checks (BR-017-01) |
| Article 11, boundaries of the build | The host reads pages from the manifest; no remote imports another or the host |
| Article 12, accessible basics | Expandable entries are buttons with `aria-expanded`; current page has `aria-current`; the breadcrumb is a `nav` named Breadcrumb with an ordered list; AA contrast tested |

## Existing code and reuse

`Sidebar` (extended, not replaced), `can`, `hasAnyFeature`, `licenceAllowed`, `readPrefs`/`writePrefs` (folding), the manifest tool's refresh. The remotes' page lists move into `remote.json`; their nav components are deleted.
