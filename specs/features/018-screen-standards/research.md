# 018. Research

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1) |
| Spec | [spec.md](spec.md) |

## Inputs read

- spec.md (23-12-2026). The product owner's messages and pictures of 23-12-2026: a side menu, a recorded portal page, and the recorded checklist builder with a question's settings panel. All were read for content only (BR-018-01).
- Recordings (read only), for what the pages contain:
  - the analytics recording: 105 screens, among them dashboard, summary, trends, performance, export and the filter panel;
  - the form builder recording: 228 screens;
  - the get started recording: 276 screens, among them industry template lists, template previews, start from template, start from scratch and build it for me;
  - `screens/output-live/screenshots` (checklist and form build pages).
- Code:
  - `web/packages/ui-kit/src` (component list, `kit.css` media queries, `data/FilterBar.tsx`);
  - `web/remotes/analytics/src` (`filters/FilterPanel.tsx`, `pages/DashboardPage.tsx`, `SummaryPage.tsx`, `TrendsPage.tsx`);
  - `services/analytics/src/getaudits_analytics/routes/summary.py`;
  - `web/remotes/forms/src` (`App.tsx`, `get-started/GetStartedPage.tsx`, `builder/BuilderPage.tsx`, `builder/fields/*`, `forms.css`).
- Specs: 016 plan (`Stat`, `Card`, the 96rem canvas); 017 spec (page bars removed, filters kept between pages).

## Questions to answer

| # | Question | Finding | Source |
|---|---|---|---|
| R1 | What must the analytics pages contain, by the recordings? | Count figures (audits, locations, checklists, auditors), audits over recent days, a status breakdown (in progress, pending, completed, rejected), and a chart linked to a list. A filter set of dates, company, checklist, person seen, location, auto fail and custom fields; trends add choice pattern and choice text, with a chart or table switch. Summary exports to PDF. | analytics recording, dashboard, filter, summary and trends screens |
| R2 | What do our analytics pages show today? | The Dashboard is a question table only. Filters sit in a wrapping bar: Audit date (two fields), Company, Checklist, Location, Location tag, Person seen, Custom field and Failed only, with Apply and Reset. Trends already switches chart and table, using a select. | `DashboardPage.tsx`; `FilterPanel.tsx` lines 160 to 197; `TrendsPage.tsx` |
| R3 | Can the Dashboard show figures without a new API? | Yes. `/summary` returns completed, average, lowest and highest score, failed answers, the score bands, and in progress when the tenant includes it, for the same filters. | `routes/summary.py` (`SummaryFigures`) |
| R4 | Do reference filters we lack (auto fail, choice pattern) exist in our API? | Not as dashboard-wide filters. Trends has its own answer-choice control. Adding them is new behaviour, so it is out of scope here (BR-018-02, BR-018-03). | `FilterPanel.tsx`; `TrendsPage.tsx` |
| R5 | What does Get started contain, by the recordings? | Three ways in (from a template, from scratch, build it for me), template lists by industry, and a template preview with a description, a question count and a use action. Help and contact panels sit beside it. | get started recording, template-list and preview screens |
| R6 | What does our Get started do today? | Tabs (Start from template, Start from scratch, Build it for me, Request a template, Learn), then an industry select with Show templates. | `GetStartedPage.tsx` line 102 (`Tabs`), line 179 (`SelectField`) |
| R7 | What does the recorded builder contain? | A field palette (button, text, number, date, date time, list, radio, temperature, checkbox, image, section, group), saved and popular answer sets, sections and sub-sections with numbered questions, and answer chips with scores. A question's settings panel holds required and enabled, answers (default comments, default value, score, colour), help, picture, email notification, action plan, tags and hyperlink. | form builder recording; product owner's picture, 23-12-2026 |
| R8 | What does our builder have today? | Three columns (`minmax(200px,260px) 1fr minmax(220px,300px)`) of outline, canvas and a Settings side panel for the checklist, collapsing to one column below 1100px. Question editing is a `Dialog` (`FieldDialog`) with: label, mandatory, answers (score, colour, failed, N/A), default comments, help text, photo and comment required, show this question (conditions), incident role, person seen and favourites. Saves as a draft automatically (`useDraft`, Save status). No per-question email notification, action plan or hyperlink. | `forms.css` lines 226 to 238; `BuilderPage.tsx`; `fields/FieldDialog.tsx`; `grep` of field labels |
| R9 | What responsive support exists? | Kit: one phone breakpoint (48rem) in four rules, plus reduced motion. Forms: one rule at 1100px. Analytics: none. No container queries outside the Brief (015). | `grep @media` over `kit.css`, `forms.css`, `analytics.css` |
| R10 | Which kit parts exist to build on? | `PageHeader`, `FilterBar`, `FilterButton`, `FilterChips`, `DateRangeField`, `SearchBox`, `Tabs`, `DataTable`, `Dialog`, `SidePanel`, `EmptyState`, `Skeleton`, `LineChart`, `BarChart`, `Instrument`, `Stepper`; `Stat` and `Card` arrive with 016 T3. | kit exports |
| R11 | Widths to test | 360 is the narrowest common phone CSS width and 390 the common modern phone. 820 is a portrait tablet, 1280 a laptop and 1920 a wide desktop. The visual suite today uses 390, 820 and 1440 (015, 017). | `web/e2e/tests/visual.spec.ts` |

## Decisions carried to the plan

- No new API and no new question settings (R4, R8); the missing reference settings are open question 5.
- Dashboard figures come from `/summary` (R3).
- Breakpoints become tokens at 48rem, 64rem and 96rem (R9).
