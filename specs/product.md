# GetAudits: product spec

| | |
|---|---|
| Status | Draft, 18-12-2026, for product owner review |
| Sources | Recorded live portal (`screens/output-live`), recorded demo (`screens/demo/output-demo`), the reference repository's GetAudits fit research, section 1 (see README) |

Module and field facts below come from the recordings. The recorded dev tenant is nearly empty, so entity fields come from forms, API shapes and filter options, not real records. Modules seen only in the demo are marked "demo only".

## Why

Organisations run audits and inspections across many locations, find problems, and must make sure each problem is fixed on time with evidence. GetAudits lets them build checklists, schedule and run audits (often on a phone at the location), produce reports, and track corrective actions to closure.

## Users and goals

| Persona | Licence tier | Goal |
|---|---|---|
| Administrator | FULL | Set up companies, locations, departments, users, roles and permissions |
| Quality or compliance manager | FULL | Build checklists, schedule audits, review reports, track actions |
| Auditor or inspector | LITE (mobile first) | Run scheduled audits at a location, capture answers, photos and evidence |
| Action assignee | FULL, LITE or third party | Fix an assigned problem, add evidence, request an extension |
| Read-only reviewer | GUEST | View reports and actions in their scope |

[NEEDS CLARIFICATION: target customers and industries, and the countries they operate in. This decides data residency, the AWS region and the privacy laws in NFR-06.]

## Modules

Each module is one frontend remote and one backend microservice (see architecture-decisions.md).

