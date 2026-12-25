# 023. Six-area design: a new menu and look for every screen

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1); open questions take the recommended option and are listed at the end for the product owner's later review |
| Phase | 8 |
| Depends on | 014 (design language), 017 (menu pages), 018 (screen standards), 020 (sign-in page) |
| Business spec | Product owner, 24-12-2026: "create the new wireframes for UI i want new design and more sophisticated"; "every screen should be in wire frame"; the six-area menu and the wireframes accepted the same day ("Yes i'm happy") |
| Design | The wireframes, kept outside this repository in the `getaudits-wireframes` folder beside it (product owner, 24-12-2026); open `index.html`. 108 linked screens, light and dark, phone to desktop. Sample people, places and results are made up; prices and legal wording are placeholders |
| Rules used | none |
| Remote / service | `web/packages/ui-kit`, `web/host`, every remote; the audits service (answer marks, FR-023-07) |

## Why

The menu follows how the product is built (eleven modules in three sections), not what people come to do. Pages for one job sit in different modules: the audit report settings are under Reports, approvals under Workflows, a person's own notifications beside the administrator's notification set-up. The product owner asked for a new, more refined design and accepted one with six areas named after the work.

## Users and goals

| Persona | Goal |
|---|---|
| Any user | Finds a page by what they want to do, in at most two clicks, on any device |
| Auditor on a phone | Reaches each area with a thumb, from a bar at the bottom |
| Manager | Sees where an audit went wrong before opening it |

## User stories

- **US-023-01** As any user, I want six areas (Today, Audits, Actions, Checklists, Insights, Setup), each with its pages beside it, so that I find work by what it is.
- **US-023-02** As any user, I want one calm, consistent look on every screen, so that the product feels like one tool.
- **US-023-03** As a manager, I want every audit drawn as a strip with one mark per question, so that I see at a glance how much failed and where.

## Functional requirements

| ID | Requirement |
|---|---|
| FR-023-01 | The menu shows six areas in this order: Today, Audits, Actions, Checklists, Insights, Setup. An area holds pages from any module, in the order and under the headings of the table below. |
| FR-023-02 | An area shows when the user may open at least one of its pages, by the same checks as 017 (FR-017-02). Choosing an area opens its first allowed page. |
| FR-023-03 | Wider than a phone, the areas are a navy rail with an icon and a visible word each, and the current area's pages are a column beside it. The column can be hidden, and the choice is remembered per user on the device. |
| FR-023-04 | On a phone the areas are a bar at the bottom of the screen, and the current area's pages open from the Menu button at the top. Screens that run an audit hide the bar, so an answer is never mistaken for a menu tap. |
| FR-023-05 | The current area has `aria-current="true"`, the current page `aria-current="page"`. The breadcrumb reads area, then page. The Ctrl K palette lists pages under their area. |
| FR-023-06 | One type family, Archivo, replaces Inter and Newsreader: wide for titles and large figures, normal for reading. Content sits on one white sheet with rules between parts; a card is used only for something that stands apart. Colours are the wireframes' navy and blue; orange-red is used only for a failed answer or something late. |
| FR-023-07 | The audit strip: one mark per question in reading order with a gap between sections. Passed marks are blue, failed marks tall and orange-red, not applicable short and pale, unanswered outlined. It replaces the score ring in the audit list, the run, the report, group audits, summary reports and on an action raised by an audit. The score stays beside it as text. |
| FR-023-08 | The strip has a text form ("44 questions, 3 failed, 2 not applicable") for screen readers and on hover. |
| FR-023-09 | Every screen follows its wireframe for order and grouping of content. Where a wireframe lacks something the screen has today, the screen keeps it. |
| FR-023-11 | Lists of records can be shown as rows (List) or as cards (Grid), with one switch at the end of the toolbar. The choice is remembered for each list in the browser. The media gallery, checklist library and template library start as Grid; other lists start as List. Phones always show cards. Tables that are forms, logs of one record or short summaries have no switch. (Product owner, 24-12-2026) |
| FR-023-10 | No page address changes. Saved links, emails and bookmarks keep working. |

### The menu

Pages marked * exist today but are not listed in the menu; they gain an entry.

| Area | Heading | Pages |
|---|---|---|
| Today | | Brief, My actions, My notifications, Copilot |
| | You | My preferences, My account * |
| Audits | | All audits *, Schedules *, Pending approvals *, Group audits, Media gallery * |
| | Output | Summary reports, Media reports *, Report settings |
| Actions | | All actions, Extension requests, Action schedules |
| | Rules | Assignee rules, Action settings |
| Checklists | | Get started, Checklist builder, Checklists, Template library |
| | Help | Guides *, My requests * |
| | Rules | Approval workflows * |
| Insights | | Performance, Home, Dashboard, Summary, Trends, Performance analysis, Management view |
| | Follow-up | Action plan, Incidents, Incident summary |
| | Explore | Insights by module, Smart search, Dynamic search, Export, Analytics settings |
| Setup | Places | Locations, Companies, Location hierarchy, Departments |
| | People | Users, Roles, Permission sets, People seen |
| | Data | Custom fields, Associations, Tags |
| | Messages | System notifications, Custom notifications, Email templates, Distribution rules, Channels, Broadcasts, Delivery log |
| | Account | Governance, Audit trail, Configuration health, Billing, AI settings, API keys, API reference, Webhooks |

## Business rules

- BR-023-01: The menu only hides what a user may not open; every page and API still checks on the server (001 AC-001-02).
- BR-023-02: A page a module lists that no area names appears in the area its menu group points to, never nowhere.
- BR-023-03: The strip shows recorded answers only. It never estimates a mark: with no marks to show, the score stands alone.
- BR-023-04: Wireframe sample data and `[PLACEHOLDER]` text never reach the product.

## Data

No table changes. The audit list and record responses gain a read-only `marks` value worked out from the stored answers (plan A5).

## Outputs

The report PDF uses the strip and the new type family. Its content does not change.

## Acceptance criteria

- AC-023-01: Given a user who may open every page, when the menu loads, then it shows the six areas in order and each area lists the pages above.
- AC-023-02: Given a user who may only run audits, when the menu loads, then areas with no page for them are absent.
- AC-023-03: Given the user is on `/notifications/channels`, when the page loads, then Setup is the current area, Channels the current page, and the breadcrumb reads Setup / Channels.
- AC-023-04: Given a phone, when any page but a running audit loads, then the area bar is at the bottom, covers no content and each target is at least 44 pixels tall.
- AC-023-05: Given an audit of 44 questions with 3 failed and 2 not applicable, when the list loads, then its strip has 44 marks, 3 failed and 2 not applicable, in reading order, and reads out those counts.
- AC-023-06: Given any screen in light or dark at 360, 390, 820, 1280 and 1920 pixels, when it loads, then text meets WCAG AA, axe finds no violation and the page does not scroll sideways.
- AC-023-08: Given a list with records, when a person chooses Grid and opens the page again, then the same records show as cards with the same row actions, and other lists keep their own choice.
- AC-023-07: Given every address in the end to end suite before this feature, when it is opened after, then the same page loads.

## Out of scope

- New features, permissions or page addresses.
- Letting a user reorder or hide areas.
- The marketing site and the email designs.

## Open questions

1. The host decides which area a page belongs to, not each module. Recommended: yes (applied); an area mixes pages from several modules, so no single module can set the order.
2. Remove the score ring from the whole product once the strip replaces it. Recommended: yes (applied), except the Performance page, where a figure covers many audits and is shown as text with a bar.
3. The 017 folding sections go, since each area lists only its own pages. Recommended: yes (applied).
