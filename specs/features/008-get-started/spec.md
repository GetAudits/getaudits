# 008. Get started and template library

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1); open questions take the recommended option and are listed in Decisions for the product owner's later review |
| Phase | 4 |
| Depends on | 001 (host, UI kit, shared service package, infrastructure), 002 (tenant, users, roles), 003 (checklists, drafts, the builder, the content model and preview), 005 (scoring for the sample report), 006 (email sending) |
| Business spec | [product.md](../../product.md) Onboarding (epic E05); the product owner decided template content is imported as starter data. Recorded screens: the get started recording (277 screens: a template list per industry with "Search Template", and for each template a Preview tab and a Sample Report tab with "Use this template"; 21 industries with 5 templates each, Construction with more; flow tabs Start From Template, Start From Scratch with "Take me to the Template Builder", Build it for me with "Upload Checklist" and "Submit Now", a request a template page, a learn page, Skip to home; preview answers Yes, No, N/A, Photo, Comment and graded choices Fully Meets, Partially Meets, Does Not Meet); the admin recording (get started with "Select 1" industry choice per industry, Learn, Skip to home, question counts on template cards). |
| Rules used | none |
| Remote / service | services/forms and web/remotes/forms (library, use template, template requests, get started pages); services/platform (tenant industry and onboarding state); web/host (first sign-in goes to get started) |

## Why

A new customer's first minutes decide whether they stay. An empty product with a blank builder is a slow start; most customers run the same kinds of checks as others in their industry. A library of ready, editable templates by industry, and a clear first page that offers a template, a blank start or help building one, gets a new account to its first audit in minutes.

## Users and goals

| Persona | Goal |
|---|---|
| New account owner or administrator | Pick their industry, see good templates, start auditing quickly |
| Template author (Full) | Browse the library at any time and copy a template to edit |
| Customer without time to build | Send an existing paper or document checklist and ask for it to be built |

## User stories

- **US-008-01** As a new owner, I want a get started page on my first sign in, so that I know how to begin.
- **US-008-02** As an owner, I want to choose my industry, so that I see templates that fit.
- **US-008-03** As an author, I want to search and browse templates by industry with their question counts, so that I can find a fit.
- **US-008-04** As an author, I want to preview a template's questions and a sample report before I use it, so that I know what I get.
- **US-008-05** As an author, I want "Use this template" to make my own editable copy, so that I can change it to fit.
- **US-008-06** As an owner, I want to start from scratch and go straight to the builder, so that I can build my own.
- **US-008-07** As an owner, I want to upload my existing checklist and ask for it to be built, or ask for a template that is missing, so that I get help.
- **US-008-08** As an owner, I want to skip get started and come back to it from the menu, so that it never blocks me.

## Functional requirements

### Get started page

- **FR-008-01** The get started page has tabs: Start from template, Start from scratch, Build it for me, Request a template, Learn; and a Skip to home button.
- **FR-008-02** On first sign in to a tenant, a user with checklist full access is taken to get started, until any of: they press Skip to home, the tenant has a published checklist, or they used a template. The state is kept per tenant (who finished it and when). Other users never see it automatically.
- **FR-008-03** Get started is always reachable from the menu for users with checklist edit access.
- **FR-008-04** Start from template first asks for the industry when the tenant has none ("Select your industry", one choice, can be changed later); then shows the library filtered to that industry, with All industries one click away.
- **FR-008-05** Start from scratch explains the builder in two sentences and has "Take me to the template builder", which opens 003's create checklist dialog.
- **FR-008-06** Build it for me: upload one file (PDF, Word, Excel, CSV, image; at most 10 MB), add notes (required, up to 2,000 characters) and Submit now. The request is saved with the file and the GetAudits support address is emailed. The user sees a confirmation with a reference number and later the status (Received, In progress, Done, Declined) on a My requests list.
- **FR-008-07** Request a template: industry, name and notes (what it must check). Saved and sent like FR-008-06, without a file.
- **FR-008-08** Learn: short guides written for GetAudits (build a checklist, schedule audits, run an audit on a phone, follow up actions, read reports and analytics), each a page in the remote with links to the right screens.

### Template library

- **FR-008-09** The library lists templates by industry: 21 industries (Agriculture, Care homes, Construction, Home care, Entertainment and leisure, Facilities and services, Fitness and spa, Food and hospitality, Health and safety, Healthcare, Hotels and holiday lets, Management standards, IT and data centres, Logistics and supply chain, Manufacturing, Workplace safety regulations, Property inspection, Retail, Transport and vehicles, Venues and events, Warehouses; the final list in plan A3), each with at least 5 templates.
- **FR-008-10** Each template card shows name, industry, a one line description, question count and section count. Search matches name, description and industry; results are paged.
- **FR-008-11** Opening a template shows two tabs. Preview: every page, section and question as an auditor would see it, read only, using 003's preview (choices such as Yes, No, N/A and graded choices, photo and comment prompts). Sample report: the template answered with built-in sample answers, scored with 005's rules, showing the score, the score by section chart with its table, and the failed answers.
- **FR-008-12** "Use this template" (checklist create access) asks for a name (default the template name), departments and tags, then creates a checklist with a draft holding the template content (new ids for every item), and opens it in the builder. The checklist records which template and template version it came from. The activity log records it.
- **FR-008-13** A template used once can be used again; each use makes a new checklist.
- **FR-008-14** Templates that name a standard or regulation say on the card and in the preview: "A starting point based on common practice. It is not an official checklist of that standard and does not show compliance." (BR-008-02.)

