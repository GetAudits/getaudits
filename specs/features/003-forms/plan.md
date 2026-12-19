# 003. Plan

RPI phase 2. Reads spec.md and research.md. No code.

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1); assumptions below are Decided by that merge unless marked otherwise |
| Feature | 003 Forms: checklists and the template builder |
| Inputs | spec.md, research.md, constitution.md, architecture-decisions.md, 001 and 002 plans |

## Summary

Add the first module service, `services/forms` (schema `forms`), and its remote, `web/remotes/forms`. A checklist is one entity with versions: one editable draft and frozen published versions, each stored as a validated JSON document. The builder edits that document in the browser and autosaves it with a revision check. Access for the new service comes from a short-lived access grant that the platform service signs and the host attaches; the forms service verifies it locally (ADR-005, below). The platform turns on the `feat:checklists` row and adds a names lookup for tags and departments. Infrastructure gains a reusable service stack, the forms stack and a KMS signing key.

## Assumptions

| # | Assumption | Status |
|---|---|---|
| A1 | ADR-005 (below) is added to `specs/architecture-decisions.md` as Accepted by this merge. | Decided |
| A2 | Grants are per service (`aud` is the service name) and carry only that service's catalogue rows and the scope dimensions it uses. For forms: actions on `feat:checklists` and checklist ids, per usable capsule. Checklist access is tenant-wide (not per company). | Decided |
| A3 | Grant lifetime 5 minutes. An archived user or a changed permission set takes effect within that time; the host fetches a new grant when one has under 60 seconds left or the service answers 401 `grant_expired`. | Decided |
| A4 | Signing: ES256. AWS: KMS asymmetric key (`ECC_NIST_P256`, `SIGN_VERIFY`) used by the platform API function through boto3 (already approved for the platform). Local and tests: a PEM key file (`GETAUDITS_ACCESS_SIGNER=local`, `GETAUDITS_ACCESS_KEY_FILE`). Public keys: `GET /api/platform/access-keys.json` (JWKS, no auth), fetched and cached by services with PyJWT's `PyJWKClient`. | Decided |
| A5 | The grant also carries the user id and display name, so forms stores author and publisher names without reading the platform schema. | Decided |
| A6 | `GET /api/platform/lookups?kinds=tags,departments` returns id and name of active tags (with category) and departments to any active user of the tenant. Names are not sensitive; the full Tags and Departments screens keep their own permissions. | Decided |
| A7 | Checklist content is one JSON document per version (`jsonb`), validated by Pydantic models in `getaudits_forms.content`. A database trigger refuses any update to a published version's content and to its number. | Decided |
| A8 | Draft saves send the whole document with the revision number they started from; the server refuses an older revision with 409 `stale_draft`. Documents are at most 2 MB (BR-003-05), so whole-document saves are fine. | Decided |
| A9 | `feat:checklists` ceilings become Full: full, Lite: read, Guest: read (spec Q3). Actions: `checklist:portal:view` (read), `create` and `edit` (Edit level, including publish), `archive` (Full: archive, restore, unpublish, bulk archive). | Decided |
| A10 | Remote budgets: first load 50 KB; every lazy chunk 30 KB. The builder was planned with its own 60 KB budget, but it fits in 30 KB (24.2 KB at T15), so no exception was added (changed in T15). | Decided |
| A11 | Infrastructure: `infra/stacks/service.py` holds a reusable `ServiceStack` (API and migration functions, HTTP API, RDS Proxy, app secret, alarm), used by the platform and forms stacks; the base stack gains the forms image repository and the CloudFront route `/api/forms/*`. The KMS key lives in the platform stack. Changed in T16 (20-12-2026): each service image carries a migration app (`getaudits_<service>.migrate_app`) and its migrations; every cdk command takes `forms_image_tag`; a remote's first deploy adds its manifest entry with `manifest.mjs add-remote`. | Decided |
| A12 | Favourites are per user and archived, not deleted (constitution Article 4). | Decided |
| A13 | Other modules read published checklists through `GET /api/forms/published` and `GET /api/forms/versions/{id}` with their own grant scope (FR-003-35). | Decided |
| A14 | No outbox events in 003: no consumer yet. 004 adds the outbox and a "checklist published" event if it needs one. | Decided |

