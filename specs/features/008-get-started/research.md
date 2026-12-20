# 008. Research

RPI phase 1. Facts with sources for spec.md. No code.

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1) |
| Feature | 008 Get started and template library |

## Inputs read

- The get started recording (277 screens), read through a digest of interface text only: per industry a template list (heading, Search Template, Start From Template, Start From Scratch, Build it for me, Skip to home) and per template a chart screen and a preview screen (Preview and Sample Report tabs, answer buttons Yes, No, N/A, Photo, Comment, graded choices Fully Meets, Partially Meets, Does Not Meet, and Use this template); extra screens for the three flow tabs, a learn page, request a template ("tell us"), upload and share (Upload Checklist, Submit Now), a template search, and a link to the template builder.
- The admin recording: get started screens with an industry step per industry ("Select 1"), Learn, Skip to home, template cards showing question counts (for example a safety walkthrough with 12 questions, a roof inspection with 47).
- This repository: 003 forms spec (FR-003-01 to 04, Out of scope lists the template library as 008 and Convert document as its own feature), `services/forms/src/getaudits_forms/routes/` (checklists, drafts, library), `web/remotes/forms/src/builder/Preview.tsx`, `services/shared/src/getaudits_shared/checklist.py` (`score`), `services/platform/migrations/versions/0002_tables.py` (`platform.tenants`), `infra/stacks/forms.py` (no bucket), 006 email sending (`getaudits_shared.mail`).

## Questions to answer

| # | Question | Answer | Source | Confidence |
|---|---|---|---|---|
| R1 | Which industries does the library have? | 21: Agro Tech Industry, Care Homes, Construction, Domiciliary Care (In-Home Care), Entertainment and Leisure, Facility and Services, Fitness Centers and Spa, Food and Hospitality, Health and Safety, Healthcare, Hotels and Vacation Rentals, ISO Standards, IT and Data Center, Logistics and Supply Chain, Manufacturing, OSHA, Property Inspection, Retail, Transport and Automotive, Venue and Events, Warehouse. | get started digest, industry list | High |
| R2 | How many templates per industry? | 5 per industry; Construction lists 22 (some belong to other industries, such as a restaurant health inspection). | get started digest counts | High |
| R3 | What does each template show? | A Preview tab (questions with answer buttons, photo and comment) and a Sample Report tab (a chart), and Use this template. | template chart and preview screens | High |
| R4 | What does Build it for me do? | Upload Checklist and Submit Now: a request to the vendor to build it. No automatic conversion is visible. | `get-started-extra-tab-build-it-for-me`, `get-started-extra-upload-share` | High |
| R5 | What does Start from scratch do? | "Take me to the Template Builder". | `get-started-extra-tab-start-from-scratch` | High |
| R6 | Is the industry chosen once? | The admin recording shows a "Select 1" industry step per industry before the list. | admin `get-started-select-1-*` | Medium |
| R7 | Can the recorded template questions be reused? | They are the reference product's written content; only names and screen shapes are read. GetAudits writes its own content (spec Q1). | product owner rule on recorded data (CLAUDE.md Safety) | High |
| R8 | Can 003 preview and 005 scoring be reused for the library? | Yes: `Preview.tsx` renders content read only; `checklist.score` scores content and answers. | forms remote, shared checklist module | High |
| R9 | Does the forms stack have a bucket for uploads? | No; 008 adds a private requests bucket like the actions evidence bucket. | `infra/stacks/forms.py`, `infra/stacks/actions.py` | High |
| R10 | Where is tenant level state kept? | `platform.tenants` (name, code, status, seat limits); no industry or onboarding columns yet. | platform migration 0002 | High |

## Not found in the recordings

- The question wording of the recorded templates is deliberately not used (R7).
- The learn page content (the recording shows only the tab).
- What happens after a build request is sent (status, reply): designed in the spec.
