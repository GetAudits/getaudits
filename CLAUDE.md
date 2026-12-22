# GetAudits build: rules for Claude

This repository is the GetAudits rebuild: React micro-frontends, Python microservices, AWS. Other products are out of scope; never bring their scope here.

## Method: SDD + RPI, no exceptions

1. **Spec first.** No code without an approved `spec.md`, `research.md`, `plan.md` and `tasks.md` in `specs/features/NNN-name/` (constitution Article 1).
2. **Research** finds facts with sources; **Plan** decides how; **Implement** follows tasks.md in order. Approval gates are removed (constitution amendment 1, product owner, 19-12-2026, to deliver by 25-12-2026): for each feature, write spec, research, plan and tasks together in one pull request; it merges automatically when CI is green, which records the approval (set each Status row to "Approved by merge"), and implementation starts right after. Open questions take the recommended option and are listed in the spec for the product owner's later review. Every pull request merges automatically when its checks are green (`tools/automerge.py`); label it `no-automerge` to hold it. CodeAnt AI reviews every pull request (installed by the product owner, 20-12-2026): a standing "changes requested" review from it or from a person holds the merge, and its comments are read and real findings fixed before or right after the merge.
3. **When the plan is wrong:** stop, make the smallest fix, record it in the tasks.md Implementation log, and update plan.md (and spec.md if behaviour changes) in the same change.
4. **Clarifications** are marked `[NEEDS CLARIFICATION: ...]`, never guessed. Assumptions in plan.md carry a status: Decided, Pending, Deferred.

| Phase | Agent | Writes |
|---|---|---|
| Spec | `getaudits-spec-writer` | `spec.md`, seeded `research.md`, feature index row |
| Research | `getaudits-spec-researcher` | `research.md` |
| Plan | `getaudits-spec-planner` | `plan.md`, `tasks.md` |
| Implement | `getaudits-spec-implementer` | code and tests in this repository, task status, Implementation log |

Sources of truth, in order: `specs/constitution.md`, `specs/architecture-decisions.md`, `specs/product.md`, the feature's files. Business reference: recorded portal in `../../GetAudits/screens/output-live` and `../../GetAudits/screens/demo` (read only), in the reference repository `srikrishnatejakamma/GetAduits` (local clone at `../../GetAudits`). Citations in specs that start with `screens/` or `portal-app/` point there.

## Layout

`web/host`, `web/remotes/<module>`, `web/packages/<name>` (TypeScript, pnpm workspaces); `services/shared`, `services/<module>` (Python, uv workspace); `deploy/terraform/dev` and `deploy/terraform/modules` (Terraform, ADR-006); `deploy/lambdas` (Cognito trigger code Terraform zips). The CDK app was removed (013 T8). One module = one remote + one service.

## Branches

