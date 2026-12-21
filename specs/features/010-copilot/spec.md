# 010. Copilot and AI drafting on Amazon Bedrock

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1); open questions take the recommended option and are listed in Decisions for the product owner's later review |
| Phase | 4 |
| Depends on | 001 (platform, access grants, infrastructure), 002 (users, locations, settings pages), 003 (checklists and the template builder), 007 (analytics figures), 009 group 6 (management view, for the AI insights tab) |
| Business spec | Product owner, 20-12-2026: AI uses Amazon Bedrock; Copilot, Create with AI, Convert document and AI insights form one feature (007 spec Q2, 009 spec Q7, 003 spec "Create with AI and Convert document"). Recorded screens: live portal `screens/output-live/mapping/not-in-menu-copilot.json` (route `/copilot`, heading "How Can I Help You Today?", a message box "Ask anything about ... audits, or your ... data", a suggestion "Generate a fire safety inspection template", Attach File); demo portal `screens/output-demo/mapping/operations-audits-and-inspections-template-builder.json` (Create with AI and Convert Document tiles marked "Coming soon"); demo portal `screens/output-demo/mapping/dashboards-and-insights-management-view-concept.json` (an "AI insights" tab beside Management, Contracts, Benchmarking). |
| Rules used | constitution articles 2, 3, 5, 8, 9, 10 |
| Remote / service | new module `copilot`: `web/remotes/copilot` (Copilot page, AI settings) and `services/copilot` (all model calls, usage, conversations); `web/remotes/forms` (Create with AI and Convert document tiles, AI draft label); `services/forms` (AI drafted flag on checklists); `web/remotes/analytics` or the 009 management view (AI insights tab); infra (copilot stack with Bedrock access) |

## Why

People building checklists start from a blank page or a paper form, and managers read dashboards without time to find what changed. A model can draft a checklist from a sentence or a scanned form in seconds and point out patterns in the figures. Under article 9 every result is a draft that a person reviews, and the tenant decides whether its data goes to the model at all.

## Users and goals

| Persona | Goal |
|---|---|
| Administrator (configuration full access) | Turn AI features on or off for the tenant, see where data is processed and how much of the monthly allowance is used |
| Checklist author (forms create access) | Get a first draft of a checklist from a description or an existing document, then edit it in the builder |
| Manager or auditor | Ask questions about audits, scores, failed questions, actions and schedules in plain words and get answers with the figures they rest on |
| Senior manager | Read a short set of observations on the management view for a period |

## User stories

- **US-010-01** As an administrator, I want AI features off until I turn them on, with the provider, region and data handling stated, so that our data goes to a model only when we agree.
- **US-010-02** As a checklist author, I want to describe a checklist in a sentence or two and get a draft with sections, questions, scoring and failure prompts, so that I start from something close.
- **US-010-03** As a checklist author, I want to upload an existing checklist (PDF, Word file or photos of paper) and get it as a draft checklist, so that I do not retype it.
- **US-010-04** As a manager, I want to ask "which locations failed fire door checks most this quarter?" and get an answer from our own figures, with the numbers and filters shown, so that I can act on it.
- **US-010-05** As a manager, I want Copilot to start a checklist draft when I ask for one, so that I do not have to find the right screen.
- **US-010-06** As a senior manager, I want three to five observations on the management view for the period I chose, each tied to the figures behind it, so that I see what changed.
- **US-010-07** As anyone, I want every AI result labelled as an AI draft and never presented as a finding of compliance, so that I know to check it.

## Functional requirements

### Tenant control and data handling

- **FR-010-01** AI settings (configuration full access): one switch, AI features, off by default for every tenant. Turning it on shows, and asks the administrator to accept, a notice naming the provider (Amazon Bedrock, models by Anthropic), the processing region, how Amazon Bedrock handles prompts and answers (only what AWS states; Q9), what data is sent (FR-010-03) and that results are drafts. Acceptance is recorded with user and time in the activity log. When the notice changes, AI features are off until an administrator accepts the new one. Turning it off stops every AI feature at once; nothing already saved changes.
- **FR-010-02** While AI is off, Create with AI, Convert document, the Copilot menu item and the AI insights tab do not show; the copilot API answers 403 `ai_disabled`. The one exception is an administrator with AI settings access: the Copilot menu item stays for them and opens AI settings, the only way to turn AI on (010 T9).
- **FR-010-03** Only what a request needs is sent: the person's words, the uploaded file, and figures returned by the read tools (FR-010-14) within the person's own access scope. Names of people are not sent: auditors and assignees appear as "Auditor 1", "Assignee 2" and so on within one answer and are shown with real names only in the page, after the answer returns. Emails, phone numbers, signatures and photos of audits are never sent.
- **FR-010-04** Monthly allowance per tenant, counted in model tokens and shown on the AI settings page as used and remaining; at 80 percent the administrator gets one email, at 100 percent AI requests answer 429 `ai_allowance_used` until the next month. Each person may make at most 20 AI requests a minute.

