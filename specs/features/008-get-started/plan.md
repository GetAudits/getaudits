# 008. Plan

RPI phase 2. Reads spec.md and research.md. No code.

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1); assumptions below are Decided by that merge unless marked otherwise |
| Feature | 008 Get started and template library |
| Inputs | spec.md, research.md, constitution.md, architecture-decisions.md, 001 to 006 plans |

## Summary

No new service. The forms service gains a read-only template library loaded from versioned files in its package, a use template endpoint that makes a checklist and draft, and template requests with an upload bucket and support email. The platform tenant gains an industry and get started state. The forms remote gains the get started pages, the library (list, preview, sample report) and My requests; the host sends a first-time owner to get started.

## Assumptions

| # | Assumption | Status |
|---|---|---|
| A1 | Library files: `services/forms/src/getaudits_forms/library/<industry-id>/<template-id>.json` with `id`, `industry`, `name`, `description`, `version` (integer), `standardNamed` (bool), `content` (003 `Content`), `sampleAnswers` (005 answer shape). Loaded once per process into memory, validated at load; an invalid file fails the service start and CI. | Decided |
| A2 | Library API (forms): `GET /library/templates` (search, industry, page), `GET /library/templates/{id}` (content and sample answers), `GET /library/templates/{id}/sample-report` (scores by section, failed answers, computed with `checklist.score`), `POST /library/templates/{id}/use` (name, department ids, tag ids). Ids in the copy are new 32 character ids; conditions and links are remapped to the new ids. Added in T2: `GET /library/industries` (the 21 industries with their template counts) for the industry filter. | Decided |
| A3 | Industry ids and labels: agriculture, care-homes, construction, home-care, entertainment-leisure, facilities-services, fitness-spa, food-hospitality, health-safety, healthcare, hotels-holiday-lets, management-standards, it-data-centres, logistics-supply-chain, manufacturing, workplace-safety-regulations, property-inspection, retail, transport-vehicles, venues-events, warehouses (21). | Decided |
| A4 | Requests: `forms.template_requests` (tenant table, forced row-level security), reference `REQ-` plus a 6 digit tenant sequence; `POST /library/requests` (kind `build` or `template`), `GET /library/requests` (own tenant), `POST /library/requests/upload-url` (presigned PUT, 10 MB, content types PDF, Word, Excel, CSV, JPEG, PNG), `GET /library/requests/{id}/file` (5 minute link). Open request limit 10 (BR-008-04). The request carries an optional `contactEmail` (the screen fills it from `/me`; changed in T3, 20-12-2026, because the access grant has no email) used for status emails. | Decided |
| A5 | Support email: deployment context `support_email` becomes env `GETAUDITS_SUPPORT_EMAIL`; forms gets `use_email` (006) for new request and status emails. When unset, requests are saved and no email is sent. | Decided |
| A6 | Support command: `python -m getaudits_forms.support list|show|set-status` run as a one-off operation of the forms migration function (`{"op": "support", ...}`); it is the only cross-tenant reader, works per tenant inside `tenant_transaction`, and logs each change in the activity log. | Decided |
| A7 | Platform: migration adds `industry`, `get_started_done_at`, `get_started_done_by` to `platform.tenants`; `GET /tenant/get-started` and `PUT /tenant/get-started` (`industry`, `done`); `/me` gains `getStarted: {required, industry}` where required is true for a user with checklist full access while not done. When a tenant's first checklist is published or a template is used, forms calls a new platform internal operation `get_started_done` (tenant id, user id); it is a no-op when already done. Industry ids come from `getaudits_shared.industries` (shared with the library; changed in T4, 20-12-2026). | Decided |
| A8 | Host: when a signed-in user lands on the home route and `/me` says `getStarted.required`, the host navigates once per browser session to `/forms/get-started`; deep links are left alone. The host change stays under 0.5 KB (host budget); to make room the sign-in pages load lazily (changed in T6, 20-12-2026). | Decided |
| A9 | Sample report rendering reuses the reports remote's chart approach inside the forms remote (SVG with a table), or the UI kit `BarChart` if 007 T16 has merged first. | Decided |
| A10 | Content writing: templates are written in batches per industry by the implementer, each with 10 to 40 questions, sections, scored choices (pass, fail, N/A or graded), photo or comment prompts on failures, and sample answers that fail 1 to 3 questions. A CI test checks every file (A1) and the wording rules (no compliance claims, no other product names, no em dash). | Decided |
| A11 | Learn guides are static pages in the forms remote (no service), with links to routes; they count toward the remote's lazily loaded chunks. | Decided |

