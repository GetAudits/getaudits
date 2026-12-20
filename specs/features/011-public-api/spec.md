# 011. Public API

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1); open questions take the recommended option and are listed in Decisions for the product owner's later review |
| Phase | 6 |
| Depends on | 001 (platform, access grants, infrastructure), 002 (companies, locations, users, departments), 004 (schedules), 005 (audits), 006 (actions), 007 (analytics facts for reporting), 009 group 7 (webhooks, the other direction) |
| Business spec | Product owner, 20-12-2026: cover all four public API areas (reporting, data sync, actions, schedules). Recorded screen: demo portal `screens/output-demo/mapping/operations-tasks-and-actions-api-and-webhooks-coming-soon.json` (API keys: Name, Created, Last used, Status, Copy; webhooks: URL, Events, Status, Last delivery, Send test). |
| Rules used | none |
| Remote / service | services/platform (API keys, the public authorizer, data sync endpoints), services/audits (audits and answers), services/analytics (action reporting, schedule completion), services/actions (actions endpoints), services/schedules (schedules endpoints), web/remotes/configuration (API keys page next to webhooks), infra (a public REST API with usage plans) |

## Why

Customers run other systems: BI tools, HR and ERP systems, helpdesks, maintenance calendars. Today data moves between them and GetAudits by hand. A documented, stable, secure API lets them pull results into reports, keep locations and people in step, raise actions from other tools and plan audits from their own calendars, without anyone retyping.

## Users and goals

| Persona | Goal |
|---|---|
| Customer developer or integrator | A clear, versioned API with keys, limits and a reference to build against |
| Administrator (Full, configuration full access) | Create, limit, rotate and revoke keys; see when each was last used |
| BI analyst | Pull audits, answers, actions and schedule figures into a BI tool |
| HR or ERP owner | Keep locations, people and departments in step automatically |

## User stories

- **US-011-01** As an administrator, I want to create an API key with a name, chosen permissions and an optional expiry, see its secret once, and revoke or rotate it, so that integrations are controlled.
- **US-011-02** As a BI analyst, I want to list audits with scores and answers, actions and schedule completion for a period, paged, so that I can load them into my reports.
- **US-011-03** As an HR or ERP owner, I want to create and update locations, users and departments by my own ids, one or many at a time, so that GetAudits matches my system.
- **US-011-04** As a helpdesk owner, I want to raise an action from another tool and read its status back, so that both systems agree.
- **US-011-05** As a maintenance planner, I want to create, change and archive audit schedules and read their occurrences, so that audits follow my calendar.
- **US-011-06** As a developer, I want a published reference, clear errors, limits I can see and a promise that v1 will not break, so that my integration keeps working.

## Functional requirements

### Keys and access

- **FR-011-01** API keys (configuration, full access): list with Name, Created, Created by, Last used, Expires, Permissions, Status; Create key (name, permissions, optional expiry date up to 2 years); the secret shows once with Copy; Rotate makes a new secret and keeps the old one working for 24 hours; Revoke stops it at once. At most 20 active keys per tenant.
- **FR-011-02** Permissions: `reporting:read`, `locations:write`, `users:write`, `departments:write`, `actions:read`, `actions:write`, `schedules:read`, `schedules:write`. A key may also be limited to companies and locations (empty means the whole tenant).
- **FR-011-03** A key acts as itself, not as a person: every create or change it makes writes the activity log with the actor "API key: <name>".
- **FR-011-04** Requests send the key in the `Authorization: Bearer <key>` header over HTTPS. A missing, unknown, expired or revoked key answers 401; a key without the permission or scope answers 403. Key secrets are stored only as hashes.
- **FR-011-05** Limits per key: 10 requests per second with bursts of 20, and 100,000 requests per day; above them 429 with a `Retry-After` header. Limits show on the keys page, which says they are applied on a best-effort basis (research R2).

### Conventions

- **FR-011-06** Base path `/v1`. Within v1 changes are only additions (new fields, endpoints, optional parameters). A breaking change means `/v2`, announced at least 6 months before v1 is switched off.
- **FR-011-07** JSON with camel case names; ids are GetAudits ids; times are ISO 8601 in UTC with the location's time zone given alongside where it matters; dates are local dates.
- **FR-011-08** Lists use cursor paging (`limit` up to 200, `cursor`), newest first unless stated, and return `nextCursor`.
- **FR-011-09** Every create accepts an `Idempotency-Key` header; repeating the same request with the same key within 24 hours returns the first result and changes nothing.
- **FR-011-10** Errors use the GetAudits error shape (code, message, details) with stable codes.
- **FR-011-11** The reference is published as an OpenAPI 3.1 document at `/v1/openapi.json` and a readable page in the product (and for developers without an account, the same document downloadable from the keys page).

### Reporting (read)

- **FR-011-12** `GET /v1/audits`: submitted audits with report number, checklist, company, location, auditor, audit date, submitted time, score, maximum, percentage, rating, failed count; filters date range, company, location, checklist, updated since (for incremental loads). Archived audits are listed with `archived: true`, so a copy kept by incremental loads can drop them (011 T6).
- **FR-011-13** `GET /v1/audits/{id}`: one audit with its answers (question, section, answer, score, failed, comment) and attachment names (files are not served by the API).
- **FR-011-14** `GET /v1/reporting/actions`: actions with number, title, status, priority, due date, location, checklist, audit, raised and closed times, overdue days; filters as audits plus status and priority.
- **FR-011-15** `GET /v1/reporting/schedule-completion`: planned, completed on time, completed late, missed and skipped per location or checklist and per day, week or month for a period.

### Data sync (write)