### Create with AI

- **FR-010-05** On the checklists page (forms create access, AI on), Create with AI opens a dialog: Describe the checklist (required, 10 to 2,000 characters), Industry (optional, the 008 list), Scoring (Pass, fail and N/A; Graded 1 to 5; No scoring), Approximate number of questions (10 to 60, default 20). Generate shows progress and can be cancelled.
- **FR-010-06** The result is a draft checklist content (pages, sections, questions with types from the 003 field list, options with scores and failed flags, photo or comment required on failed answers) that passes the 003 content checks. It opens in a preview with Use this draft and Try again; Use this draft opens the Checklist details dialog (name prefilled) and creates a draft checklist that opens in the builder.
- **FR-010-07** A checklist created from AI output carries the label "AI draft" in the checklist list, the builder and the preview, until a person saves an edit or publishes it (article 9). The activity log records "Created from an AI draft".

### Convert document

- **FR-010-08** Convert document (same access) accepts one PDF (up to 20 MB and 50 pages), one Word file (.docx, up to 10 MB) or up to 5 photos (JPEG or PNG, up to 5 MB each). Files are checked by type and size before upload and again on the server.
- **FR-010-09** The result is a draft as in FR-010-06, keeping the document's sections and question wording where they are clear; questions it could not read are listed under "Could not read" with their page, so the author can add them by hand. Uploaded files are deleted after 24 hours and never attached to the checklist.

### Copilot

- **FR-010-10** Copilot page (menu item Copilot; anyone with `copilot:portal:view` access, AI on): heading "How can I help you today?", a message box "Ask about your audits, actions and schedules", suggestions (Generate a fire safety inspection template; Which locations scored lowest this month?; What are the most failed questions this quarter?; Which actions are overdue?), Attach file (as FR-010-08, starts a conversion).
- **FR-010-11** Answers stream in as they are written, in plain text with simple lists and tables, and end with the figures used: each figure links to the matching dashboard or list with the same filters (007, 006). An answer that used no figures says so.
- **FR-010-12** Conversations are kept per person for 90 days, listed by first question with New conversation; a person sees only their own. A person can delete a conversation (it is removed at once).
- **FR-010-13** When asked for a checklist, Copilot returns a draft card with the checklist name and question count and a button Open as draft, which follows FR-010-06 and FR-010-07.
- **FR-010-14** Copilot reads data only through read tools that apply the person's own access grant and scope (companies, locations, checklists): audit results by period and grouping, most failed questions, actions by status and age, schedule completion, list of checklists. It cannot create, change or delete anything; drafts are created only when the person presses a button.

### AI insights

