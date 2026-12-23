# 016. Research

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1) |
| Spec | [spec.md](spec.md) |

## Inputs read

- spec.md (23-12-2026); the product owner's screenshots of the live Home and Brief (23-12-2026); 014 and 015 specs and plans; constitution.md (Articles 6 and 12).
- Code: `web/packages/ui-kit/src/kit.css` (shell, header, sidebar), `tokens.css`, `data/FilterBar.tsx` (`FilterButton`), `charts/charts.tsx` (`LineChart`, `BarChart`); `web/host/src/shell/HostShell.tsx` (`CompanySwitcher`, `DisplayMenu`, the header), `web/host/src/host.css`; `web/remotes/analytics/src/home/HomePage.tsx`, `home/panels.tsx`, `filters/FilterPanel.tsx`, `analytics.css`, `brief/BriefPage.tsx`; `services/analytics/src/getaudits_analytics/routes/home.py` (`HomeOut`, `AuditCounts`, `ScoreSummary`); `web/budgets.json`.

## Questions to answer

| # | Question | Finding | Source |
|---|---|---|---|
| R1 | Why are Home cards so tall? | `.an-panels` is a grid with the default `align-items: stretch`, so every card in a row takes the height of the tallest, which is the score trend with two charts. `align-items: start` fixes it without changing the grid. | `web/remotes/analytics/src/analytics.css` (`.an-panels`) |
| R2 | Why is the right of a wide screen blank? | `.ga-shell__main` has `max-width: var(--ga-content-max-width)` (80rem) and no centring, so on a 1920 px screen beside the menu about a quarter of the width is unused. | `kit.css` (`.ga-shell__main`), `tokens.css` (`--ga-content-max-width`) |
| R3 | What makes up the header today? | A ghost "Go to" button, `CompanySwitcher` (a kit `SelectField` with a visible "Company" label, a native select), `DisplayMenu` (a `FilterButton` holding Theme and Density), a name `Link` styled `.ga-user-name` and a Sign out `Button`. | `web/host/src/shell/HostShell.tsx` |
| R4 | Can the account menu reuse an existing popover? | Yes. `FilterButton` already gives a button that opens a panel, closes on Escape and outside clicks, returns focus and aligns to the end; `DisplayMenu` uses it. It takes a text `label`, so it needs an optional way to show the initials mark while keeping an accessible name. | `web/packages/ui-kit/src/data/FilterBar.tsx` |
| R5 | Does the kit style a select? | No select rule exists in `kit.css`; selects show the browser's look, which is the drop-down in the screenshot. A rule with `appearance: none`, the kit border, radius and an inline chevron keeps the native element (keyboard, screen readers, mobile pickers). | `kit.css` (no `appearance` rule) |
| R6 | What do the charts do with no data? | `LineChart` draws its axes and legend from whatever points it gets; `ScoreTrend` passes the month list straight in, so an empty period shows empty axes. | `charts/charts.tsx` (`LineChart`), `home/panels.tsx` (`ScoreTrend`) |
| R7 | Which Home figures exist for the Stat tiles? | `audits_summary.current` has `completed`, `in_progress`, `total`, `missed`; `score_summary` has `average_score`, `previous_average`, `change`; `audits_summary.completed_change` gives completed's change. | `routes/home.py` (`AuditCounts`, `AuditsSummary`, `ScoreSummary`) |
| R8 | Which Brief figures exist? | `actions.total`, `drafts.total`, `upcoming.total` (each null when not allowed or unavailable) and `position` (score, change). | `routes/brief.py`, 015 plan (API) |
| R9 | How much room does the host have? | Budget 184 KB, at 183.0 after 015. The account menu reuses `FilterButton` and the Display controls move inside it, so the change should be close to neutral; T2 measures it. | `web/budgets.json`, 015 tasks (T6 log) |

## Compliance rules touched

| Rule | How |
|---|---|
| Article 6, field first | Header collapses to icons on a phone; Stat tiles wrap to two per row; the Brief stays one column below 48rem |
| Article 12, accessible basics | The select keeps its native element and its label as the accessible name; the account mark has the name "Account, <name>"; axe at four widths in T6 |
| Article 8, report, never certify | No wording added that claims compliance |

## Existing code and reuse

`FilterButton`, `Instrument`, `EmptyState`, `PageHeader`, `Icon` and the 014 tokens are reused. New kit parts are small: the Stat tile, a `Card` component with its header (only the `.ga-card` class exists today), the select rule, the chart empty line and an optional button content for `FilterButton`. No new package.
