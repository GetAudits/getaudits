# 017. Menu navigation: every page in the side menu, clean screens

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1); open questions take the recommended option and are listed at the end for the product owner's later review |
| Phase | 8 |
| Depends on | 001 (host, manifest), 014 (side menu), 016 (composed header and canvas) |
| Business spec | Product owner, 23-12-2026, with two reference pictures of a side menu: "we need to have side menu like that; lot of sub tabs, make clean navigation clean screen presentation" |
| Rules used | none |
| Remote / service | `web/packages/host-contract`, `web/tools/manifest`, `web/packages/ui-kit` (side menu, breadcrumb), `web/host` (menu and breadcrumb), every remote (`remote.json`, its page bar). No service or API change. |

## Why

Today the side menu lists only modules. Each module then draws its own bar of page links across the top of the screen (Configuration has seventeen, Analytics sixteen), so a user reads two menus, the screen loses its top band to links, and the same pages look different in each module. The product owner asked for one place to navigate: the side menu, with each module opening to its pages, and screens that show only the page itself.

## Users and goals

| Persona | Goal |
|---|---|
| Any user | Sees every page they may open in one menu, finds it by its module, and always knows where they are |
| Administrator | Reaches any of the many set-up pages in one click from anywhere |
| Auditor on a phone | Opens the menu, picks a page, and gets a screen with no extra bars |

## User stories

- **US-017-01** As any user, I want every page I may open listed under its module in the side menu, with modules that open and close and sections I can fold, so that I navigate from one place.
- **US-017-02** As any user, I want each screen to show only its page, with a breadcrumb saying where I am, so that the screen is clean and I never lose my place.

## Functional requirements

| ID | Requirement |
|---|---|
| FR-017-01 | A remote may list its pages in `remote.json` as `pages`: each a `path` (under the module), a `label`, and optional `anyAction` (the user needs one of these actions) or `ownerOnly`. The manifest carries them to the host like the module's other details (#536). |
| FR-017-02 | The side menu shows each module with pages as an expandable entry with a chevron; opening it lists the pages the user may open, indented under it. A module without pages (or with one) stays a single link. |
| FR-017-03 | The module that holds the current page is open and the current page is marked (the accent bar and `aria-current="page"`); other modules start closed and stay as the user leaves them during the session. |
| FR-017-04 | Section headings (Operate, Set up, Insights) fold and unfold their modules, with a chevron; a thin rule separates sections. Folding is remembered per user on the device, like the 014 collapse. |
| FR-017-05 | The side menu is dark navy in both themes, with light text, a light accent bar and a hover tint, meeting WCAG AA. |
| FR-017-06 | Collapsed to icons (014), the menu shows module icons only; choosing one opens the module's first allowed page. |
| FR-017-07 | Above every page the host shows a breadcrumb: the module, then the page (for example "Configuration / Locations"); the module part links to the module's first page. A detail page deeper than a listed page shows the listed page as the last link. |
| FR-017-08 | Remotes no longer draw their own page bars; each remote's pages come from its `remote.json`. Tabs that switch views of the same list or record inside a page (for example active and archived) stay. |
| FR-017-09 | Moving between analytics pages through the menu keeps the analytics filters, as the analytics page bar did (007 FR-007-02). |
| FR-017-10 | On a phone the menu opens as today (014 Menu button) with the same sections, modules and pages. |

## Business rules

- BR-017-01: The menu only hides what a user may not open; every page and API still checks on the server (001 AC-001-02).
- BR-017-02: A page listed in `remote.json` must be a route the remote serves; a remote's tests check its list against its routes.
- BR-017-03: No placeholder or "coming soon" entries: only pages that exist are listed.

## Data

None. `remote.json` and the manifest gain the optional `pages` list.

## Outputs

None beyond the screens.

## Acceptance criteria

- AC-017-01: Given a user with configuration view on companies and locations only, when the menu loads, then Configuration opens to exactly Companies and Locations.
- AC-017-02: Given the user is on /configuration/locations, when the menu loads, then Configuration is open, Locations is marked current, and the breadcrumb reads Configuration / Locations.
- AC-017-03: Given a section heading, when the user folds it, then its modules hide, and after a reload it is still folded for that user.
- AC-017-04: Given any module screen, when it loads, then no page bar is drawn by the remote; its in-page view tabs (where they exist) still work.
- AC-017-05: Given analytics filters set on Trends, when the user opens Summary from the menu, then the same filters apply.
- AC-017-06: Given the menu in light and dark at 390, 820 and 1440 pixels, when it loads, then text and marks pass WCAG AA and axe finds no violation.

## Out of scope

- New pages, renamed pages or new permissions.
- A search inside the menu (the command palette already finds pages).
- Reordering or hiding menu items by the user.

## Open questions

1. Menu colour: dark navy in both themes. Recommended: yes (applied), as in the product owner's reference.
2. Sections: keep 014's Operate, Set up and Insights. Recommended: keep (applied).
3. View tabs inside a page (active and archived lists): keep. Recommended: keep (applied); they switch a view, not a page.