## ADR-005. Access grants for module services (proposed here, accepted by merge)

**Context.** Permission sets live in the platform schema. ADR-002 forbids other services from reading it and from calling each other in chains while changing data, yet every module service must check access on the server.

**Decision.** The platform service issues an access grant: a JWT signed with ES256 (KMS in AWS) that lasts 5 minutes and names one service (`aud`). It carries the subject, tenant, user id and name, licence type and the usable capsules reduced to that service's rows and scope dimensions. The host asks for a grant per service, caches it, and sends it as `X-Access-Grant` on calls to that service; remotes never see it. Each service verifies the Cognito token as today, then the grant (signature, `aud`, expiry, and that its subject and tenant match the token), and checks actions and scope from it.

**Consequences.** No call chains and no copied permission tables. Changes take up to 5 minutes to reach module services. Grant size grows with scope lists; per-service reduction keeps it small, and copying access through the outbox stays the fallback (risk R2).

## Constitution check

| Article | Applies | How |
|---|---|---|
| 1 Spec first | Yes | This folder, one combined pull request (amendment 1). |
| 2 Tenancy | Yes | `forms` tables have tenant ids, forced row-level security, `SET LOCAL app.tenant_id` through the shared transaction, and cross-tenant tests. |
| 3 Entitlements on the server | Yes | Every endpoint checks the grant's actions and checklist scope. |
| 4 Archive, never delete | Yes | Checklists and favourites archive and restore; drafts are discarded by replacing them with the published content, keeping the row. |
| 5 Activity log | Yes | `forms.activity_log`, written on every change. |
| 7 Time | Yes | Stored UTC; shown with the viewer's time zone (no location on checklists). |
| 11 Boundaries | Yes | Forms reads and writes only `forms`; tag, department and user ids are stored without database links; OpenAPI is the remote's contract. |
| 12 Accessibility | Yes | Keyboard moves for every drag; axe checks on each screen. |

## Backend

### Shared package (`getaudits_shared.access_grant`)

`GrantClaims` model; `LocalSigner` (PEM key), `KmsSigner` (boto3 client passed in; DER to raw signature); `issue_grant(signer, claims, ttl)`; `GrantVerifier(jwks_url | jwks)` with `verify(grant, claims)` raising `ApiError(401, "grant_expired" | "grant_invalid")` or `ApiError(403, "grant_mismatch")`; FastAPI dependency `current_grant`. Capsule helpers: `grants_action(grant, feature, action)`, `checklist_scope(grant, feature, action)` returning `None` for unrestricted or a set of ids.

### Platform

| Endpoint | Access | Notes |
|---|---|---|
| `GET /me/access-grant?service=forms` | any active user | Signs a grant for the service; 422 `unknown_service` |
| `GET /access-keys.json` | none | JWKS of the current signing key |
| `GET /lookups?kinds=tags,departments` | any active user | Active ids and names only |

Catalogue: `feat:checklists` is no longer coming soon; ceilings per A9. `SERVICE_ROWS = {"forms": ("feat:checklists",)}` and `SERVICE_DIMENSIONS = {"forms": ("checklist_ids",)}` drive grant reduction.

### Forms service (`services/forms`, `getaudits_forms`)

Migration 0001: roles `forms_owner` and `forms_app` (same pattern as platform 0001, no `BYPASSRLS`), schema `forms`, tables:

| Table | Columns |
|---|---|
| `checklists` | id, tenant_id, name, description, tag_ids text[], department_ids text[], owner_user_id, owner_name, status smallint (1 active, 2 archived), in_use bool, published_version_id, draft_version_id, created_at, created_by, updated_at, updated_by |
| `checklist_versions` | id, tenant_id, checklist_id (composite tenant key), number int null, state smallint (1 draft, 2 published), revision int, content jsonb, question_count, section_count, max_score numeric, published_at, published_by, published_by_name, created_at, updated_at |
| `favourites` | id, tenant_id, user_id, name, field_type, settings jsonb, status, created_at, updated_at |
| `activity_log` | as `platform.activity_log` |

