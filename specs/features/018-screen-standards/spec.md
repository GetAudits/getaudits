# 018. Screen standards: GetAudits' own page patterns, on every device

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1); open questions take the recommended option and are listed at the end for the product owner's later review |
| Phase | 9 |
| Depends on | 014 (design language), 016 (Stat, Card, page canvas), 017 (menu pages, breadcrumb, page bars removed) |
| Business spec | Product owner, 23-12-2026: "refer the screen design from this folder for all our screens", "just refer, don't copy paste and implement", "design new way", "for analytics and get started and forms also take a look at demo and live site too", "create GetAudits own standards based on these reference screens", "add more responsive for all devices too", and a builder screenshot with a question's settings panel: "consider this also as one reference", "design this in our own GetAudits way" |
| Rules used | [Screen standards](../../screen-standards.md) (written by this feature) |
| Remote / service | `web/packages/ui-kit` (toolbar, page header actions, segmented tabs, stacked table, sheets, breakpoints), `web/remotes/analytics`, `web/remotes/forms`, `web/e2e` (visual widths). No service or API change. |

## Why

Each module has grown its own way of framing a page, filtering and laying out on small screens. Analytics stacks its filter fields with an Apply button and opens on a table with no figures; Get started hides its three ways to begin behind tabs and an industry dropdown; the checklist builder drops to one long column below 1100 pixels. The kit has one phone breakpoint and the analytics remote has none. The product owner asked for GetAudits' own standards, drawn from what the recorded pages contain but designed our own way, applied first to Analytics, Get started and Forms, and working on every device.

## Users and goals

| Persona | Goal |
|---|---|
| Manager reading analytics | Sees the headline figures first, filters in one row, switches chart and table in place |
| New administrator | Picks how to start in one look, browses templates by industry, previews one and uses it |
| Checklist author | Builds a checklist on a laptop or a tablet without losing the outline or the settings |
| Anyone on a phone | Every one of these screens works one-handed: filters in a sheet, tables as cards, the main action at the bottom |

## User stories

- **US-018-01** As any user, I want every screen framed, filtered and laid out the same way on any device, so that GetAudits feels like one product.
- **US-018-02** As a manager, I want analytics pages to open on their figures, filter in one row and switch chart and table in place.
- **US-018-03** As an administrator, I want Get started and the checklist screens to show my choices as cards and keep the builder usable on a tablet or phone.

## Functional requirements

| ID | Requirement |
|---|---|
| FR-018-01 | `specs/screen-standards.md` is the rule book for every screen (page frame, filters, figures, lists, builders and wizards, states, devices, accessibility). The handbook's Design page links to it. |
| FR-018-02 | Kit `PageHeader` takes an optional `more` list of actions shown in a "More" menu beside the primary action (standards 1). |
| FR-018-03 | Kit `FilterBar` gains a date range button with presets (Today, Last 7 days, Last 30 days, This quarter, Custom) and a "More filters" button that opens a side panel (desktop) or a full-height sheet (phone) with Apply and Clear (standards 2). |
| FR-018-04 | Below 48rem the `FilterBar` shows the search, then one "Filters" button that opens every filter in a full-height sheet; applied chips scroll sideways. |
| FR-018-05 | Kit `Tabs` has a segmented form for view switches inside a card (Chart or Table). |
| FR-018-06 | Kit `DataTable` shows rows as stacked cards below 48rem (the first column as the card title, a chosen set of fields, the row actions). |
| FR-018-07 | Kit `Dialog` and `SidePanel` open as full-height sheets below 48rem, respecting the device safe areas. |
| FR-018-08 | Kit breakpoint tokens (48rem, 64rem, 96rem) are the only widths used in media queries across the kit and remotes; touch targets are at least 44 pixels on coarse pointers. |
| FR-018-09 | Analytics filters use the kit toolbar: date range button, Company, Checklist and Location buttons, More filters for the rest of today's set (location tag, person seen, custom field values, failed only); no Apply or Reset buttons on the page. Page-specific controls (for example Trends' answer choice) stay on their card. |
| FR-018-10 | The analytics Dashboard opens on a figures strip (completed audits, average score with its ring, failed answers, audits in progress where the tenant shows them) from the existing summary read, above the question table. |
| FR-018-11 | Pages that show one set as a chart or a table (today Trends) put the Chart or Table switch on the card (segmented tabs); pages with a CSV export (today Summary) put Export in the page header's More menu. Performance and Summary show only a table, so they have no switch. |
| FR-018-12 | Get started opens on three choice cards (Start from a template, Start from scratch, Build it for me), with Request a template and Learn as links below; the template step shows industry chips, a search box and template cards with name, description and question count. |
| FR-018-13 | A template's page shows its preview with a summary panel (name, description, question count, Use this template) that stays in view while the preview scrolls; on a phone the panel sits above the preview and the action is in a bottom bar. |
| FR-018-14 | The checklist builder keeps three panes from 64rem; from 48rem to 64rem it shows outline and canvas, with settings as a side panel over the canvas; below 48rem the canvas only, with Outline and Settings buttons opening sheets, and the save bar stays at the top. |
| FR-018-17 | In the builder, selecting a question opens its settings in the properties panel in place of the field dialog, in folding groups (Answers, Help, Rules, Follow-up, Details) holding the settings the builder has today (003); changes save as they are made. A section's only settings, its title and help, stay editable in place on the canvas. Adding a question keeps its short dialog. |
| FR-018-18 | The builder's Add menu lists saved answer sets (favourites and presets) first as one-click choices, then the field types with icons and one-line descriptions. |
| FR-018-15 | The forms library and checklists lists follow the list standard (toolbar, one table card, stacked cards on phones, More menu per row). |
| FR-018-16 | The visual suite photographs the screens in this feature at 360, 390, 820, 1280 and 1920 pixels in light and dark, checks no sideways scroll and no axe violation. |