## Constitution check

| Article | Applies | How |
|---|---|---|
| 1 Spec first | Yes | This folder, one combined pull request (amendment 1). |
| 2 Tenancy | Yes | `template_requests` has forced row-level security and cross-tenant tests; library files are global read-only content with no tenant data; the support command works per tenant. |
| 3 Entitlements on the server | Yes | Every endpoint checks checklist access (FR-008-18). |
| 4 Archive, never delete | Yes | Requests are never deleted; status Declined ends them. |
| 5 Activity log | Yes | Use template, requests and status changes, get started done. |
| 12 Accessibility | Yes | axe checks on every page; the sample report chart has a table. |
| AI and compliance wording | Yes | BR-008-02, the FR-008-14 note, the A10 CI test. |

## Backend

### Forms
Library loader and API (A1, A2), use template (A2), requests and uploads (A4), support email (A5), support command (A6), migration for `source_template_*` and `template_requests`.

### Platform
Tenant columns, get started endpoints, `/me` field, internal `get_started_done` (A7).

## Frontend

### Forms remote
Get started page with five tabs, industry step, library list and template page (Preview and Sample report), use template dialog, My requests, Learn guides.

### Host
First sign in redirect (A8).

## AWS resources

- Forms stack: requests bucket (private, SSE-S3, CORS for PUT from the site), email sending for the API, `GETAUDITS_SUPPORT_EMAIL`, invoke on the platform internal function.
- Checked with template tests and `cdk synth` only.

## Local development

The local stack gives forms a local blob folder and the file mail transport; the e2e stack seeds a tenant with no checklists for the first sign in test.

## Test plan

| Requirement | Test | Where |
|---|---|---|
| AC-008-08, A1, A10 | unit over every library file | `services/forms/tests/test_library_files.py` |
| AC-008-03, 04, A2 | integration | `services/forms/tests/test_library_api.py` |
| AC-008-05 to 07, A4 to A6 | integration with file mail and local blobs; cross-tenant tests | `services/forms/tests/test_requests.py` |
| AC-008-01, A7 | integration | `services/platform/tests/test_get_started.py` |
| Screens, AC-008-09 | component and axe | `web/remotes/forms/tests`, host tests |
| AC-008-01 to 05 in a browser | end to end | `web/e2e/tests/get-started.spec.ts` |
| Stacks | template tests and synth | `infra/tests/test_forms.py` |

## Risks

| # | Risk | Mitigation |
|---|---|---|
| R1 | Writing 105 good templates takes time. | Batches per industry (T7 to T10), each validated by the CI test; quality checked by the sample report. |
| R2 | A standard named template reads as official. | Neutral names, the FR-008-14 note, the wording test. |
| R3 | Uploaded files may hold personal data. | Private bucket, 5 minute links, tenant isolation, only support reads them. |
| R4 | Host budget. | A8: one navigation call, no new host component. |

## Traceability

| Spec item | Plan section | Tasks |
|---|---|---|
| FR-008-09 to 16, A1 to A3, A10 | Forms | T1, T2, T7 to T10 |
| FR-008-06, 07, 17, A4 to A6 | Forms | T3 |
| FR-008-01 to 04, A7, A8 | Platform, Host | T4, T6 |
| FR-008-01 to 08, 11, 12 screens | Forms remote | T5, T6 |
| AWS, CI, local | AWS resources | T11, T12 |
| AC-008-01 to 09 | Test plan | T1 to T13 |