Unique: active checklist name per tenant (lower(name)); version number per checklist. Trigger `forms.freeze_published` refuses updates to content, number or state of a published row. Indexes for list filters (status, in_use, updated_at, gin on department_ids and tag_ids).

| Endpoint | Action | Notes |
|---|---|---|
| `GET /checklists` | view | page, search (name and description), status (published: any published version; draft: never published; changes: published with a newer draft), department, owner, tag, archived, sort (updated, name, used = name until 005); scope filtered. Tag search: the screen turns typed tag names into ids from the platform lookups and passes `tag` (forms stores tag ids only; changed in T7) |
| `POST /checklists` | create | name unique (409 `duplicate_name`); creates draft with one page and one section; refused with 403 `out_of_scope` for a user whose checklist access is limited to some checklists (they could not see the new one; T7) |
| `GET/PUT /checklists/{id}` | view, edit | details only |
| `POST /checklists/{id}/archive`, `/restore` | archive | restore checks name uniqueness |
| `POST /checklists/{id}/duplicate` | view on the source, create (unrestricted) | "Copy of" naming, then "(2)", "(3)"; copies details and the latest draft or published content |
| `GET/PUT /checklists/{id}/draft` | view, edit | GET with no draft returns the published content at revision 0 (`hasDraft` false). PUT with revision (409 `stale_draft`); revision 0 on a published checklist without draft creates one; refuses a broken condition order (422 `condition_order`, AC-003-05) and over 2 MB (422 `too_large`) (T8) |
| `POST /checklists/{id}/draft/validate` | view | publish problems, each with page, section and question ids |
| `POST /checklists/{id}/publish` | edit | 422 `invalid_content` with problems; new version number; optional `revision` (409 `stale_draft`); with no draft, puts an unpublished checklist back in use with the same version, else 409 `no_draft` (FR-003-33; T8) |
| `POST /checklists/{id}/unpublish` | archive | `in_use` false |
| `POST /checklists/{id}/discard-draft` | edit | 409 `never_published` |
| `GET /checklists/{id}/versions`, `/versions/{number}` | view | history and content |
| `POST /checklists/{id}/versions/{number}/to-draft` | edit | replaces the draft with that version's content (asks first in the UI) |
| `POST /checklists/bulk` | per action | archive, publish, unpublish, assign department; up to 100 ids; each in its own savepoint; per-id results with the refusal code (T9) |
| `GET/POST /favourites`, `PUT /favourites/{id}`, `/archive` | create or edit on checklists | own favourites only |
| `GET /field-types` | view | types with default settings, presets, colours |
| `GET /published`, `GET /versions/{id}` | view | for other modules; scope filtered; `/published` lists active checklists in use (paged, search); `/versions/{id}` returns any published version, also of an archived or unpublished checklist, since audits keep pointing at it; drafts are never returned (T9) |

`getaudits_forms.content`: models `Content`, `Page`, `Section` (sub-sections one level), `Question` (discriminated by `type`), per-type settings, `Option`, `Condition`; `validate_for_publish(content) -> list[Problem]`; `score_max(content)`; `counts(content)`; limits per BR-003-05 enforced on every save.

## Frontend

### Host

`createApiClient` gains `getGrant(service)`: for paths `/api/<service>/` where service is not `platform`, it adds `X-Access-Grant`. `GrantCache` keyed by user, tenant and service, cleared on sign-out and user change; refreshes under 60 seconds left; on 401 `grant_expired` fetches once more and retries once.

### Forms remote (`web/remotes/forms`)

Copied from the template. Screens (lazy chunks): Template builder library (`/forms`), Checklists (`/forms/checklists`, add and edit), Builder (`/forms/builder/:id`), Version history (dialog). One host menu item "Forms" (the host shows one item per remote), shown with `feat:checklists`; inside it a subnav with "Template builder" and "Checklists", shown with `checklist:portal:view` (changed in T10). Module styles ship with the remote in `forms.css`, kit tokens only (T10). Library filters: search (name and description), status, department, tag, "Created by me", sort (T11). Builder (T13): questions move within a section by drag or Move up and Move down, and between sections through a "Move to section" dialog; reordering pauses while a search or filter is on. The field palette (T14) opens from each section's "Add question" button, with the ten types and the user's favourites.