## Business rules

- BR-018-01: The recordings are a reference for content only. No colour, wording, layout, icon or picture from them is copied (product owner, 23-12-2026); no other product's name appears anywhere.
- BR-018-02: No figure is shown that the API does not return; no new API in this feature.
- BR-018-03: Every filter the analytics pages offer today stays available (007); this feature changes where they sit, not what they do.

## Data

None.

## Outputs

None beyond the screens.

## Acceptance criteria

- AC-018-01: Given the analytics Dashboard with data in range, when it loads, then a figures strip shows completed audits, average score with a ring and failed answers, matching the Summary page's totals for the same filters.
- AC-018-02: Given analytics on a laptop, when the user sets Location from its button and closes it, then the results refresh with no Apply press, a "Location" chip shows, and "Clear all" removes it.
- AC-018-03: Given analytics at 390 pixels, when the user opens Filters, then a full-height sheet holds every filter, and Apply closes it and refreshes.
- AC-018-04: Given Trends, when the user picks Table on the card, then the same data shows as a table and the choice survives a reload.
- AC-018-05: Given a new administrator on Get started, when it loads, then three choice cards show; choosing Start from a template shows industry chips and template cards with question counts.
- AC-018-06: Given a template page at 1280 pixels, when the preview scrolls, then the summary panel and Use this template stay in view.
- AC-018-07: Given the builder at 820 pixels, when the user selects a question, then its settings open as a panel over the canvas and the outline stays visible.
- AC-018-08: Given the builder at 390 pixels, when the user taps Outline, then a sheet lists the sections and choosing one scrolls the canvas to it.
- AC-018-11: Given the builder at 1280 pixels, when the user selects a question, then its settings show in the properties panel in folding groups, a change to its score saves without a Save press, and no dialog opens.
- AC-018-12: Given the builder's Add menu, when it opens, then the user's saved answer sets come first and adding one adds a question with those answers.
- AC-018-09: Given any list in this feature at 390 pixels, when it loads, then rows show as cards with their More menu, and the page has no sideways scroll.
- AC-018-10: Given every screen in this feature at 360, 390, 820, 1280 and 1920 pixels in both themes, when the visual suite runs, then there is no sideways scroll and axe finds no violation.

## Out of scope

- Screens outside Analytics, Get started and Forms; they adopt the standards in their own features, each listed in `specs/screen-coverage.md`.
- New analytics figures, charts or reads.
- New template content or industries.
- A native mobile app.

## Open questions

1. Analytics filters apply on popover close rather than with an Apply button. Recommended: yes (applied); More filters keeps its own Apply.
2. Get started's Request a template and Learn move from tabs to links under the cards. Recommended: yes (applied); they are secondary paths.
3. Test widths: 360, 390, 820, 1280, 1920. Recommended: these five (applied), covering small phones to wide desktops.
4. Tablet menu: collapsed to icons between 48rem and 64rem. Recommended: yes (applied); the user can still expand it.
5. The reference builder also offers, per question, an email notification, an action plan requirement and a hyperlink, which our builder (003) does not have. Recommended: leave them out of 018, which changes layout only (BR-018-02), and raise them as a separate feature after the product owner confirms they are wanted.
6. Question settings move from a dialog into the properties panel and save as they change. Recommended: yes (applied); undo is the builder's existing version history.
