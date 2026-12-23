# 016. Composed screens: header, Home and Brief

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1); open questions take the recommended option and are listed at the end for the product owner's later review |
| Phase | 8 |
| Depends on | 007 (analytics home), 014 (design language), 015 (the Brief) |
| Business spec | Product owner, 23-12-2026, reviewing the live Home and Brief: "redesign required" |
| Rules used | none |
| Remote / service | `web/packages/ui-kit`, `web/host` (header), `web/remotes/analytics` (Home and the Brief). No service or API change. |

## Why

014 gave every part the same tokens and 015 added the Brief, but the live screens the product owner reviewed on 23-12-2026 still read as parts placed side by side rather than composed screens. The header is a row of plain words and a browser drop-down. Home stacks its date labels unevenly, lets one tall chart stretch every card in its row, and draws empty axes when there is no data. The Brief centres a large all-clear in half the screen and leaves the right third of a wide screen blank. This feature composes the three screens every user sees most, without new data.

## Users and goals

| Persona | Goal |
|---|---|
| Any user | The header reads as one calm bar: find anything, switch company, reach their account |
| Owner or manager | Home answers "how are we doing" from its first row of figures, then gives detail |
| Auditor | The Brief shows at a glance what needs them, and stays calm when nothing does |

## User stories

- **US-016-01** As any user, I want a header that reads as one composed bar (a search-style Go to, a styled company switcher, an account menu), so that the product feels considered from the first glance.
- **US-016-02** As a manager, I want Home to lead with the key figures, keep each card to its content and show a short line instead of an empty chart, so that I read the position quickly.
- **US-016-03** As any user, I want the Brief to use the screen well (figures under the greeting, a compact all-clear, balanced columns), so that it feels prepared for me.

## Functional requirements

| ID | Requirement |
|---|---|
| FR-016-01 | The header's Go to control looks like a search field: a search icon, the words "Search or go to", and the Ctrl K shortcut shown as a key hint. It opens the command palette as today. On narrow screens it shows the icon only, with the same accessible name. |
| FR-016-02 | The company switcher is styled in the kit (surface, hairline border, chevron, focus ring); its "Company" label stays as the accessible name but is not shown. It shows only when the user has more than one company, as today. |
| FR-016-03 | The account menu replaces the name link, the Display menu and the Sign out button: a round initials mark opens a panel with the user's name, Theme and Density, a link to My account and Sign out. |
| FR-016-04 | The page canvas is centred beside the menu and may be up to 96rem wide (was 80rem), so wide screens do not leave a blank band. Text-heavy pages keep their own narrower measure. |
| FR-016-05 | The kit offers a Stat tile: a label, a large figure in the display face, an optional change line ("+2.5 points on the 30 days before" or "No earlier data") and an optional Instrument ring. |
| FR-016-06 | The kit card takes an optional header with the title and one link at the end ("Open trends"), replacing the link under the card. |
| FR-016-07 | LineChart and BarChart show a one-line empty message when they have no data points, instead of axes with nothing on them. |
| FR-016-08 | Home leads with a row of Stat tiles (audits completed, average score with its ring, in progress, missed) from the data it already loads, then its panels. |
| FR-016-09 | Home panels use the kit card with its header link; cards in a row size to their own content rather than stretching to the tallest. |
| FR-016-10 | Home's filters sit on one row on wide screens: the date range as one labelled field pair aligned with the filter buttons, Failed only as a checkbox in the row, Apply and Reset at the row's end. Their behaviour is unchanged (007). |
| FR-016-11 | The Brief shows a row of Stat tiles under the greeting: your actions, audits to finish, due this week (each its full total) and, with the analytics scope, the average score with its ring. A tile for a list the user may not see or that could not be loaded is left out. |
| FR-016-12 | The Brief's all-clear is compact and left aligned in the Needs you column (a short line and the Start an audit button when allowed), not a large centred block. |
| FR-016-13 | On wide screens the Brief's columns are about two to one (Needs you, then The position); below 48rem of its own width it is one column, as today. |
| FR-016-14 | All of the above work at 390, 820, 1440 and 1920 pixels wide, in light and dark, with no horizontal scroll and no axe violations. |

## Business rules

- BR-016-01: No new data, endpoint or permission. Every figure shown is one Home or the Brief already returns, under the same grants (007 BR-007-01, 015 BR-015-01).
- BR-016-02: Nothing claims compliance or certification (constitution).
- BR-016-03: Filter behaviour (what is applied, when, and the URL) is 007's, unchanged.

## Data

None. No table, column or API change.

## Outputs

None beyond the screens.

## Acceptance criteria

- AC-016-01: Given a signed-in user, when any screen loads, then the header shows the search-style Go to with its key hint, the styled company switcher (with two or more companies) and the initials account mark; Ctrl K and the Go to control both open the palette.
- AC-016-02: Given the account menu is open, when the user picks a theme or density, then it applies and is remembered as before; My account and Sign out work from the menu.
- AC-016-03: Given Home with data, when it loads, then the first row is four Stat tiles and each panel's link is in its header; given no completed audits in the period, then the trend shows "No completed audits in this period." instead of empty axes.
- AC-016-04: Given Home on a 1440 pixel screen, when it loads, then the filter controls sit on one row and no card is taller than its content needs.
- AC-016-05: Given the Brief with items, when it loads, then Stat tiles under the greeting show each list's full total; given nothing needs the user, then the all-clear is one short line with Start an audit when allowed.
- AC-016-06: Given each of 390, 820, 1440 and 1920 pixels in light and dark, when the header, Home and the Brief load, then the visual suite matches the approved pictures, there is no horizontal scroll and axe finds no violation.

## Out of scope

- Other modules' screens beyond what the kit changes give them for free.
- New figures, filters or panels on Home; any API change.
- A notifications tray in the header (notifications keep their menu entry and badge).

## Open questions

1. Account menu: the initials mark replaces the name link, Display and Sign out. Recommended: yes, one menu (applied).
2. Page width: 96rem centred. Recommended: yes (applied); full bleed was rejected because long lines and wide tables read worse.
3. Home filters: keep Apply. Recommended: keep (applied), since applying on every change would change 007's behaviour and load.
