# 001. Foundation: host, UI kit, configuration pilot, platform service, AWS pipeline

| | |
|---|---|
| Status | Plan approved by product owner 18-12-2026; implementing |
| Phase | 1 |
| Depends on | none |
| Business spec | [product.md](../../product.md) Configuration module; recorded screens `screens/output-live/mapping/configuration-companies.json`, `configuration-locations.json`, `configuration-users.json`, `configuration-roles.json` and their API responses |
| Rules used | none |
| Remote / service | web/host, web/packages/ui-kit, web/remotes/configuration; services/platform, services/shared |

## Why

Every module of GetAudits needs the same base before it can be built: a host app that signs people in and knows their tenant, company, role and entitlement; a shared look; a way to load and roll back modules independently; Python services that keep each company's data apart; and a pipeline that puts all of it on AWS. Building this once, with one real module running through it end to end, proves the architecture before the other modules are moved over.

## Users and goals

| Persona | Goal |
|---|---|
| Administrator, manager, auditor | Sign in, pick a company, and reach the modules their role and licence tier allow |
| Product owner | Release or roll back one module without touching the others |
| Developer | Start a new remote or service from a working pattern, with tests and a pipeline already in place |

## User stories

- **US-001-01** As a user, I want to sign in once and switch between the companies I am entitled to, so that every screen shows the right data.
- **US-001-02** As a user, I want to see only the menu items my role allows, so that I am not shown work I cannot do.
- **US-001-03** As a user, I want the rest of the app to keep working when one module fails to load, so that one fault does not stop my day.
- **US-001-04** As the product owner, I want to roll back one module to its previous version, so that a bad release is fixed in minutes.
- **US-001-05** As a developer, I want a template remote and a template service, so that each new module starts the same way.

## Functional requirements

### Host and shared frontend

