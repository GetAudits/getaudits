# GetAudits

New to the team? Start with the [GetAudits handbook](https://github.com/GetAudits/getaudits-handbook): setup, architecture and how we work.

A fresh build of GetAudits, a multi-tenant audit, inspection and corrective-action platform: React micro-frontends, Python microservices, hosted on AWS. Started 18-12-2026.

The recorded GetAudits portal (`screens/output-live`, 32 screens and 43 recorded API responses) and the demo recordings (`screens/demo`) are the reference for screens and behaviour. `portal-app/` is a click-through rebuild of those recordings with no backend; nothing here imports from it.

**Reference paths.** Paths that start with `screens/`, `portal-app/`, `granite-app/`, `specs/granite-erp/` or `specs/portal-app/` point into the reference repository `srikrishnatejakamma/GetAduits` (local clone at `../../GetAudits`). That repository is private and holds recorded data that may include account details, so it is not copied here.

## Stack

| Layer | Choice | Record |
|---|---|---|
| Frontend | React, as micro-frontends: one host app and one remote per module | [ADR-001](specs/architecture-decisions.md) |
| Backend | Python microservices, one per module | [ADR-002](specs/architecture-decisions.md) |
| Hosting | AWS | [ADR-003](specs/architecture-decisions.md) |

## Layout

```
getaudits/ (this repository)
  specs/                  source of truth (SDD)
    product.md
    constitution.md
    architecture-decisions.md
    templates/
    features/NNN-name/    spec.md, research.md, plan.md, tasks.md
  web/                    created in feature 001 implement phase
    host/                 shell app
    remotes/<module>/     one per module
    packages/ui-kit/      shared UI kit
  services/<module>/      Python microservices, created per feature
  infra/                  AWS infrastructure as code (CDK)
```

Feature 001 (Foundation) is being built task by task; see `specs/features/001-foundation/tasks.md` for what exists.

## Local development

Prerequisites: Node 22 and pnpm 10, uv (Python 3.12 or later), Docker.

```
pnpm install                   # web workspace
uv sync                        # Python workspace
docker compose up -d           # Postgres 16 on localhost:5433 (set GETAUDITS_PG_PORT to change)

uv run ruff check --fix . && uv run ruff format .
uv run ruff check . && uv run ruff format --check .
uv run pytest
pnpm -r lint
pnpm -r test
```

Database tests read `GETAUDITS_TEST_DATABASE_URL` (default `postgresql://postgres:postgres@localhost:5433/getaudits`, the local throwaway compose credentials). Size budgets for the web bundles are in `web/budgets.json`.

## Reference inputs

- Recorded live portal: `screens/output-live/mapping/` (screens), `screens/output-live/api/` (API responses), `api-endpoints.json`
- Recorded demo site: `screens/demo/output-demo/mapping/`
- What GetAudits is, by module and backend area: `specs/granite-erp/research/getaudits-fit.md` section 1
- Recorded screen and API mapping: `specs/granite-erp/features/014-getaudits-link/research.md`
- As-built specs of the click-through rebuild: `specs/portal-app/`

Granite ERP is out of scope for this build (product owner, 18-12-2026).

## How a feature is built (SDD + RPI)

```
spec.md (approved)
   │
   ▼
1. RESEARCH ──► research.md      facts and options, no design, no code
   │  gate: every [NEEDS CLARIFICATION] resolved or deferred
   ▼
2. PLAN ─────► plan.md + tasks.md   how; no code
   │  gate: every FR maps to a task and a test; constitution check passes
   ▼
3. IMPLEMENT ► code + tests      tasks in order, one at a time
      gate: all acceptance criteria pass; spec, plan and code agree
```

Stories and tasks are tracked on the GetAudits project board; see the [handbook](https://github.com/GetAudits/getaudits-handbook/blob/main/ways-of-working/board.md) for columns, labels and issue types. Each phase ends at a review by the product owner. The next phase starts from the written artifacts, not the previous chat. Agents and working rules: see [CLAUDE.md](CLAUDE.md).

## Feature index

| ID | Feature | Phase | Status | Depends on |
|---|---|---|---|---|
| 001 | [Foundation: host, UI kit, configuration pilot, platform service, AWS pipeline](specs/features/001-foundation/spec.md) | Implement | Plan approved | |