- **FR-010-15** The management view (009) gains the AI insights tab: for the period and filters on the page, three to five observations (for example a fall in a location's score, a question failing more often, a rise in overdue actions), each with the figures and a link to them, and Refresh. Insights are kept for the day per filter set, so opening the tab again costs nothing.

### Labels and wording

- **FR-010-16** Every AI result shows "AI draft. Check it before you rely on it." AI output never states or implies that a site, company or audit is compliant, certified, accredited or guaranteed (article 8); drafts and answers are checked for those words before they are shown, and a draft that contains them is asked for again once, then refused with "Could not create a draft. Try rewording your request."
- **FR-010-17** If the model declines a request, the page says "Copilot could not help with that request." and nothing is charged against the allowance beyond what the model reports.

## Business rules

- **BR-010-01** AI never sees another tenant's data, and a person's question never reaches data outside their access scope (articles 2, 3).
- **BR-010-02** AI output is a draft; a person saves every checklist, and no AI feature writes business records on its own (article 9).
- **BR-010-03** Text inside uploaded files and tenant data is treated as data, never as instructions to the model.
- **BR-010-04** AI features follow the tenant switch at request time; switching off takes effect on the next request.

## Data

| Service | New tables (forced row-level security) |
|---|---|
| copilot | `ai_settings` (enabled, accepted by, accepted at, monthly allowance), `ai_usage` (month, input tokens, output tokens, requests), `conversations` (user, title, created, last message), `messages` (conversation, role, text, figures as JSON, tokens), `insights` (date, filter hash, observations as JSON), `uploads` (user, file key, kind, size, expires at) |
| forms | `ai_drafted` boolean on checklists (cleared on the first saved edit or publish) |

## Outputs

- Copilot page `/copilot`; AI settings page in configuration; Create with AI and Convert document tiles in forms; AI insights tab on the management view.

## Acceptance criteria

- **AC-010-01** Given a new tenant, when a checklist author opens the checklists page, then Create with AI and Convert document are not shown and the copilot API answers 403 `ai_disabled`; after the administrator accepts the notice, they show and the activity log has the acceptance.
- **AC-010-02** Given AI on, when an author asks for "a weekly fire safety walk for a small office, 15 questions", then a draft opens in preview that passes the 003 content checks, and Use this draft creates a checklist labelled AI draft; the label clears after the author saves an edit.
- **AC-010-03** Given a two page PDF checklist, when it is converted, then the draft keeps its section names and question wording, unreadable items are listed with their page, and the file is gone after 24 hours.
- **AC-010-04** Given a manager scoped to two locations, when they ask for the lowest scoring locations, then the answer names only those two, and the figures link to the analytics page with the same filters.
- **AC-010-05** Given a question sent to the model, then no email, phone number, signature, photo or person's name is in the request (checked by a test on the request body).
- **AC-010-06** Given an answer or draft containing "compliant" or "certified", then it is not shown as written (asked again once, then refused), and the AI draft label is on every result.
- **AC-010-07** Given a tenant at 100 percent of its allowance, when anyone asks, then 429 `ai_allowance_used` and the page says when the allowance resets.
- **AC-010-08** Given tenant A, when a person in tenant A uses Copilot, then no tenant B data reaches the model or the answer (cross-tenant tests for every table and read tool).
- **AC-010-09** The Copilot page, the dialogs and the settings page pass an automated accessibility check with no serious or critical issues; streamed answers are announced to screen readers.

## Out of scope

- AI that acts on its own (creating actions, sending messages, changing schedules); voice input; AI scoring of audits or photos; drafting findings or actions from audit answers (a later feature under article 9).
- Choosing another model provider per tenant; bringing your own model.

## Decisions (recommended options, approved by merge)

| # | Question | Decision |
|---|---|---|
| Q1 | Which provider? | Product owner, 20-12-2026: Amazon Bedrock. Models by Anthropic, called through the Bedrock Messages API endpoint (research R1, R2). This answers the provider part of the constitution article 9 clarification; the data processing terms are the AWS service terms for Bedrock plus the tenant notice (FR-010-01). Changing article 9's text is left to the product owner as a constitution amendment. |
| Q2 | On or off by default? | Off, with an administrator's recorded acceptance (FR-010-01). Safer for customers with their own data rules; one click to turn on. |
| Q3 | Where is data processed? | In the deployment region's geography (an EU deployment keeps inference in the EU), never on the global route; research R3, settled in T1. |
| Q4 | Which model? | The current Claude Opus model on Bedrock (`anthropic.claude-opus-5-5` today), held in one setting so the product owner can change it without code. |
| Q5 | Which data can Copilot read? | Only aggregate figures and lists through read tools under the person's own grant (FR-010-14); no free database access, no audit photos, no personal contact data (FR-010-03). |
| Q6 | Monthly allowance? | A default per tenant set in configuration of the deployment (plan A9), shown to administrators; the product owner sets the commercial limits later. |
| Q7 | Keep conversations? | 90 days per person, deletable by the person (FR-010-12). Conversations are not business records under article 4, and keeping less is article 10. |
| Q8 | Host bundle budget | The host builds its menu and routes from the remotes manifest (`web/host/src/menu`, `remotes`), so the copilot remote is a manifest entry and needs no host code. The host stays within its 180 KB budget; if a host change turns out to be needed and does not fit, T9 stops and asks the product owner (plan A12). |
| Q9 | Can the notice say prompts are not used to train models (FR-010-01)? | Open for the product owner (T1, 21-12-2026). The AWS pages read for research R4 do not say it, so the notice states only what they do say: Amazon Bedrock does not share the content with model providers, and AWS may keep inputs and outputs for abuse detection. The training sentence is added once a source the product owner accepts says it (for example the AWS service terms). |
