# 016. Plan

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1) |
| Spec | [spec.md](spec.md) |
| Research | [research.md](research.md) |

## Summary

Composition only, no data. The kit gains five small parts (a select rule, a Stat tile, a card header, a chart empty line, optional button content for `FilterButton`) and a wider, centred page canvas. The host recomposes its header from them (search-style Go to, styled company switcher, an account menu that absorbs Display and Sign out). The analytics remote recomposes Home (figure strip, kit cards that keep to their content, one-row filters) and the Brief (figure strip, compact all-clear, two-to-one columns). The visual suite photographs all three at four widths in both themes.

## Constitution check

| Article | Complies | Notes |
|---|---|---|
| 1 Spec before code | Yes | This spec, research, plan and tasks |
| 2 Tenants never see each other | Not touched | No data access changes |
| 3 Entitlement on the server | Not touched | Figures come from responses already filtered by grants (BR-016-01) |
| 4 A submitted audit is evidence | Not touched | |
| 5 Every change is logged | Not touched | Display preferences stay in local storage as in 014 |
| 6 Field first | Yes | Header icons on a phone, tiles two per row, Brief one column below 48rem; 44 px targets |
| 7 Times exact and local | Not touched | |
| 8 Report, never certify | Yes | No such wording |
| 9 AI drafts, people decide | Not touched | |
| 10 Personal data minimised | Yes | The account menu shows the name the session already holds; initials derive from it |
| 11 Boundaries of the build | Yes | Remotes use only the kit from the host; no remote imports another |
| 12 Accessible basics | Yes | Native select kept; account mark named "Account, <name>"; axe at four widths |

## Assumptions

| # | Assumption | Status |
|---|---|---|
| A1 | The company switcher keeps the native `select` with a visually hidden label; the kit styles it with `appearance: none` (R5) | Decided |
| A2 | The account menu is a `FilterButton` with new optional `content` (what the button shows), `buttonLabel` (its accessible name) and `done` (false for a menu: no Done button, and following a link closes it) props; Theme and Density move into it from `DisplayMenu` (R4) | Decided |
| A3 | Initials: the first letter of the first and last words of the session name, upper case; one letter for one word; a person icon when the name is empty | Decided |
| A4 | `--ga-content-max-width` becomes 96rem and `.ga-shell__main` is centred with `margin-inline: auto` inside the space beside the menu (R2) | Decided |
| A5 | `Stat` props: `label`, `value` (node), optional `change` (text), optional `score` (0 to 100, draws an `Instrument` of size `sm`) | Decided |
| A6 | A new `Card` component (the kit has only the `.ga-card` class today) with optional `title` and `action` (a link node the caller renders); with a title it renders a header row | Decided |
| A7 | `LineChart` and `BarChart` take `emptyText`; with no non-null value they render the title and that line only | Decided |
| A8 | Home tiles: Completed (with completed change), Average score (ring, change in points), In progress, Missed ("Not available" when null) | Decided |
| A9 | The Brief tiles: Your actions, Audits to finish, Due this week, Average score; each left out when its part is null | Decided |
| A10 | The host stays within 184 KB; if the header pushes it over, the 014 size rule applies (measure, then trim before any budget change) | Decided: 182.9 KB after T2 |

## API

None.

## Screens and parts

- Kit (`web/packages/ui-kit`): `.ga-select` rule applied to `SelectField`'s select; `Stat` in `src/data/Stat.tsx`; `Card` component with its header; `LineChart`/`BarChart` `emptyText`; `FilterButton` `content` and `buttonLabel`; `.ga-goto` search-style button; tokens: `--ga-content-max-width: 96rem`.
- Host: `HostShell.tsx` header becomes Go to (`.ga-goto`), `CompanySwitcher` (label hidden), `AccountMenu` (initials, name, Theme, Density, My account, Sign out). `DisplayMenu` is folded into `AccountMenu`.
- Analytics Home: `HomeFigures` row of `Stat`; panels rendered in `Card` with title and header link; `.an-panels { align-items: start }`; `FilterPanel` laid out as one wrapping row.
- The Brief: `BriefFigures` row of `Stat` under the header; compact all-clear (`.an-brief__clear`); `.an-brief__columns` 2fr 1fr at 48rem and above.

## Outputs

None.

## Packages

None.

## Versions

Raise the patch version of: host and every remote (kit change, T1 and T3), host (T2), analytics remote (T4, T5).

## Risks

| Risk | Mitigation |
|---|---|
| Host over 184 KB | Reuse `FilterButton`; remove the separate Display button and name link; T2 runs the size check |
| Existing tests and e2e look for the Display button, the name link or Sign out by role | T2 updates host tests and the e2e helpers in the same task; T6 runs the full e2e suite |
| Every screen's pictures change with the wider canvas | T6 regenerates and the product owner approves them, as in 014 |
| A select restyle breaks other forms | The rule targets `.ga-select` only, which `SelectField` adds; T1 runs the kit and all remote suites |
