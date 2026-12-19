# 003. Forms: checklists and the template builder

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1); open questions take the recommended option and are listed in Decisions for the product owner's later review |
| Phase | 1 |
| Depends on | 001 (host, UI kit, shared service package, infrastructure), 002 (permission sets, feature catalogue row `feat:checklists`, tags and departments) |
| Business spec | [product.md](../../product.md) Forms module. Recorded screens (live portal): `screens/output-live/mapping/operations-audits-and-inspections-template-builder.json`, `not-in-menu-form-build.json`, `not-in-menu-checklist.json`, `not-in-menu-checklist-add.json`, `opened-from-a-screen-checklist-edit-*.json`; live API shapes `screens/output-live/api/*form-api-forms.json`, `*form-api-forms-id.json`, `*form-api-field-types.json`, `*form-api-favourites.json`, `*platform-checklists-enriched.json`. Demo portal: `screens/output-demo/mapping/operations-audits-and-inspections-template-builder.json`. The form builder recording (228 screens of the older admin builder: sections, sub-sections, answer scores, failed answer, mandatory, default comments, hyperlinks, conditional questions) and its `form-builder-palette.json`. |
| Rules used | none |
| Remote / service | web/remotes/forms (new); services/forms (new); services/platform (access grant); web/host (attaches the grant) |

## Why

Every audit runs on a checklist. Before anyone can schedule or run an audit (features 004 and 005), an administrator has to build the checklist: its pages and sections, the questions, how each answer scores, which answer fails, what must be filled in and which questions only appear after a given answer. Audits must also keep pointing at exactly the checklist they ran on, so a checklist is versioned: a published version never changes, and edits go into a new draft.

## Users and goals

| Persona | Goal |
|---|---|
| Administrator (Full licence) | Build, version, publish and archive checklists; reuse answer sets as favourites |
| Template author (Full licence with Edit on Checklists) | Build and edit drafts without archiving |
| Auditor (Lite) and Guest | See the published checklists they are allowed to run (running them is feature 005) |

## User stories

- **US-003-01** As an administrator, I want a list of checklists with status, version, question and section counts, so that I can find and manage them.
- **US-003-02** As an administrator, I want to create a checklist with a name, description, tags and departments, so that it can be found and assigned.
- **US-003-03** As a template author, I want to build pages, sections and questions from ten field types, so that the checklist asks exactly what an audit needs.
- **US-003-04** As a template author, I want to give each answer a score, mark answers as failed, and require a photo or comment for an answer, so that results and follow-up are consistent.
- **US-003-05** As a template author, I want questions that appear only after a given answer, so that auditors see only what applies.
- **US-003-06** As an administrator, I want to publish a draft as a new version, so that audits use a fixed version while I keep editing.
- **US-003-07** As a template author, I want to save answer sets as favourites and reuse them, so that I build faster.
- **US-003-08** As a template author, I want to preview the checklist as an auditor sees it on a phone, so that I can check it before publishing.

## Functional requirements

### Library and checklist details

