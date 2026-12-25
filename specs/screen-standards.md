# GetAudits screen standards

The rules every GetAudits screen follows: how a page is framed, how it filters, how it shows figures, lists, builders and wizards, and how it behaves on every device. They are GetAudits' own. The recorded portal (`screens/output-live` and the other recordings, read only) tells us what each page must contain; it never sets the layout, colours, wording or look (product owner, 23-12-2026: "just refer, don't copy paste, and design a new way").

Owner: product owner. Introduced by feature 018. A screen that breaks a rule here is a bug, unless its feature spec names the exception and why. The visual language (colours, type, spacing, motion) is in feature 014 and the handbook's Design page; this page builds on it and does not repeat it.

## 1. Page frame

Wider than a phone, the header stays in place, and the area rail, the page column and the page each scroll on their own, so a long menu never moves the page and the page never moves the menu (product owner, 23-12-2026, #575). The page's footer scrolls with the page. On a phone there is one page scroll and the menu opens as a sheet.

Every page has the same frame, top to bottom:

1. **Breadcrumb** (host, 017 and 023): area, then page. Remotes never draw their own page bar.
2. **Page header** (kit `PageHeader`): the title in Archivo, set wide, one plain sentence saying what the page is for, and on the right at most one primary action. Other actions go in a "More" menu beside it. Export, print and share are always in that menu, never loose buttons.
3. **Toolbar** (section 2), when the page filters or searches.
4. **Figures strip** (section 3), when the page summarises.
5. **Body**: one main card, or a grid of cards that keep to their content height.

Rules:

- One primary button per screen. Destructive actions are never primary and always confirm.
- View switches inside a page (Chart or Table; Active or Archived) use the kit `Tabs` in their segmented form, placed at the top right of the card they switch, not across the page.
- No dead space: a card is as tall as its content; an empty card shrinks to its empty state (section 6).
- The page canvas is centred and at most 96rem wide (016). Wider screens add margin, never stretched columns.

## 2. Filters and search

One toolbar row per page, in this order:

1. **Search box** with a clear placeholder ("Search questions"). Typing filters after a short pause; no search button.
2. **Date range button** showing the range in words ("Last 30 days"). It opens presets (Today, Last 7 days, Last 30 days, This quarter, Custom) and two date fields for Custom.
3. **Filter buttons**, one per common filter (Company, Checklist, Location), each showing its value ("Location: 3"). Each opens a popover with a searchable list and Done.
4. **More filters**: one button for the less used filters. Examples: tags, person seen, custom field values, failed answers only. It opens a side panel on desktop and a full-height sheet on phones, with Apply and Clear.
5. **Applied chips** on the line below, each removable, then "Clear all" and the result count ("128 audits").

Rules:

- Filters apply when a popover closes or a chip is removed; there is no page-level Apply button. More filters applies on its own Apply, because its choices often go together.
- Filters live in the URL, so a link or a reload keeps them; within a module (Analytics), moving between pages keeps them (017 FR-017-09).
- A filter with one possible value (one company) is not shown.
- Never a left column of stacked fields.

## 3. Figures

A summary page opens with a **figures strip**: three to five kit `Stat` tiles in one row. Each shows a label, the figure, and where it exists the change against the previous period of the same length ("+12% on the previous 30 days"). One audit's score is the figure with its audit strip (kit `Score` with `marks`, 023); a score over many audits is the figure with a bar (`ScoreBar`). There are no score rings. Figures come from existing reads; a strip never invents a number the API does not return.

Charts:

- One chart per card, with a title that says what it shows ("Completed audits by day").
- A chart and its table are the same data: the card has a Chart or Table switch, and the table is the accessible form of the chart.
- Status breakdowns (in progress, completed, rejected) are one stacked bar with a legend that shows counts.
- An empty chart says so in one line inside a short card ("No audits in these dates. Try a wider range."), not a blank half-screen.

## 4. Lists

A list page is: page header, toolbar, then one table card.

- Columns: the name first and linked to its record; status as a badge; dates as relative text with the exact time on hover; numbers right aligned.
- One row action is a button; two or more go in the "..." menu at the row end (`rowActions`, 023). Selecting rows shows a bulk bar in place of the toolbar.
- The table header stays in view while scrolling. Column choice and saved views (014) sit at the right of the toolbar.
- Active and archived records share one page, with a joined switch (`ArchiveSwitch`) in the toolbar; there is no separate archive page or "Show archived" box.
- Every list of records offers List and Grid at the end of the toolbar (`DataTable` does this by itself). Set `views={false}` only for a table that is a form, the log of one record or a short summary (FR-023-11).
- A state is a `Status` pill with its words; the colour only repeats them.
- Settings and long forms use `SettingsSection` (name and help at the left, fields at the right) and end in a save bar that stays in view.
- Pagination shows "1 to 25 of 128" and a page size; it hides when everything fits on one page.

## 5. Builders and wizards

**Builder** (the checklist builder, workflow builder):

- Three panes: an **outline** of sections on the left (drag to reorder, jump to a section), the **canvas** in the middle with one card per question, and a **properties** panel on the right for whatever is selected.
- Adding is one "Add" button that opens a menu of field types with icons and one-line descriptions, not a permanent grid of field buttons.
- A question card shows its number, its text, its answer options as chips with their scores, and badges for rules (required, logic, auto fail).
- A save bar stays at the top: draft or published badge, "Saved" or "Saving", Preview, and the primary action (Publish).
- Selecting a question opens its settings in the properties panel, never a dialog over the canvas. The panel heads with the question type and its Required switch, then folding groups in a fixed order: **Answers** (each answer with its score, colour, failed and not-scored marks, default comments), **Help** (help text and picture), **Rules** (photo or comment required, show this question when), **Follow-up** (what a failed answer triggers, such as an incident role), **Details** (tags and the rest). Groups the question type does not use are not shown. Changes save as they are made; there is no Save or Cancel in the panel.
- Saved answer sets (the user's favourites and common presets such as Yes, No, N/A) appear at the top of the Add menu as one-click choices, drawn as small answer chips, not as a permanent side list.
- Selecting a section shows the section's own settings (title, help) in the same panel.

**Wizard and choice screens** (Get started):

- The first screen offers its paths as large cards (Start from a template, Start from scratch, Build it for me), each with an icon, one sentence and what happens next. Not tabs.
- A gallery shows cards in a responsive grid with a search box and filter chips (industry) above it. Each card shows the name, a one-line description and the question count.
- A detail screen shows the preview on the left and a summary panel on the right (name, description, question count, the primary action "Use this template"), which stays in view while the preview scrolls.

## 6. States

- **Loading**: kit `Skeleton` in the shape of the content, never a lone spinner on a blank page.
- **Empty**: what is missing, why, and the next step as a button where the user can act ("No checklists yet. Start from a template.").
- **Error**: what failed in plain words, and Try again. Other cards on the page keep working.
- **Partial**: when one card fails, the page says so on that card only (015).

## 7. Every device

GetAudits works the same on every device; only the layout changes. Widths are tested at 360 (small phone), 390 (phone), 820 (tablet portrait), 1280 (laptop) and 1920 (wide desktop) pixels, in light and dark.

| Width | Layout |
|---|---|
| Below 48rem (phones) | One column. The six areas are a bar at the bottom of the screen; an area's pages open from the Menu button. Toolbar: search on its own line, then one "Filters" button that opens a full-height sheet with every filter; applied chips scroll sideways. Tables become stacked cards (name, status, two key fields, More). Dialogs and side panels open as full-height sheets. The primary action sits in a bar fixed to the bottom. Builder: canvas only; outline and properties open as sheets. |
| 48rem to 64rem (tablets) | The area rail stays; an area's pages open over the screen. Toolbar wraps onto two lines. Figures strip two per row. Builder: outline and canvas; properties open as a side panel over the canvas. Gallery two columns. |
| 64rem to 96rem (laptops) | Area rail and page column, one toolbar row, figures in one row, builder in three panes, gallery three columns. |
| Above 96rem (wide) | Same as laptop, centred, with margin. Gallery four columns. |

Rules:

- No sideways scroll on any page at any width, except inside a table card, which scrolls on its own and is keyboard reachable (014).
- Touch targets are at least 44 by 44 pixels on touch screens (`pointer: coarse`), 32 elsewhere.
- Layouts that sit inside cards use container queries, so a card lays out by its own width, not the screen's.
- Respect device safe areas (`env(safe-area-inset-*)`) for the bottom bar and sheets.
- Text never shrinks below 14 pixels; long names wrap, they are not cut without a way to read them.
- Landscape phones get the tablet layout when they are 48rem or wider.
- Reduced motion is honoured (014).

## 8. Accessibility

WCAG 2.2 AA on every screen, both themes, every width: axe finds no violation in the visual suite; every control has a visible label or a name that contains its visible text; focus is always visible and returns to the control that opened a popover, sheet or dialog; charts have their table.

## How a screen is checked

- The visual suite photographs it at the five widths in both themes, and checks there is no sideways scroll and no axe violation.
- A reviewer checks it against sections 1 to 6 with the feature's spec.
- `specs/screen-coverage.md` lists which recorded pages each screen covers.
