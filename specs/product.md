# GetAudits: product spec

| | |
|---|---|
| Status | Draft, 18-12-2026, for product owner review |
| Sources | Recorded live portal (`screens/output-live`), recorded demo (`screens/demo/output-demo`), `specs/granite-erp/research/getaudits-fit.md` section 1 (reference repository, see README) |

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

Demo only, not in this release unless decided: workflow and approvals, governance, billing, media gallery, management view dashboard. [NEEDS CLARIFICATION: which demo-only modules are in scope for release 1.]

## Access model (from recordings)

A user's entitlement scopes data by companies, locations, departments and checklists, plus feature flags (for example lock audit date, can skip schedule, can lock schedule). Roles bundle policies. Licence tiers are FULL, LITE and GUEST.

## Release phases

| Phase | Content |
|---|---|
| 1 | Foundation (feature 001): host, UI kit, configuration remote and platform service, AWS pipeline |
| 2 | Forms, audits and schedules: build a checklist, schedule it, run it on a phone, submit |
| 3 | Reports and actions: report from a submitted audit, actions to closure with evidence |
| 4 | Notifications, Copilot, demo-only modules as decided |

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
