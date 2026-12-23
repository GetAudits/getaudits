# 014. Design language: "The Private Ledger"

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1); open questions take the recommended option and are listed at the end for the product owner's later review |
| Phase | 8 |
| Depends on | 001 (UI kit, host shell), 005 (audit submit), 006 (reports), 007 (analytics scores), 012 (module versions) |
| Business spec | Product owner, 22-12-2026: "redesign plan, whole new way of thinking, user has to feel rich and sophisticated when using this GetAudits system"; "side menu and each screen tabs not looking, and filter sections also" |
| Rules used | none |
| Remote / service | `web/packages/ui-kit`, `web/packages/host-contract` (optional menu fields), `web/host`, every remote's `remote.json` and its tabs, filters and score displays; no service changes |

## Why

GetAudits works, but it looks like an admin tool: placeholder colours (the token file still says so), the system font, bright blue buttons, bordered tables and a flat list of links. Buyers and daily users judge a product's care and trustworthiness by how it looks and feels before they judge its features. The product owner wants users to feel they are using something rich, calm and sophisticated, and named three places that look wrong today: the side menu, the tabs on each screen and the filter sections.

The idea: **GetAudits is a private ledger, not a back office.** The user is treated like a private-banking client reading a statement. Luxury is restraint (fewer colours, fewer borders, more space, one confident figure per screen); precision is the ornament (fine type, aligned figures, exact times); the product prepares, the user decides.

## Users and goals

| Persona | Goal |
|---|---|
| Owner or manager | Sees at a glance what matters, trusts what they see, is proud to show it to a client |
| Auditor (often on a phone) | Moves through an audit calmly, with large targets and no clutter |
| Administrator | Finds any screen or record fast; long lists stay readable |
| Buyer evaluating the product | Sees a finished, premium product in the first minute |

## User stories

- **US-014-01** As any user, I want one calm, consistent look in light and dark, so that the product feels finished and trustworthy.
- **US-014-02** As any user, I want a side menu grouped by what I do, with icons, that I can collapse, so that I find modules quickly and get more room for work.
- **US-014-03** As any user, I want tabs that look and behave the same on every screen, so that I always know where I am.
- **US-014-04** As a manager, I want filters as a compact toolbar with the applied filters shown as chips, so that lists stay the focus and I can see and undo what I filtered.
- **US-014-05** As an administrator, I want to press Ctrl+K and jump to any module or screen, so that I never hunt through menus.
- **US-014-06** As a manager, I want audit scores drawn the same way everywhere, so that I read them at a glance.
- **US-014-07** As an auditor, I want a clear, dignified confirmation when I submit an audit, so that I know it is recorded.
- **US-014-08** As a user who prefers less motion or more density, I want my choices remembered, so that the product fits how I work.

## Functional requirements

| ID | Requirement |
|---|---|
| FR-014-01 | The UI kit shall define one design language as tokens: palette for a light and a dark theme in the brand colours (vibrant blue and navy, with dark slate and white), type scale of 7 steps, 8 px spacing scale, radii, shadows, motion durations and easing, and two densities (Comfortable, Compact). Components use tokens only, never raw colours. |
| FR-014-02 | Text shall use an interface sans with tabular figures, and titles and hero figures a display serif; both fonts are self-hosted under an open licence, Latin subset, `font-display: swap`. |
| FR-014-03 | The vibrant blue accent shall mark only precious things: score rings, the seal, the active menu marker and the active tab underline. Accent text uses the accent text token. |
| FR-014-04 | The side menu shall group modules under headings (Operate, Set up, Insights), show an icon and label for each, mark the active module with a vibrant blue bar, collapse to icons only, and on narrow screens fold into a "Menu" button naming the current module that opens and closes the list. Group and icon come from each remote's `remote.json`; a remote without them goes under "More" with a default icon. |
| FR-014-05 | The UI kit shall provide one `Tabs` component (WAI-ARIA tabs pattern: arrow keys, Home, End, roving focus, automatic or manual activation) with an optional count per tab and a segmented style; every remote shall use it instead of its own copy. |
| FR-014-06 | The filter bar shall be a single toolbar: search first, then compact filter buttons that open a small popover, applied filters shown as removable chips with "Clear all", and an optional result count. Existing `FilterBar` callers keep working. |
| FR-014-07 | The host shall open a command palette on Ctrl+K (Cmd+K on Mac) listing every module the user may open (screens inside a module are a later addition, out of scope here); it is keyboard only capable and loads lazily. |
| FR-014-08 | The UI kit shall provide `Instrument` (a score ring with the figure in the display serif) and every audit score display (audits, reports, analytics) shall use it. |
| FR-014-09 | On audit submit the audits remote shall show the seal confirmation: "Submitted and recorded", with the time in the location's time zone and the auditor's name. It never uses the words certified, compliant or approved. |
| FR-014-10 | Empty states shall be typographic (a serif line and one next action), and loading states shaped skeletons, not spinners, in every remote. A skeleton still announces loading: it is a status region (`role="status"`, `aria-busy`) with a visually hidden label, and its grey bars are decoration. |
| FR-014-11 | Theme (light, dark, system), density and menu collapse shall be remembered per user on the device. |
| FR-014-12 | All motion shall use the motion tokens (150 to 250 ms, one easing). Under `prefers-reduced-motion` changes happen at once instead of moving: end states, focus, the active marker and loading status stay visible; only the movement goes. |
| FR-014-13 | Fonts shall have their own size budget, checked in CI; the host first-load JavaScript budget stays as it is. |

