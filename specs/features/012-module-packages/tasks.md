# 012. Tasks

RPI phase 2 output. Follow in order; one pull request per task; every task test first.

Board: feature #448; tasks T1 to T6 are #449 to #454 in order.

| # | Task | FR / AC | Files | Done when | Status |
|---|---|---|---|---|---|
| T1 | Prove R1: build one remote with base `/remotes/<m>/<v>/` and load it from the host in the e2e stack; settle A5 | FR-012-05 | `web/remotes/*/vite.config.ts`, `web/e2e/*`, plan.md A5 | e2e passes with a root-relative remote | done |
| T2 | `tools/module_versions.py`: list modules and versions; `--check <base>` fails a changed module without a higher version; CI job on pull requests; set starting versions | FR-012-01, 02, 09, AC-012-01, 07 | `tools/*`, `.github/workflows/ci.yml`, tests | AC-012-01 and AC-012-07 pass in tests | todo |
| T3 | Publish jobs on main after e2e: service images to ghcr.io, remotes and host to npm.pkg.github.com from a staged package (workspace manifests stay private), skip published versions; tags by kind (FR-012-07) | FR-012-03, 04, 07, AC-012-02, 03, 05 | `.github/workflows/ci.yml`, `tools/*`, tests | workflow tests pass; first run publishes every module | todo |
| T4 | Service deploy jobs copy the published image to ECR under the version tag and move the functions to it | FR-012-06, AC-012-04 | `.github/workflows/ci.yml`, `cd/*`, tests | dev functions run `<ecr>:<version>` | todo |
| T5 | Remote and host deploy jobs unpack the published package into the version folder and point `remotes.json` at the version | FR-012-05, 06, AC-012-03 | `.github/workflows/ci.yml`, tests | dev serves the remote from `/remotes/<m>/<version>/` | todo |
| T6 | Rollback by version for services and remotes; runbook, README and CLAUDE.md (tags made by CI, D3) | FR-012-08, AC-012-06 | `cd/*`, `.github/workflows/rollback.yml`, `docs/runbook.md`, `README.md`, `CLAUDE.md` | AC-012-06 in the rollback test; docs tests pass | todo |

## Implementation log

- T1: R1 holds. Every e2e remote (configuration in two versions, forms, schedules, audits and the six module remotes) is now built with the root-relative base `/remotes/<m>/<v>/` (`web/e2e/stack/config.mjs`), and the host loads them from the gateway's origin; the full e2e suite on the pull request is the proof. A built remote's `mf-manifest.json` then has `publicPath` `/remotes/<m>/<v>/` and no host name. Only the entry URL in `remotes.json` stays absolute in the e2e stack. Locally on Windows, Git Bash rewrites a `/remotes/...` environment value into a Windows path; CI and the e2e stack (set from Node) are not affected.
