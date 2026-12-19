# Constitution, GetAudits

Draft, 18-12-2026, proposed by Claude for product owner review. These principles apply to every feature. A plan that breaks one must say which, why, and get the amendment approved before implementation. Amendments are recorded at the bottom.

## Article 1. Spec before code

No feature is implemented without an approved spec.md, research.md, plan.md and tasks.md. Acceptance criteria must be testable. When implementation shows the spec was wrong, the spec is updated in the same change.

## Article 2. Tenants never see each other

Every tenant table has row-level security. Every request sets its tenant inside the database transaction (`SET LOCAL`), never per connection. Every tenant table has an automated test proving one tenant cannot read or change another's rows.

## Article 3. Entitlement is enforced on the server

A user sees only the companies, locations, departments and checklists their entitlement allows, and only the actions their role's policies and licence tier (FULL, LITE, GUEST) allow. Hiding a button in the browser is never the only check.

## Article 4. A submitted audit is evidence

Once an audit is submitted, its answers, photos, scores, time and location are locked. A correction is an audited reopen by a permitted role, which keeps the original. Records are archived, not deleted, unless a data subject's legal right requires erasure, which is itself logged.

## Article 5. Every change is logged

Every create, update, submit, reopen, archive, assign and approve is written to an append-only activity log with user, time, tenant, and before and after values.

## Article 6. Field first

Screens used by auditors and assignees work on a mid-range phone over a weak connection, within the download budgets set in feature 001. Photos are compressed before upload.

## Article 7. Times are exact and local

Times are stored in UTC and shown in the time zone of the location the record belongs to. Due dates, missed and overdue states are computed in that time zone.

## Article 8. Report, never certify

GetAudits records what auditors found. Reports, scores and summaries never state that an organisation is compliant, certified or audited to a standard. Generated output says it was prepared from recorded answers and needs review by the responsible person.

## Article 9. AI drafts, people decide

AI features (Copilot, convert document) produce drafts only. A person reviews and saves every AI-drafted checklist, finding or action. AI output is labelled as AI drafted until a person edits or approves it. Tenant data sent to an AI model stays within the tenant's processing terms. [NEEDS CLARIFICATION: which model provider and data processing terms apply.]

## Article 10. Personal data is minimised

Personal data (names, emails, phone numbers, photos of people) is collected only where a feature needs it, masked where full values are not needed, and handled under the privacy laws of the countries served (product.md NFR-06).

## Article 11. Boundaries of the build

- Each frontend module is a micro-frontend remote and each backend module a Python microservice (ADR-001, ADR-002). A remote never imports another remote; a service never reads another service's schema.
- The OpenAPI schema produced by each service is the contract with its remote. A breaking change needs a new version, not an edit.

## Article 12. Accessible basics

Every screen works by keyboard, has visible focus, labelled controls, and colour contrast that meets WCAG 2.2 AA, in light and dark theme.

## Amendments

| # | Date | Article | Change | Approved by |
|---|---|---|---|---|
| 1 | 19-12-2026 | Article 1 | Approval gates removed to deliver by 25-12-2026: spec, research, plan and tasks are still written first and kept in step with the code, but a feature's documents count as approved when their pull request merges green. The product owner reviews after merge and asks for changes through new tasks. | Product owner (chat, 19-12-2026) |