Trunk-based: never commit on `main`; work on a short-lived branch named `<type>/<name>` (types: spec, research, plan, feature, fix, chore, docs, spike; for example `feature/001-foundation-t7-t14`), one pull request per phase output or task group, squash merge. Each module (a service, a remote or the host) has its own version in its manifest; a pull request that changes a module must raise it (`tools/module_versions.py --check`). CI publishes each new version to GitHub Packages and tags it by kind, `<module>-service/vX.Y.Z`, `<module>-remote/vX.Y.Z` or `host/vX.Y.Z` (feature 012, product owner decision D3); nobody makes release tags by hand. Shared git hooks in `.githooks/` enforce this once `git config core.hooksPath .githooks` is set. Full rules: [Branching and releases](https://github.com/GetAudits/getaudits-handbook/blob/main/ways-of-working/branching.md) in the handbook.

## Quality flow (run before marking any task done)

A task is done only when all of these are true (sub-task, story, feature and epic levels: [Definition of Done](https://github.com/GetAudits/getaudits-handbook/blob/main/ways-of-working/definition-of-done.md) in the handbook, the source for every level; keep this list in step with it):

- the test was written first and the task's "Done when" check passes;
- the quality flow below is clean;
- the task tests and the full suite of every package it touched pass;
- no guardrail violation (no em dash, no other product's name, no secrets or recorded account data, no `set_config`, no `BYPASSRLS`);
- tasks.md status is `done`, with any deviation in the Implementation log and plan.md (and spec.md if behaviour changed) updated in the same change;
- its sub-tasks are closed, or a Deferred AWS-only sub-task is moved under the feature;
- the pull request is reviewed, CI is green and it is merged to `main`.

Python, from the repository root:
```
uv run ruff check --fix .
uv run ruff format .
uv run ruff check .            # must be clean
uv run ruff format --check .   # must be clean
uv run pytest <task tests>
```
TypeScript, from the repository root:
```
pnpm -r lint
pnpm -r test
pnpm -r build                  # at the end of a batch, plus size and duplicate-React checks
```
At the end of a batch run the full suites: `uv run pytest` and `pnpm -r test`. CI runs the same commands; a red check blocks merge.

Ruff rules are set in `pyproject.toml` (T1): `target-version = "py312"`, line length 100, rule sets `E, F, W, I, B, UP, S, SIM, RUF, N, ASYNC`; `S101` (assert) allowed in `tests/`. Do not add `# noqa` without a reason in the same line.

## Code rules (from the constitution and ADRs)

- Tenant set with `BEGIN` + `SET LOCAL app.tenant_id = '<validated id>'`; never `set_config`, never per connection. psycopg with prepared statements off.
- Every tenant table: forced row-level security and a cross-tenant test.
- Entitlement checked on the server; scopes combine as a union; empty list means no restriction (plan A6).
- Ids: 32-character lowercase hex. Times: UTC stored, shown in the location's time zone.
- Every create, update, submit, reopen and archive writes the activity log.
- Remotes never import each other or read tokens; React, react-dom, react-router and the UI kit come from the host (`import: false`).
- A service reads and writes only its own schema. The OpenAPI schema is the contract with its remote; breaking changes need a new version.
- Reports and AI output never claim compliance or certification; AI output is labelled as a draft.
- No em dash (U+2014) in any file. Plain English.

## Guardrails (enforced, not advisory)

Hooks in `.claude/settings.json` run `.claude/hooks/getaudits_guard.py` on every tool call. Before a call they block: `git push`, `git commit --no-verify`, `cdk destroy`, `cdk deploy` and `cdk bootstrap` (the CDK app is removed), any Terraform command that changes AWS or the state (`apply`, `destroy`, `import`, `state`, `taint`) outside `cd/tf-dev.sh`, SAM and Pulumi, and `aws` commands that delete (delete, remove, terminate, deregister, purge, `s3 rm`, `s3 rb`); any write in this repository containing an em dash, another product's name (patterns `g[o]audit` and `g[r]anite`, any case, in content or path; product owner, 18-12-2026 and 21-12-2026), a `.env` file (except `.env.example`) or what looks like an AWS key or private key; code under `web/`, `services/`, `deploy/` while no feature has an approved plan; `set_config(` or `BYPASSRLS` in non-test code. After each Python edit they run ruff fix, format and check, and report anything left. If a guardrail blocks you, fix the cause; do not work around it (for example by writing files through the shell). CI runs the same checks for anything a hook cannot see.

## Commit messages

Every commit message references its board item as `#N` (task, story or sub-task on `feature/*` branches; any typed board issue otherwise), for example `001 T7: RLS tests (#13)`. `.githooks/commit-msg` refuses a message without one and CI (the `changes` job in `ci.yml`) checks the number is a real board issue of the right type. Merge commits are exempt.

Never add `Co-authored-by:` trailers, "Generated with Claude Code" lines or any other tool attribution to commits or pull requests (product owner rule). `.claude/settings.json` turns Claude Code's attribution off, the guard hook blocks commit and pull request commands that contain it, and `.githooks/commit-msg` rejects such commits (there is no CI check for this; product owner, 19-12-2026). When squash merging on GitHub, delete any `Co-authored-by:` lines GitHub suggests in the merge box.

## Safety

Deploys (product owner, 21-12-2026, #440 and #456): the infrastructure is Terraform (ADR-006). Claude may run `terraform init`, `validate` and `plan` for `deploy/terraform/dev`, and apply **only** through `cd/tf-dev.sh`, which proves the credentials belong to the dev account (`GETAUDITS_DEV_ACCOUNT`) before anything runs and applies only a saved plan that deletes or replaces nothing; a plan that deletes is for the product owner. The one exception (product owner, 22-12-2026, #490): an API Gateway deployment replaced create-before-destroy, a snapshot of the API's routes that holds no data; the wrapper allows only that. Claude may run the runbook's `aws` steps (Lambda invokes, image pushes, `s3 cp`, CloudFront invalidations) with the product owner's local AWS profile, and must prove the account (`aws sts get-caller-identity`) before any command that changes AWS. Never deploy another stage, never destroy or delete AWS resources or data, never use SAM or Pulumi, never write credentials, account ids, keys or the product owner's local paths into the repository, a commit, a pull request or a log. Report each stack's outcome before the next. Install only packages that plan.md names. Do not commit or push unless the user asks. Recorded data in the reference repository may hold account details: read for field shapes only, never copy values into code, fixtures or docs.
