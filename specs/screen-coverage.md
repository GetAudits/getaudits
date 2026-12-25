# Screen coverage

Every screen in the recordings (`../../GetAudits/screens`, read only) mapped to the feature that builds it, so nothing is missed (product owner, 19-12-2026: all recorded screens are in scope). Update a row's status when its pull request merges. Recording names: live portal (`output-live`), demo portal (`output-demo`), admin, full portal, analytics, form builder and get started recordings (the other `output-*` folders).

Status: **Built** (merged to `main` with tests), **In progress** (feature has an approved plan), **Planned** (feature listed, spec not written yet).

Last checked 19-12-2026 against: live portal 17 menu entries and 39 pages, demo portal 36 pages, admin recording 22 menu entries and 276 screens, full portal 71 screens, analytics 105, form builder 228, get started 277.

## Configuration (001, 002)

| Screen | Recordings | Feature | Status |
|---|---|---|---|
| Sign-in, company switcher, menu by access | live, demo | 001 | Built |
| Sign up for a free trial | new screen, no recording | 021 | Built (sign-up at `/sign-up`, 14-day trial, days left for the Owner; e2e `sign-up.spec.ts`) |
| Plans and prices, trial welcome, choosing a plan | new screens, no recording | 022 | Built (prices on sign-up, welcome on Get started, plan cards and thank-you in Billing; e2e `trial-to-paid.spec.ts`) |
| Companies list, add, edit, archive | live, demo, admin (Company/Dept) | 001 | Built |
| Locations list, add, edit, archive | live, demo, admin | 001 | Built |
| Users list, invite, edit, archive, restore, people tree, licence seats | live, demo, admin | 002 T5, T9 | Built |
| Roles list, new role, edit, archive | live, demo, admin | 002 T6, T10 | Built |
| Permissions (permission sets), new permission, preview access | live, demo, admin (Advanced > Permissions) | 002 T7, T10, T10b | Built; per-row extra capabilities (lock audit date, skip, reassign, reopen) arrive with the audits and schedules rows in 004 and 005 |
| Tags and categories | live, demo, admin (report tags) | 002 T13, T13b | Built |
| Departments, add department | live, demo | 002 T14, T20 | Built (checklists through the row's Checklists action) |
| Custom fields | live, demo, admin | 002 T15, T20 | Built (associations column and filter) |
| Location hierarchy | live | 002 T16 | Built |
| Associations, new association | live, demo | 002 T19, T20 | Built |
| Departments' checklists, checklist part of data access | live | 002 T19, T20 | Built (by checklist, department or tag; end to end in `web/e2e/tests/forms.spec.ts`) |
| Verify it's you (second sign-in step) | demo | 001 sign-in (Cognito) | Gap: MFA step not built; add to 002 T18 scope or a 001 follow-up |

## Forms and audits (003, 005)

| Screen | Recordings | Feature | Status |
|---|---|---|---|
| Checklists list, add, edit | live, admin (Forms/Checklists) | 003 | Built (003 T7, T11) |
| Template builder, form builder (palette, items, pickers, scoring, logic) | live, demo, form builder (228 screens), admin | 003 | Built (003 T6 to T15: library, builder, field dialogs, favourites, conditions, bulk edit, publish, versions, preview; end to end in `web/e2e/tests/forms.spec.ts`); Create with AI and Convert document deferred to their own feature, template library built in 008 |
| Audits settings | live ("Coming soon"), demo (message templates, distribution list, report templates) | 006 T21, T26 | Built (moved from 005: the demo's settings are report and notification settings) |
| Start a new audit (start with location or with checklist, setup fields, from an occurrence) | live, demo | 005 T12 | Built |
| Run and submit an audit (pages, sections, field types, photos and documents, offline, score) | live, demo (audit pages after Start) | 005 T13 to T16 | Built (offline answers and files, photos and PDF files, submit checks, read-only view with reopen, archive and activity) |
| Manage reports list (columns, filters, archived, start audit) | live, demo, admin | 005 T11 | Built (the list; export, saved views and the report document stay in 006) |
| Group audit, person seen | admin | 009 T20 to T22 | Built (people seen and group audits in configuration, person seen asked at start where the checklist asks, a group starts one audit per checklist; e2e `group-audits.spec.ts`) |
| Audit trail (tenant-wide user actions log) | admin | 009 T16, T17 | Built (every module's activity log in one trail with filters and CSV export; e2e `governance.spec.ts`) |
| Audit workflow | admin | 009 (workflows) | Built (009 T5: list, editor with scope, conditions and levels, archive and restore) |

## Schedules (004)

| Screen | Recordings | Feature | Status |
|---|---|---|---|
| Schedules list, status tabs, add schedule (four steps) | live, demo, admin | 004 T10, T11 | Built: list, tabs and filters (T10); add, edit and clone schedule in four steps (T11) |
| Calendar and summary views | live, demo | 004 T13 | Built |
| Row actions: view, activity, edit this event, edit this and following, clone, reassign, skip, lock, archive; archived schedules | demo | 004 T12 | Built: occurrence side panel (edit this event, edit this and following, reassign, skip, lock), View schedule with activity, clone, archive and restore |
| Import schedules (template download and import) | admin | 004 T14 | Built |
| Action plan schedules ("Tasks and actions > Schedules", coming soon) | demo | 009 T23, T24 | Built (task schedules that raise actions daily, weekly or monthly, with list, calendar and editor; e2e `schedules-webhooks.spec.ts`) |

## Reports, actions and notifications (006)

| Screen | Recordings | Feature | Status |
|---|---|---|---|
| Manage reports (export, saved views, report document), configure report settings | live, demo, admin | 006 T4, T17, T20 to T22 | Built (export and saved views on the list; report document, PDF, share link and report settings; the list itself is 005 T11; end to end in T30) |
| Summary reports (audits and actions) | demo, admin | 006 T21, T22 | Built (filters, CSV and PDF downloads) |
| Report styles | admin | 006 T21, T22 | Built (report settings: parts, order, texts, logos, preview) |
| Email templates, distribution rules | live, admin | 006 T24, T26 | Built (templates with placeholders and preview; rules by checklist and location with people, roles, a level and addresses) |
| Manage actions, assignee, assigned actions, action settings | live, demo, admin (action plan) | 006 T5 to T17 | Built (list with overview, filters, export and saved views; action page with evidence and resolution; my actions; action settings and assignee rules; actions on audit questions; third-party assignee page with emailed codes; end to end in T30) |
| Action plan extension review | live | 006 T9, T14 | Built (request, one pending at a time, approve or reject with the due date change) |
| System notifications, custom notifications, delivery log | demo, admin | 006 T24 to T26 | Built (system on or off, channels and user control; custom triggers, scope and escalation; delivery log with filters and CSV; in-app list and my preferences) |
| Broadcast, channels | demo, admin | 006 T25 to T27 | Built (email and in-app channels, 006 Decisions Q6; broadcasts managed in the notifications module and shown by the host as banners with Acknowledge) |
| Automations (coming soon) | demo | 009 | Not built: the recording is a concept page that defines nothing to build (009 Decisions Q6) |

## Analytics (007)

| Screen | Recordings | Feature | Status |
|---|---|---|---|
| Home dashboard | live, demo | 007 | Built (T18) |
| Analytics dashboard, summary, trends, performance, performance analysis | analytics | 007 | Built (T19) |
| Action plan analytics, incident and incident dashboard | analytics | 007 | Built (T20) |
| Smart search, dynamic search, export, data export, analytics settings | analytics | 007 T13, T20 | Built (T20) |
| Insights: audits, actions, schedules, locations | admin | 007 T14, T20 | Built (T20) |

## Get started and templates (008)

| Screen | Recordings | Feature | Status |
|---|---|---|---|
| Get started flow | admin, get started | 008 | Built (008 T4, T6: first sign in redirect, five tabs, industry step, Build it for me, Request a template, My requests, Learn; end to end in `web/e2e/tests/get-started.spec.ts`) |
| Template library by industry, preview and chart per template | get started (277 screens) | 008 | Built (008 T1, T2, T5, T7 to T10: 105 templates in 21 industries written for GetAudits, search, industry filter, Preview, Sample report with a score by section chart and table, Use this template) |

## Demo-only modules (009)

| Screen | Recordings | Feature | Status |
|---|---|---|---|
| Pending approvals, workflows | demo, admin (audit workflow) | 009 T1 to T6 | Built (Pending approvals, the approval page with signatures; e2e `approvals.spec.ts`) |
| Media gallery | demo, admin (gallery) | 009 T7 to T10 | Built (gallery with filters, search and detail; media reports as PDF; e2e `media.spec.ts`) |
| Billing and subscriptions, payments and plans | demo, admin | 009 T18, T19 | Built (Razorpay hosted checkout, invoices, seats, renewal banner; e2e `billing.spec.ts`) |
| Governance | demo | 009 T14 to T17 | Built (location capture at start and submit, photo stamps, date format; e2e `governance.spec.ts`); sign-in settings follow in 009 T28 to T31 |
| Management view | demo | 009 T11, T13 | Built (management, contracts and benchmarking tabs; e2e `management.spec.ts`) |
| Configuration health | demo | 009 T12, T13 | Built (checks with status and fix links; e2e `management.spec.ts`) |
| API and webhooks | demo | webhooks 009 T25, T26; API keys and the public API 011 | Built (webhooks with signed delivery, retries, pause, delivery log and secret rotation; e2e `schedules-webhooks.spec.ts`; API keys and public API in 011) |

## Copilot and AI (010)

| Screen | Recordings | Feature | Status |
|---|---|---|---|
| Copilot (AI assistant) | live | 010 T7 to T9, T13 | Built (answers streamed into an announced log, figures linked to Analytics, conversations kept 90 days, checklist draft cards; e2e `copilot.spec.ts`) |
| AI settings | none (010 spec: the only way to turn AI on) | 010 T2, T3, T9 | Built (notice accepted by an administrator, on and off, the month's usage; e2e `copilot.spec.ts`) |
| Create with AI | live (forms library tile, 003 spec) | 010 T4, T5, T11, T13 | Built (draft in preview, Use this draft, AI draft label until the first saved edit; e2e `copilot.spec.ts`) |
| Convert document | live (forms library tile, 003 spec) | 010 T6, T11 | Built (PDF, Word or photos, unreadable items listed with their page, files deleted within a day) |
| AI insights tab on the management view | none (009 spec Q7) | 010 T12 | Built (three to five observations with figures and links, kept for the day, 5 refreshes a day) |

## Layout by screen standards (016, 017, 018)

These features change how existing screens look and behave on every device, not what they hold. Each screen keeps its row above; this table records the shared layout work and the screens it reshaped. The rules are in [screen standards](screen-standards.md).

| Work | Screens | Feature | Status |
|---|---|---|---|
| Composed header: Go to, company picker, account menu | every screen | 016 | Built |
| Side menu lists each module's pages; in-page link bars removed; breadcrumb | every screen | 017 | Built |
| Filters in one toolbar with "More filters", a phone sheet, chips and Clear all; tables as cards in narrow space; full height dialogs on phones; 44 pixel touch targets | every list | 018 T1, T2 | Built |
| Figures above the dashboard, one filter toolbar, chart or table on one card, Export under More | analytics dashboard, summary, trends | 018 T3 | Built |
| Ways to get started as cards, industry chips, template page with a side panel | get started, template library, template page | 018 T4 | Built |
| Question settings in the right panel with autosave, saved answer sets in the Add menu, panes by width | form builder | 018 T5 | Built |
| Question settings: enabled, reference picture, email on failure, action required, tags; picture in the audit run | form builder | 019 T1 to T5 | Built |
| Visual suite at 360, 390, 820, 1280 and 1920 pixels | the screens above | 018 T6 | Built |

## Not yet assigned in product.md

These screens are recorded but had no feature before this check. Each is placed above with the recommended feature; the feature's spec must include it.

| Screen | Recording | Placed in |
|---|---|---|
| Copilot (AI assistant) | live | 010 Copilot and AI drafting on Amazon Bedrock ([spec](features/010-copilot/spec.md), built: see Copilot and AI above) (product owner, 20-12-2026; 007 spec Q2); AI output labelled as a draft |
| Verify it's you | demo | 006 T11, T16 (the third-party assignee code) |
| Group audit, person seen | admin | 009 |
| Audit trail (tenant-wide) | admin | 009 |
| Configuration health, API and webhooks | demo | 009 (health, webhooks); 011 (API keys, public API) |

Out of scope: the demo portal's internal test page.