| ID | Requirement |
|---|---|
| FR-003-01 | The Template builder screen shall list checklists on two tabs, My forms (active) and Archived forms, as cards or as a list (the user's choice, kept for the session). Each shows name, departments, owner, status (Draft, Published, Published with changes), published version, question and section counts and last updated time. |
| FR-003-02 | The list shall have a search box (name, description, tags), filters for status (Published, Draft), department and owner, and sorting by recently updated, name and most used ("most used" counts audits, which arrive with feature 005; until then it sorts by name). It is paged on the server. |
| FR-003-03 | Start from scratch shall create a checklist (name required, description, tags, departments) and open its draft in the builder. The Checklists screen offers the same create and an Edit form for these details. |
| FR-003-04 | Bulk select shall let a user select checklists and archive, publish (latest draft), unpublish or assign to a department in one action, reporting each one that failed and why. |
| FR-003-05 | A row menu shall offer Edit, Preview, Duplicate, Archive (or Restore on the Archived tab). Duplicate creates a new checklist named "Copy of <name>" (numbered if taken) with a draft copied from the latest draft or published version. |
| FR-003-06 | Preview shall show the checklist read-only as an auditor would see it, with its version and counts. |
| FR-003-07 | Archiving hides a checklist from the active list and from starting audits; restoring brings it back with its versions unchanged. Nothing is deleted. |

### Builder

| ID | Requirement |
|---|---|
| FR-003-10 | The builder shall show the checklist name and description (editable inline), its status, an Outline panel listing pages with their question counts, and a Settings panel (name, description, tags, departments, scoring on or off). |
| FR-003-11 | A user shall add, rename, reorder and remove pages; within a page add, rename, reorder and remove sections (with optional help text) and sub-sections one level deep. At least one page remains. |
| FR-003-12 | The field palette shall offer the ten field types: Date and time, Dropdown, Email, Multiple choice, Number, Phone, Rating, Slider, Text, Single choice. Choosing one opens its settings dialog; saving adds the question to the selected section. |
| FR-003-13 | Each question has text (required), optional help text, Mandatory, Default comments (a list of preset comments the auditor can pick), up to five hyperlinks (label and https address) and type settings. |
| FR-003-14 | Type settings, as recorded: Date and time (date only, date and time, or time only); Text (short or long, default text, maximum length); Number (integer, decimal, currency, percentage; unit; default value; optional minimum and maximum); Email and Phone (placeholder; phone default country code); Rating (style stars, faces, thumbs, numeric or hearts; scale 3, 5 or 10; optional labels); Slider (minimum, maximum, step, unit, default value); Dropdown and Single choice (options; single choice shown as buttons or radio); Multiple choice (options; minimum and maximum selections). |
| FR-003-15 | Choice types (Dropdown, Single choice, Multiple choice) have ordered options, each with a label, a colour (from a fixed accessible palette), a score (when scoring is on), a failed flag, "photo required" and "comment required", and an optional N/A option that is excluded from the score. Presets fill the options: Yes / No / N/A; Acceptable / Unacceptable / N/A; Compliant / Low / Medium / High; 1 to 5. |
| FR-003-16 | A question may be conditional: it shows only when an earlier question in the same checklist has one of chosen answers (choice types) or its value meets a comparison (number, rating, slider: equals, greater than, less than). |
| FR-003-17 | Questions can be duplicated, moved (drag, or up and down buttons for keyboard users) within and between sections, and removed. Removing a question that others depend on asks first and clears those conditions. |
| FR-003-18 | Bulk edit shall let a user select questions and set or clear Mandatory, move them to a section, or remove them. |
| FR-003-19 | Search questions shall filter the outline by question text; Filter shall narrow it by field type, mandatory, and "has failed answers". View shall expand or collapse all sections and questions. |
| FR-003-20 | Favourites: from a question's settings, "Save as favourite" stores its field type and settings under a name for the user; the palette lists the user's favourites and adds a question from one. Favourites can be renamed and removed. |
| FR-003-21 | Preview shall show the current draft in a phone-sized frame, page by page, with conditional questions appearing as answers are chosen, scores totalled, and nothing saved. |
| FR-003-22 | The draft saves automatically about two seconds after each change and on leaving the page, and shows Saving, Saved or Not saved. If someone else saved the draft meanwhile, the save is refused and the user is told to reload; nothing is overwritten. |

### Versions and publishing

| ID | Requirement |
|---|---|
| FR-003-30 | A checklist has at most one draft. Publish validates the draft (business rules below), stores it as the next version number, and makes it the published version. The published version can never change afterwards. |
| FR-003-31 | Editing a published checklist starts a new draft copied from the published version. The status is then "Published with changes" until the draft is published or discarded. |
| FR-003-32 | Discard draft returns a checklist to its published version (asks first). A never-published checklist cannot discard its only draft; it can be archived. |
| FR-003-33 | Unpublish takes a checklist out of use for new audits without archiving it; publish makes it usable again with the same or a newer version. |
| FR-003-34 | A version history lists each published version with its number, publisher and time; any version can be previewed, and a new draft can be started from an older version. |
| FR-003-35 | The service shall offer a read endpoint for other modules (schedules, audits, configuration group 3) that returns published checklists in the caller's scope and a given version's content. |

### Access

| ID | Requirement |
|---|---|
| FR-003-40 | The `feat:checklists` row in the permission builder becomes available (no longer "coming soon"). Levels: Read only views checklists and versions; Edit creates and edits drafts and publishes; Full also archives, restores, unpublishes and bulk archives. |
| FR-003-41 | A user sees only checklists in their permission sets' checklist scope; an empty scope means all checklists (002 plan A6). Department-based checklist scope is added by 002 group 3. |
| FR-003-42 | The forms service checks every request itself, from an access grant the platform service signs (architecture decision in plan.md); the browser never decides access. |
| FR-003-43 | Every create, update, publish, unpublish, archive, restore and favourite change writes the activity log. |

## Business rules

- **BR-003-01** Checklist names are unique among a tenant's active checklists (case-insensitive); archived names may be reused.
- **BR-003-02** Publish is refused unless: the draft has at least one question; every question has text; each choice question has at least two options that are not N/A; option labels are unique within a question; when scoring is on, every non-N/A option has a score from 0 to 100; a failed flag is only on options; minimum selections are not above maximum and not above the option count; number, slider and rating ranges are valid (minimum below maximum, step above 0 and not larger than the range, default inside the range).
- **BR-003-03** A condition may only refer to a question that comes earlier in reading order (page, section, position), and to answers that exist on it. Moving questions re-checks this: a move that would break a condition is refused with the names of the affected questions.
- **BR-003-04** Scoring: a question's score is the chosen option's score (multiple choice: the sum of chosen options' scores; its maximum is the sum of the highest option scores up to the maximum selections); the maximum for a question is its highest option score (or capped sum); N/A answers and hidden conditional questions count for neither. The checklist score is total over maximum, as a percentage with one decimal. Feature 005 computes scores on real audits with this rule; 003 uses it for Preview and shows each version's maximum score.
- **BR-003-05** Limits per draft: 50 pages, 100 sections per page, 1,000 questions, 100 options per question, 20 default comments per question, 5 hyperlinks per question (https only), 2,000 characters per question text, total size 2 MB.
- **BR-003-06** Ids of pages, sections, questions and options are generated once and kept across versions, so feature 006 can compare answers to the same question across versions.

## Data

Traced to the live API shapes: forms list (`id`, `formName`, `formCode`, `status`, `version`, `publishedVersion`, `createdAt`, `questionCount`, `sectionCount`), form layout (`layoutVersion`, `layoutStatus`, `layoutStructure` with `scoringType` and pages), field types (`code`, `displayName`, `configSchema`, `isActive`), checklists enriched (`id`, `name`, `description`, `status`, `tags`, `department(s)`) and favourites.

| Entity | Fields |
|---|---|
| Checklist | id, tenant, name, description, tag ids, department ids, owner (user id), status (active, archived), in use (published and not unpublished), published version id, draft revision, created and updated by and at |
| Checklist version | id, checklist, number (1, 2, ...; drafts have none), state (draft, published), content (pages, sections, questions, options, conditions, scoring on or off), question count, section count, maximum score, published by and at |
| Favourite | id, tenant, user, name, field type, settings (including options) |

Tag and department ids belong to the platform service and are stored without a database link (002 plan A15); names are shown through the platform's lists.

## Outputs

None beyond the screens. The version content is the input for schedules (004), audits (005) and reports (006).

## Acceptance criteria

- **AC-003-01** Given an administrator, when they start from scratch with a name, then the checklist appears in My forms as Draft and the builder opens on its draft.
- **AC-003-02** Given a draft with a page, a section and one Single choice question using the Yes / No / N/A preset with scores 1, 0 and N/A, when the administrator publishes, then the checklist shows Published, version 1, 1 question, 1 section, maximum score 1.
- **AC-003-03** Given a published checklist, when someone edits a question, then a new draft exists, the status is Published with changes, and version 1's content is unchanged when read back.
- **AC-003-04** Given a draft whose choice question has one option, when publishing, then it is refused with the question named and nothing is published.
- **AC-003-05** Given question B conditional on question A's answer "No", when A is moved after B, then the move is refused and B is named.
- **AC-003-06** Given two users editing the same draft, when the second saves after the first, then the second save is refused as out of date and the first user's change stays.
- **AC-003-07** Given a user whose permission set limits checklists to one checklist, when they open the Template builder, then they see only that checklist, and reading any other checklist by id is refused.
- **AC-003-08** Given a user with Read only on Checklists, when they open the builder, then no editing controls show, and a save sent directly is refused.
- **AC-003-09** Given a question saved as favourite "Site safety", when the author adds it from the palette in another checklist, then the new question has the same type, settings and options.
- **AC-003-10** Given a checklist with conditional questions, when previewing and choosing the triggering answer, then the conditional question appears and the score updates; choosing N/A leaves the maximum score lower by that question's maximum.
- **AC-003-11** Given an archived checklist, when listing published checklists for audits, then it is not returned; after restore it is.
- **AC-003-12** Given two tenants, when one tenant's user reads checklists, versions or favourites by id from the other tenant, then nothing is returned (cross-tenant test).
- **AC-003-13** Every create, publish, unpublish, archive and restore writes one activity log row with the user and time.
- **AC-003-14** The builder screens pass the automated accessibility checks, and every builder action can be done with the keyboard (including moving questions).

## Out of scope

- Create with AI and Convert document: shown on the recorded screen, but AI drafting needs its own feature and review (AI output is a draft, constitution). The tiles do not appear until that feature ships.
- Template library and import (feature 008).
- Report builder (the builder's step 2, report styles: feature 006).
- Running audits, answer photos, signatures and scoring real answers (feature 005); action plans raised from failed answers (feature 006); the "Action plan" filter arrives with 006.
- Field types only in the older admin builder (Temperature, Image capture, Checkbox, Text only, Button, Group): the live builder dropped them; Temperature is a Number with a unit, Image capture is "photo required" on an answer.
- A reference image on a question: needs the upload mechanism that feature 005 adds for audit photos; added then.
- Associations and department checklists (002 group 3, which starts once FR-003-35 exists).

## Decisions (recommended options, approved by merge)

| # | Question | Decision |
|---|---|---|
| Q1 | Checklists and forms are two lists in the recorded system (platform checklists with name, description, tags; form service layouts with versions). One entity or two? | One checklist entity owned by the forms service; the Checklists screen and the Template builder are two views of it. |
| Q2 | Which field types? | The ten in the live palette and field-type API; older admin-only types are out of scope (see Out of scope). |
| Q3 | Licence ceilings for `feat:checklists` (002 catalogue had Lite edit, Guest read)? | Full: full; Lite: read only; Guest: read only. Building checklists is an administrator task; running them is feature 005's own row. |
| Q4 | Save model: manual save or autosave? | Autosave with a revision check (FR-003-22). |
| Q5 | How does the forms service check access held by the platform service? | A short-lived access grant signed by the platform service (plan, architecture decision ADR-005). |
| Q6 | Unpublish and Assign to department in bulk select? | Unpublish is in (FR-003-33). Assign to department is in the Edit details form and in bulk select. |