- **FR-011-16** Locations: `PUT /v1/locations/{externalId}` creates or updates by the customer's own id (name, code, company by GetAudits id or company code, address, time zone, tags, active; changed in 011 T4: companies have no external id and locations hold no custom field values, so neither is in v1); `GET /v1/locations` and `GET /v1/locations/{externalId}`; `POST /v1/locations/batch` up to 500 at a time, each reported as created, updated, unchanged or failed with the reason.
- **FR-011-17** Users: the same shape (name, email, mobile, role, locations, manager by external id, active); creating a user sends the 002 invitation; setting active false archives the user. Seat limits apply (002), and a create over the limit fails with `seat_limit_reached`. The role is given by id or name and locations by GetAudits id or external id; the email is the sign-in and cannot change through the API; a person sent inactive who has no user yet is not created (changed in 011 T5).
- **FR-011-18** Departments: the same shape (name, icon, tags, active; changed in 011 T5: which checklists a department holds is kept by the forms service, so v1 does not set it here).
- **FR-011-19** A record created in the product can be linked to an external id once with `POST /v1/{locations|users|departments}/{id}/external-id`.

### Actions

- **FR-011-20** `POST /v1/actions`: raise an ad hoc action (title, description, location, priority, due date, assignees by user id or email, action configuration, optional reference text from the source system); the 006 routing and notifications apply. A person is named by user id; an email names a third party (FR-006-20). The priority is given by a configuration priority's id or label.
- **FR-011-21** `GET /v1/actions` and `GET /v1/actions/{id}`: status, history and comments; `POST /v1/actions/{id}/comments` adds a comment, kept in the action's activity log so the product shows it there. A key sees every action in its companies and locations; archived actions are listed with `archived: true`. Closing, reviewing and approving stay in the product, where 006 and 009 rules apply.

### Schedules

- **FR-011-22** `POST /v1/schedules`, `PUT /v1/schedules/{id}`, `POST /v1/schedules/{id}/archive`: the 004 schedule shape (checklist, locations, assignees, pattern, times, time zone handling), with the same checks as the product. Locations, checklists and assignees are given by id; the service looks up their names, companies, time zones and whether they are active. "Only responsible people" stays in the product.
- **FR-011-23** `GET /v1/schedules`, `GET /v1/schedules/{id}` and `GET /v1/occurrences` (period, location, checklist, status).

## Business rules

- **BR-011-01** A key never reaches another tenant's data; every request runs inside its key's tenant with row-level security.
- **BR-011-02** API answers never include passwords, codes, tokens, signature images or file contents.
- **BR-011-03** Data sync never deletes: setting active false archives (constitution article 4).
- **BR-011-04** API texts and fields never claim compliance or certification.

## Data

| Service | New tables (forced row-level security) |
|---|---|
| platform | `api_keys` (name, prefix, secret hash, previous hash and its end time, permissions, company and location scope, expiry, created by, last used, status), `idempotency_records` (key id, idempotency key, request hash, response, expiry); `external_id` columns on locations, users and departments (unique per tenant) |
| actions, schedules | `idempotency_records` and `external_reference` text on actions |

## Outputs

- Public REST API `/v1` with its OpenAPI document; an API keys page in configuration beside webhooks (009 T26).

## Acceptance criteria

- **AC-011-01** Given a key with `reporting:read`, when it lists audits for a period, then only its tenant's submitted audits come back, paged by cursor, and `updatedSince` returns only changed ones.
- **AC-011-02** Given a key without `locations:write`, when it puts a location, then 403; with it, the first put creates (201), the same put again is unchanged (200), and a changed name updates.
- **AC-011-03** Given a batch of 3 users where one email is invalid, when it is posted, then 2 are created and invited, 1 fails with its reason, and the activity log names the key.
- **AC-011-04** Given an action posted with an `Idempotency-Key`, when the same request is sent again, then one action exists and both answers are the same.
- **AC-011-05** Given a revoked key, when it calls any endpoint, then 401; given a rotated key, the old secret works for 24 hours and then fails.
- **AC-011-06** Given more than 20 requests at once, when the limit is passed, then 429 with `Retry-After`.
- **AC-011-07** Given a tenant A key, when it asks for a tenant B id, then 404, and no tenant B data appears anywhere (cross-tenant tests for every endpoint).
- **AC-011-08** The published OpenAPI document validates, and a contract test fails when a v1 field is removed or renamed.
- **AC-011-09** The API keys page passes an automated accessibility check with no serious or critical issues; the secret is shown once only.

## Out of scope

- OAuth apps acting for a user (keys act for the tenant); file upload and download through the API; closing, reviewing and approving actions through the API; GraphQL.
- An outside developer portal with sign-up (the reference lives in the product and as a download).

## Decisions (recommended options, approved by merge)

| # | Question | Decision |
|---|---|---|
| Q1 | Which areas? | Product owner, 20-12-2026: all four (reporting, data sync, actions, schedules). |
| Q2 | One public service or each service its own part? | Each service serves its own part (ADR-002): audits and answers from audits, action reporting and schedule completion from analytics, data sync from platform, actions from actions, schedules from schedules. One public address routes to them. |
| Q3 | How are keys checked? | A platform authorizer checks the key and turns it into a 5 minute access grant for the target service (ADR-005), with the key's permissions as the grant's actions and scope. Services check the grant as they do today, so there is one access model. |
| Q4 | Limits? | Per key at the gateway (FR-011-05); the product owner can raise them per tenant later. |
| Q5 | Why can actions not be closed through the API? | Closing needs evidence review and possibly approvals (006, 009); doing it outside the product would bypass them. |