| Module | Remote | Service | What it covers (from recordings) |
|---|---|---|---|
| Configuration | configuration | platform | Companies, locations with hierarchy, departments, tags, custom fields, associations, users, roles, permissions (policies), licence tiers |
| Forms | forms | form | Template builder, form builder, checklists; field types datetime, dropdown, email, multiple choice, number, phone, rating, slider, text, single choice; AI drafting (Copilot, convert document) |
| Audits | audits | audit | Start audit by location or checklist, run and submit an audit |
| Reports | reports | report-composer | Manage reports, report settings and templates, email templates |
| Schedules | schedules | schedule | Schedules and instances (to do, in progress, due soon, missed, completed, skipped); list, calendar and summary views |
| Actions | actions | action | Corrective actions with priority, due date, assignee rules, evidence and resolution requirements, reopen, extension requests with approvers (including third parties), repeat detection |
| Notifications | notifications | notification | Distribution rules for reports; demo only: system and custom notifications, channels, broadcast, delivery log |
| Home | host | (reads others' APIs) | Landing page and summaries |

Scope, decided by the product owner 18-12-2026: every recorded screen is in scope, across the core modules above, analytics (analytics recording), get started and the template library (get started recording, template content imported as starter data), and the demo-only modules (workflow and approvals, governance, billing, media gallery, management view dashboard). Each becomes its own feature with an approved spec, research, plan and task list before code. Order: finish feature 001 first, then the features below. [NEEDS CLARIFICATION: which of these must ship in release 1 and which can follow; the phases below are a proposal.]

| Feature | Content | Main recordings |
|---|---|---|
| 002 | Configuration, the rest: departments, users, roles, permissions, custom fields, associations | admin recording, `output-live` |
| 003 | Forms and form builder | form builder recording |
| 004 | Schedules | admin recording, `output-live` |
| 005 | Audits | full portal recording, `output-live` |
| 006 | Reports, actions and notifications | admin recording, full portal recording, `output-demo` |
| 007 | Analytics and dashboards | analytics recording |
| 008 | Get started and template library | get started recording |
| 009 | Demo-only modules (may split further at spec time) | `output-demo` |
| 010 | Copilot and AI drafting on Amazon Bedrock (product owner, 20-12-2026): Copilot, Create with AI, Convert document, AI insights | `output-live` Copilot page, form builder recording, `output-demo` management view |
| 011 | Public API (product owner, 20-12-2026: all four areas): reporting, data sync, actions, schedules, with API keys | `output-demo` API and webhooks page |
| 012 | Module packages (product owner, 21-12-2026): each module a versioned, deployable artifact on GitHub Packages | none (delivery pipeline) |
| 013 | Deploy on Terraform (product owner, 21-12-2026): the dev stage, CI/CD over OIDC, provisioning a tenant and its first Owner | none (delivery) |
| 014 | Design language, "The Private Ledger" (product owner, 22-12-2026): a rich, calm look in light and dark; grouped side menu, one tabs component, filter toolbar, score ring, submit seal, command palette | none (all recorded screens restyled) |

Screen by screen mapping, with status: [screen-coverage.md](screen-coverage.md). A feature spec must cover every row it owns there.

Feature boundaries proposed by Claude from the recordings; the spec phase may split or merge them. The admin, form builder, full portal, analytics and get started recordings are the matching `output-*` folders under `screens/` in the reference repository.

### Epics

An epic is a product area made of features. It is the top level on the [board](https://github.com/orgs/GetAudits/projects/1): Epic, Feature, User Story, Task, Sub-task (handbook page `ways-of-working/board.md`). Epics group by product area, not by release, so a change to the release phases below does not move features between epics. Set up 18-12-2026 at the product owner's request.

| Epic | Outcome | Features | Status |
|---|---|---|---|
| E01 Platform foundation | Sign in, switch company, load modules, release and roll back each module on AWS | 001 | Done (20-12-2026) |
| E02 Core audit workflow | Set up the organization, build a checklist, schedule it, run and submit an audit | 002, 003, 004, 005 | Done (20-12-2026) |
| E03 Follow-up and reporting | Report from a submitted audit, take actions to closure with evidence, send reports | 006 | Done (20-12-2026) |
| E04 Insights | Analytics and dashboards over audits and actions | 007 | Done (20-12-2026) |
| E05 Onboarding | Get started flow and template library with starter content | 008 | Done (22-12-2026) |
| E06 Demo-only modules | Workflow and approvals, governance, billing, media gallery, management view dashboard | 009 | Done (22-12-2026) |
| E07 AI and integrations | Copilot and AI drafting on Amazon Bedrock, and the public API | 010, 011 | Done (22-12-2026) |
| E08 Experience and design | How GetAudits looks and feels on every screen: design language, side menu, tabs, filters, scores, submit seal, command palette | 014 | In progress (22-12-2026) |

A new feature is added to one epic's row when its spec is started. A feature split at spec time stays in its epic.

## Access model (from recordings)

A user's entitlement scopes data by companies, locations, departments and checklists, plus feature flags (for example lock audit date, can skip schedule, can lock schedule). Roles bundle policies. Licence tiers are FULL, LITE and GUEST.

## Release phases

| Phase | Content |
|---|---|
| 1 | Foundation (feature 001): host, UI kit, configuration remote and platform service, AWS pipeline |
| 2 | Forms, audits and schedules: build a checklist, schedule it, run it on a phone, submit |
| 3 | Reports and actions: report from a submitted audit, actions to closure with evidence |
| 4 | Notifications, Copilot, analytics, get started and template library, demo-only modules |

Proposed by Claude from the module dependencies; for product owner review.

## Non-functional requirements

| ID | Requirement |
|---|---|
| NFR-01 | Multi-tenant. Each tenant's data is isolated by row-level security and scoped further by the user's entitlement. |
| NFR-02 | Works on a mid-range Android phone over a weak connection for LITE users running audits. [NEEDS CLARIFICATION: is offline audit capture with later sync required in release 1?] |
| NFR-03 | List screens load under 2 s at p95 with up to 10,000 rows on the server side (paginated). |
| NFR-04 | Scale target. [NEEDS CLARIFICATION: number of tenants, users and audits per day to design for.] |
| NFR-05 | Every create, update, submit, reopen and delete is in an append-only activity log. |
| NFR-06 | Personal data handled under the privacy laws of the countries served (see the clarification under Users). |
| NFR-07 | Backups daily, point-in-time recovery for at least 7 days, restore tested quarterly. |
| NFR-08 | Light and dark theme; keyboard and screen reader basics on every screen. |
| NFR-09 | Each module released and rolled back on its own (ADR-001). |