## Business rules

- Status is never shown by colour alone: every status colour comes with an icon or a word.
- The accent is kept for the uses FR-014-03 names (score rings, the seal, the active menu marker, the active tab underline); no other element uses it, so a screen may show all four at once but nothing more.
- The seal and the report wording follow Article 8: they record an act, never certify (FR-014-09).

## Data

No new tables. `remote.json` and the manifest's `RemoteEntry` gain two optional fields, `group` (`operate`, `setup`, `insights`) and `icon` (an icon name from the UI kit); older manifests without them stay valid. Device preferences (FR-014-11) are kept in local storage under a key that includes the user id, never personal data beyond that id.

## Outputs

No new exports. Report PDFs adopting the same language is feature 015 or later (out of scope).

## Acceptance criteria

- **AC-014-01** Given the new tokens, when the contrast test runs, then every text pair reaches 4.5:1 and every control boundary, focus ring and accent mark reaches 3:1, in both themes.
- **AC-014-02** Given a user with modules in all three groups, when the shell loads, then the menu shows Operate, Set up and Insights in that order, each module with its icon, the active one marked, and a module that names no group under a fourth heading, More, after them; a keyboard user can collapse and expand it, and collapsed links keep the module name as their accessible name; the choice is remembered after a reload.
- **AC-014-03** Given any screen with tabs, when a keyboard user presses Right, Left, Home and End, then focus and selection move as the WAI-ARIA tabs pattern says, and no remote contains its own tabs component.
- **AC-014-04** Given a list with filters, when the user sets two filters, then two chips show, removing one clears that filter only, "Clear all" clears both, and the list updates each time.
- **AC-014-05** Given a signed-in user, when they press Ctrl+K and type part of a module name, then only modules they may open are listed and Enter opens the chosen one.
- **AC-014-06** Given an audit with a score, when it is shown in audits, reports and analytics, then each uses `Instrument` with the same figure.
- **AC-014-07** Given an auditor submitting an audit, when the submit succeeds, then the seal shows "Submitted and recorded" with the local time and name, and a test asserts the words certified, compliant and approved do not appear.
- **AC-014-08** Given reduced motion is set, when the e2e suite runs, then no element animates.
- **AC-014-09** Given a production build, when CI runs the size checks, then the host stays within 180 KB, each remote within its budget and the fonts within the new fonts budget.
- **AC-014-10** Given each built screen, when the visual snapshot suite runs in light and dark, then the snapshots match the approved ones and axe reports no serious or critical issue.

## Out of scope

- The Brief, a new home that gathers what needs the user from several services: it needs a new read API, so it is its own feature (015).
- Report PDF restyle ("The Statement"): with or after 015.
- The marketing site (`site/`).
- Any change to services, data, entitlement or tenant rules.

## Open questions

Each took the recommended option; the product owner may change any of them later.

1. Brand colours: answered by the product owner on 22-12-2026, vibrant blue and navy with dark slate and white; exact hex values were not given, so the plan chose values in those families (plan.md, Tokens). Swap them in `tokens.css` when the brand hex values are known.
2. Fonts: Newsreader with Inter (taken), Fraunces with Inter, or system fonts only.
3. Default theme: follow the device setting, light when unknown (taken), or dark by default.
4. Seal: short embossed animation (taken) or plain confirmation.
5. Menu groups: Operate (Audits, Schedules, Actions, Media, Notifications), Set up (Configuration, Forms, Workflows), Insights (Analytics, Reports, Copilot) (taken).

Raised while building (T13, T4), for the product owner:

6. Empty states: 17 of 108 offer a next action. Choosing the right action for each of the others is a product call, so none were invented; recommended: add them screen by screen as a follow-up.
7. First visual snapshots: the first CI run on `main` leaves every screen's shot in the `visual-unapproved` artifact; someone has to look at them and approve them (README, Design language). Recommended: the product owner reviews them once, then changes are reviewed with each pull request.
8. Host size: the host's first load is 183.0 KB of its 184 KB budget. The next addition to the shell needs a trim or a recorded raise; recommended: decide when it comes, as T10 did.
