# GetAudits: architecture decisions

Started 18-12-2026. Each record states what was decided, by whom, and what it rules out. A part marked Proposed is a recommendation waiting for the product owner; nothing is built on it until it is Accepted. Tenancy follows the pooled model: all tenants in one database cluster, isolated by row-level security, with a tenant registry.

| ID | Decision | Status |
|---|---|---|
| ADR-001 | Frontend in React, as micro-frontends | Accepted 18-12-2026; tooling Proposed |
| ADR-002 | Backend as Python microservices, one per module | Accepted 18-12-2026; framework Proposed |
| ADR-003 | Hosting on AWS | Accepted 18-12-2026; services Proposed |
| ADR-004 | One repository now, split per module later | Accepted 18-12-2026 |
| ADR-007 | One internal write to another service, when it is safe to repeat | Accepted by merge of feature 033, 26-12-2026 |

## ADR-001. Frontend in React, as micro-frontends

**Status:** React and micro-frontends accepted by the product owner, 18-12-2026. Tooling Proposed.

**Decision.** A React host (shell) app owns sign-in, the company switcher, the role and entitlement based menu, routing, the home page and the shared UI kit. Each module is a separately built and deployed remote loaded at runtime: configuration, forms, audits, reports, schedules, actions, notifications (see product.md).

**Proposed tooling, to confirm in feature 001 research:** Vite with Module Federation (`@module-federation/vite`), TypeScript, React Router, Vitest and Playwright.

**Rules.**
1. React, React DOM, the router and the UI kit are shared singletons provided by the host. A remote never bundles its own copy.
2. Remotes do not import each other. They communicate through the URL and a small typed event contract published by the host (for example "company changed").
3. Sign-in, tenant and role come from the host only; a remote never reads tokens itself.
4. Each remote has its own pipeline and version. The host loads remotes from a manifest, so a remote can be rolled back on its own.
5. A remote that fails to load shows an error panel in its area; the rest of the app keeps working.
6. Download size per remote is checked in CI, because auditors on LITE licences work on mid-range phones on weak signal (product NFR-02).
7. Each remote talks only to its own backend service (ADR-002).

**Consequences.** Modules can be released independently. The cost is version alignment of shared libraries, a manifest to manage, and cross-module screens (home page summaries) built from each service's API rather than shared code.

## ADR-002. Backend as Python microservices, one per module

**Status:** Python microservices accepted by the product owner, 18-12-2026. Framework and libraries Proposed.

**Context.** The recorded GetAudits backend is already split by area: `/scg/platform`, `/scg/form`, `/scg/audit`, `/scg/report-composer`, `/scg/schedule`, `/scg/risk`, `/scg/notification`. This build keeps that split.

**Decision.** Independent Python microservices, each separately built, deployed and scaled, one per module and database schema: platform, form, audit, report-composer, schedule, action, notification, plus a worker for the outbox, scheduled jobs and outside calls.

**Proposed building blocks, to confirm in feature 001 research:** FastAPI, Pydantic for input checks, SQLAlchemy Core or psycopg 3 for SQL, Alembic for migrations, pytest, uv for packaging. Pydantic models generate the OpenAPI schema that the frontend types are built from.

**Rules.**
1. A service reads and writes only its own schema.
2. Services do not call each other in chains while handling a request that changes data. Changes travel through the outbox and a queue.
3. One shared Python package holds the cross-cutting code: token check, setting the tenant with `SET LOCAL app.tenant_id` inside an explicit transaction (not `set_config(..., true)`, which pins RDS Proxy connections; see feature 001 research Q5), entitlement scope checks (companies, locations, departments, checklists), date and time zone helpers, error shapes.
4. Each service has its own database role without `BYPASSRLS`.
5. A service filters every read by the caller's entitlement scope on the server, never only in the browser.

**Consequences.** Frontend and backend no longer share validation code, so the OpenAPI schema is the contract between them.

## ADR-003. Hosting on AWS

**Status:** AWS accepted by the product owner, 18-12-2026. Service choices Proposed.

**Proposed, to confirm in feature 001 research:** the host and each remote as static files on S3 behind CloudFront, with the remote manifest served from there; Python services on Lambda behind API Gateway for the pilot, with ECS Fargate as the fallback if cold starts or package size are a problem; Aurora PostgreSQL (Serverless v2 for the pilot, provisioned before scale); SQS for the outbox queue; Cognito for sign-in; infrastructure as code in AWS CDK (Python). Region not chosen: it depends on where customers are (product.md clarification).