| ID | Requirement |
|---|---|
| FR-001-01 | The host shall sign users in through Amazon Cognito, and hold the session. Remotes shall never read tokens; they call APIs through a client the host provides. |
| FR-001-02 | The host shall show a company switcher listing only the companies in the signed-in user's entitlement. |
| FR-001-03 | The host shall build the menu from the user's role, policies, licence tier and the remotes listed in the manifest. |
| FR-001-04 | The host shall load remotes at runtime from a manifest that names each remote, its version and its URL. |
| FR-001-05 | When a remote fails to load or throws while rendering, the host shall show an error panel in that remote's area and keep the menu and other remotes working. |
| FR-001-06 | The host shall publish a typed event contract that remotes can subscribe to. Release 1 events: company changed, signed out. |
| FR-001-07 | React, React DOM, the router and the UI kit shall be shared singletons provided by the host. A build check shall fail if a remote bundles its own copy. |
| FR-001-08 | The UI kit shall provide the base components the pilot remote needs (layout, table with paging and filters, form fields, buttons, dialogs, date and time display in the location's time zone per constitution Article 7, light and dark theme, accessible basics per Article 12). |
| FR-001-09 | A remote shall be runnable on its own in development, with a stub host that supplies a fake session and company. |

### Pilot remote and services

| ID | Requirement |
|---|---|
| FR-001-10 | The configuration remote shall provide Companies and Locations end to end against the platform service: list with paging and filters, create, edit and archive, matching the fields in the recorded screens (research Q11). Location create includes tags and the location hierarchy node. |
| FR-001-11 | The platform service shall own tenants, companies, locations, users, roles, policies and entitlements, and answer the host's "who am I and what can I see" request. A user may hold several roles. System roles cannot be edited or deleted. |
| FR-001-12 | A shared Python package shall provide token checking, setting the tenant inside each transaction with `SET LOCAL`, entitlement scope checks, UTC and time zone handling, and one error shape for all services. |
| FR-001-13 | Every service shall connect with its own database role without `BYPASSRLS`, and every tenant table shall have row-level security. |
| FR-001-14 | Each service shall publish an OpenAPI schema; the pilot remote's API client and types shall be generated from it. |
| FR-001-15 | Every create, update and archive in the pilot shall write to the activity log (constitution Article 5). |

### Delivery on AWS

| ID | Requirement |
|---|---|
| FR-001-16 | Infrastructure shall be defined as code and create two environments: dev and pilot. |
| FR-001-17 | The host and each remote shall have their own build and deploy pipeline. Deploying a remote shall update only its manifest entry. |
| FR-001-18 | Rolling back a remote shall be done by pointing its manifest entry at the previous version, without a rebuild. |
| FR-001-19 | Each remote's pipeline shall fail when its download size exceeds its budget (host 180 KB, remote 50 KB, first page load 220 KB, compressed). |
| FR-001-20 | Each service shall have its own build, test and deploy pipeline, including database migrations. |

## Business rules

- A tenant has several companies; a company has several locations, arranged in a hierarchy. A user's entitlement scopes data by companies, locations, departments, checklists, tags and hierarchy paths, and carries a licence tier (FULL, LITE, GUEST) with seat limits (research Q11). Feature 001 enforces the company and location scopes; the other scopes are stored and enforced by the modules that own that data.
- When a user has several permission sets, their data scopes combine as a union (product owner, 18-12-2026; two recorded help texts disagreed).
- The tenant comes from the signed-in user; the selected company filters data within it, and the server rejects a company outside the entitlement.
- A remote version listed in the manifest must exist in storage; the pipeline rejects a manifest entry that points nowhere.

## Data

Tenant, company, location (address, latitude and longitude, time zone, company, hierarchy node), user, role, policy, entitlement, activity log. Fields come from the recorded screens and API responses; research lists them. The remote manifest is a file, not a table.

## Outputs

None beyond the pilot module's own screens.

## Acceptance criteria

- **AC-001-01** Given a user with access to two companies, when they switch company, then every remote on screen reloads data for the new company and no data from the first company remains visible.
- **AC-001-02** Given a user whose role lacks the configuration module, when they sign in, then the module is absent from the menu and its URL shows "not allowed".
- **AC-001-03** Given the pilot remote's URL returns an error, when a user opens the app, then the menu and host still work and the configuration area shows an error panel.
- **AC-001-04** Given remote version 2 is live, when the product owner rolls back to version 1, then users get version 1 on next page load with no rebuild of host or other remotes.
- **AC-001-05** Given a remote build that bundles its own React, when the pipeline runs, then it fails with a message naming the duplicated package.
- **AC-001-06** Given a remote whose download exceeds its budget, when the pipeline runs, then it fails and reports size against budget.
- **AC-001-07** Given two tenants with companies and locations, when a user of tenant A calls any platform API, then no row of tenant B is returned, proven by an automated test per tenant table.
- **AC-001-08** Given a user entitled to location L1 but not L2 in the same company, when they list locations, then only L1 is returned by the server, and a direct request for L2 is refused.
- **AC-001-09** Given a company or location created, when it succeeds, then the audit log holds the user, time and after values.
- **AC-001-10** Given a new developer, when they copy the template remote and template service and run the documented commands, then both run locally and their tests pass.

## Out of scope

The location "Review & QR" step and location report recipients (with the audits and notifications features). Configuration screens other than Companies and Locations (departments, tags, custom fields, associations, users, roles and permissions screens: a later feature; the platform service still holds users, roles and entitlements for sign-in). Other modules. Home page summaries. Offline capture. Load testing.

## Decisions (product owner, 18-12-2026)

- **Replacement.** This build replaces the running GetAudits backend. Keep the recorded data shapes (32-character hex ids, policy and entitlement structure) so tenants, users and data can be migrated; migration is a later feature.
- **Sign-in:** Amazon Cognito. Existing users are moved into Cognito by the migration feature.
- **Scopes combine as a union:** a user with several permission sets sees anything any of them allows.
- **Pilot:** Configuration, companies and locations, on the platform service.
- **One repository** with a pipeline per module and service.
- **Download budgets:** host 180 KB, each remote 50 KB, first page load 220 KB, compressed. Raised from 150 and 200 after the trial build measured 170 and 204 (research). Remotes must not bundle their own copy of the federation runtime.
- **Trial build first:** a throwaway trial of the module federation setup runs before planning (research Q1, Q2).

## Open questions

- [NEEDS CLARIFICATION: AWS region, which depends on where customers are. Deferred: plan keeps the region a setting; must be decided before the first deploy.]