### Library content

- **FR-008-15** Template content is written for GetAudits (Decision Q1), stored with the forms service as versioned files, validated against the 003 content model and publish rules in CI, and shared by every tenant (not tenant data).
- **FR-008-16** A new template version does not change checklists already made from an older version.

### Support

- **FR-008-17** GetAudits support can list requests across tenants and set their status and a reply through a support command (no customer facing support portal in this feature); a status change emails the requester and updates My requests.

### Access

- **FR-008-18** Reading the library needs checklist read access; Use this template needs checklist create (edit) access; requests need checklist edit access; the industry choice and finishing get started need checklist full access.
- **FR-008-19** Each template card shows its sections and how the questions divide between them. Quick look opens beside the list with every section and question, the FR-008-14 note where it applies, a link to the full preview, and Use this template for people who may create checklists (amendment, 25-12-2026).

## Business rules

- **BR-008-01** Using a template never publishes; the copy starts as a draft so the author reviews it.
- **BR-008-02** Template texts never claim compliance or certification (constitution); standard named templates carry the FR-008-14 note.
- **BR-008-03** Uploaded files are private to the tenant and support; download links expire after 5 minutes.
- **BR-008-04** At most 10 open requests per tenant at a time; an 11th is refused with a clear message.

## Data

| Where | Holds |
|---|---|
| Forms package files `library/<industry>/<template>.json` | id, industry, name, description, version, standard named flag, content (003 model), sample answers |
| `forms.checklists` (added columns) | `source_template_id`, `source_template_version` |
| `forms.template_requests` (new, row-level security) | reference, kind (build or template), industry, name, notes, file key and name, status, reply, requester, times |
| `platform.tenants` (added columns) | `industry`, `get_started_done_at`, `get_started_done_by` |
| Forms requests bucket | uploaded files |

## Outputs

- Forms remote pages: Get started (five tabs), Library (list, preview, sample report), My requests.
- Emails: new request to support; status change to the requester.

## Acceptance criteria

- **AC-008-01** Given a new tenant, when its owner signs in for the first time, then get started opens; after Skip to home it does not open again, and the menu still offers it.
- **AC-008-02** Given the owner picks Construction, when Start from template opens, then only Construction templates show, and All industries shows every template.
- **AC-008-03** Given a template, when its Preview and Sample report open, then every question shows read only and the sample report's section scores match 005's scoring of the sample answers, with a table equivalent of the chart.
- **AC-008-04** Given Use this template with a new name, when it completes, then a draft checklist exists with the template's sections and questions, new ids, the source template recorded, and the builder is open; the library template is unchanged.
- **AC-008-05** Given Build it for me with a PDF and notes, when Submit now is pressed, then a request with a reference appears in My requests as Received, support receives one email, and a file over 10 MB is refused before upload.
- **AC-008-06** Given 10 open requests, when an 11th is sent, then it is refused with the reason.
- **AC-008-07** Given tenant A's request, when a tenant B user lists requests or opens its file, then nothing is returned (cross-tenant tests).
- **AC-008-08** Every library template parses, passes the publish rules, has at least one scored question and contains no compliance claim words (a CI test).
- **AC-008-09** Every get started and library page passes an automated accessibility check with no serious or critical issues.
- **AC-008-10** Given the template library, when a person opens Quick look on a card, then they see its sections and questions, can use the template from there, and closing it returns them to the same place in the list.

## Out of scope

- Converting an uploaded document into a checklist automatically or with AI (003 Decision: its own feature with an AI provider decision). Build it for me is a request to people.
- A customer facing support portal; support uses a command (FR-008-17).
- Theme and sound settings shown in the recording's side panel (the admin recording's skins and settings panel belongs to the old portal shell, not to get started).

## Decisions (recommended options, approved by merge)

| # | Question | Decision |
|---|---|---|
| Q1 | Copy the recorded templates' questions into GetAudits? | No. The recorded templates are another company's content. GetAudits ships templates written fresh for each industry, using general practice; names may describe the same everyday checks (for example "Vehicle pre-use check") but the wording is our own. |
| Q2 | How many templates at launch? | 5 per industry for 21 industries (105), matching the recorded library's breadth except Construction's extra ones; more can be added as new files any time. |
| Q3 | A new service? | No. The library and requests live in the forms service and remote (they make checklists); industry and get started state live in the platform tenant. |
| Q4 | Standard named templates (for example care regulator self assessments, management system standards, workplace safety regulations)? | Kept as general self check starting points with neutral names and the FR-008-14 note; never named as official, never claiming compliance. |
| Q5 | Where does Build it for me go? | To GetAudits support by email at the address set in deployment (`support_email`); requests are also kept so nothing is lost if email fails. Product owner, 20-12-2026: the address is decided and is set as the deployment setting `support_email` (a GitHub repository variable), not written in the repository. Until it is set in an environment, requests are kept and support lists them with the command. |
| Q6 | The recording's "Select 1" industry step. | One industry per tenant, changeable from get started; it only filters the library. |