**Consequences.** A cost estimate is not given here; it belongs in feature 001 research, with figures sourced from AWS pricing pages.

## ADR-004. One repository now, split per module later

**Status:** Accepted by the product owner, 18-12-2026, after considering one repository per module.

**Context.** The frontend and backend are micro-frontends and microservices (ADR-001, ADR-002). Separate repositories per module were considered. They would make the shared code (UI kit, host contract, shared Python package) into published, versioned packages, need a package registry for Python (GitHub Packages does not serve Python packages), turn cross-module changes into several coordinated pull requests, and need a central home for specs, agents and guardrails. Their benefits (access control per module, smaller repositories) matter once separate teams own modules.

**Decision.** Keep one repository, GetAudits/getaudits, and keep every module ready to move out.

**Rules.**
1. Each module folder (`web/remotes/<module>`, `services/<module>`) has its own `package.json` or `pyproject.toml`, its own tests, its own pipeline (path filtered), and its own version.
2. A module never imports from another module. It may import only from `web/packages/*` or `services/shared`, which are versioned like published packages.
3. Each module builds and tests on its own from its folder, without building the others.
4. Splitting a module out is triggered by a team owning it, not by size. When it happens: move the folder with its history, publish the shared packages it uses, and add an ADR.

**Consequences.** One pull request can change a feature end to end. Independent deployment and rollback are unchanged (per-module pipelines and the remote manifest). A later split needs a package registry decision for the shared Python package.


## ADR-005. Access grants for module services

**Status:** Accepted by merge of feature 003's documents (constitution amendment 1), 19-12-2026. Details in [003 plan](features/003-forms/plan.md).

**Context.** Permission sets live in the platform schema. ADR-002 forbids other services from reading it and from calling each other in chains while changing data, yet every module service must check access on the server.

**Decision.** The platform service issues an access grant: a JWT signed with ES256 (a KMS asymmetric key in AWS), valid for 5 minutes, for one named service. It carries the subject, tenant, user id and name, licence type, and the usable capsules reduced to that service's feature rows and scope dimensions. The host fetches a grant per service, caches it and sends it as `X-Access-Grant`; remotes never see it. Each service verifies the Cognito token, then the grant (signature from the platform's public JWKS, audience, expiry, and that subject and tenant match the token), and checks actions and scope from it.

**Consequences.** No call chains and no copied permission tables. Permission changes reach module services within 5 minutes. Grant size grows with scope lists; per-service reduction keeps it small, and copying access through the outbox remains the fallback.

## ADR-006. Infrastructure as code in Terraform

**Status:** Accepted by the product owner, 21-12-2026 (#456). Replaces the AWS CDK choice in ADR-003; the hosting choices there stand.

**Decision.** The AWS infrastructure is written in Terraform under `deploy/terraform/dev`, one file per area (network, database, identity, web, one per service). Terraform is applied from the product owner's machine through `cd/tf-dev.sh`, which proves the dev account first and applies only a saved plan that deletes or replaces nothing. CI keeps building, testing and deploying code (images, functions, web files); it does not apply Terraform. The database has a switch between Aurora PostgreSQL Serverless v2 and a single RDS PostgreSQL instance, because the dev account is on the AWS free plan, which refuses Aurora clusters without its express configuration (CloudFormation error on the first dev deploy, 21-12-2026).

**Consequences.** `infra/` (CDK) stays until every stack has a Terraform equivalent that has been applied to dev, then it is removed. Terraform state is local to the product owner's machine until a shared backend is chosen (feature 013 plan). Deletes are never automatic.

## ADR-007. One internal write to another service, when it is safe to repeat

**Status:** Accepted by merge of feature 033's documents (constitution amendment 1), 26-12-2026. Amends ADR-002 rule 2.

**Context.** ADR-002 forbids services calling each other in chains while changing data; changes travel through the outbox. Someone accepting an invitation waits at the screen and must be signed in at the end, so the person and their account cannot be made later from a queue.

**Decision.** A service may ask another's internal function for one write in a request when the write is all or nothing, carries an id that makes a repeat answer the same without changing anything twice, and calls no further service. The caller records its own result after the answer, and can finish by repeating the call. Everything else still goes through the outbox.

**Consequences.** The person gets an answer straight away, and no half finished state needs a hand to put right. Each such write needs a test that repeats it and one that fails after it.