Builder state: a reducer over the content document (pure functions, unit tested), autosave hook (debounce 2 s, flush on unload, revision), selection and bulk edit, conditions resolver shared with Preview. Settings dialogs per field type; options editor with presets, colours (fixed accessible palette), scores, failed flag, photo and comment flags; default comments; hyperlinks; favourites.

UI kit additions: `ReorderList` (pointer drag plus Move up and Move down buttons, announces moves through a live region), `SidePanel`, `PhoneFrame`.

## AWS resources

- `ServiceStack` refactor; platform stack uses it unchanged in behaviour (template assertions stay green).
- Forms stack: API and migration functions from the forms image, HTTP API, RDS Proxy, `forms_app` secret, alarm; env `GETAUDITS_ACCESS_JWKS_URL`.
- Base stack: `getaudits-<stage>-forms` image repository; CloudFront route `/api/forms/*` when `forms_api_domain` is given.
- Platform stack: KMS key (`ECC_NIST_P256`, `SIGN_VERIFY`), `kms:Sign` and `kms:GetPublicKey` for the API function, env `GETAUDITS_ACCESS_SIGNER=kms`, `GETAUDITS_ACCESS_KMS_KEY_ID`.
- CI: areas `forms` (service) and `remote-forms`; deploy jobs for the forms image and remote; first remote deploy adds the `forms` entry to `remotes.json` if missing.

## Local development

`tools/local-stack.py` writes a local ES256 key, starts the forms service on port 8703 after its migrations, and the gateway routes `/api/forms/*`. `pnpm e2e` builds the forms remote and lists it in the local `remotes.json`.

## Test plan

| Requirement | Test | Where |
|---|---|---|
| Grant sign and verify, expiry, mismatch, KMS signature conversion | unit | `services/shared/tests/test_access_grant.py` |
| Grant endpoint reduces to the service's rows and dimensions; JWKS; lookups | integration | `services/platform/tests/test_access_grant_api.py` |
| Host attaches and refreshes grants | unit | `web/host/tests/grant.test.ts` |
| BR-003-02 to 05, scoring and counts | table-driven unit | `services/forms/tests/test_content.py` |
| AC-003-01 to 08, 11 to 13 | integration (Postgres) | `services/forms/tests/test_*_api.py`, cross-tenant test |
| Freeze trigger | migration test | `services/forms/tests/test_migration_0001.py` |
| Builder reducer, conditions, autosave | unit | `web/remotes/forms/tests/*.test.ts(x)` |
| AC-003-09, 10, 14 | component and axe | `web/remotes/forms/tests/*.test.tsx` |
| AC-003-01, 02, 03, 07 in a browser | end to end | `web/e2e/tests/forms.spec.ts` |

## Risks

| # | Risk | Mitigation |
|---|---|---|
| R1 | The builder is the largest screen; it may exceed its budget. | Lazy dialogs per field type; budget check in CI. |
| R2 | Grants grow too large for headers once services need location scopes. | Per-service reduction (A2); outbox copy of access as the fallback, decided when a service needs it. |
| R3 | KMS signing latency on grant requests. | One sign per user per service per 5 minutes; AWS-only check in the runbook. |
| R4 | Two authors editing one draft lose work. | Revision check (A8) and a clear reload message. |

## Traceability

| Spec item | Plan section | Tasks |
|---|---|---|
| FR-003-40 to 42, Q5 | ADR-005, Shared package, Platform, Host | T1, T2, T3 |
| FR-003-01 to 07, 43 | Forms service, Forms remote | T5, T7, T11 |
| FR-003-10 to 22 | Forms remote, content models | T6, T12, T13, T14, T15 |
| FR-003-30 to 35 | Forms service | T6, T8, T9 |
| AC-003-01 to 14 | Test plan | T5 to T17 |
