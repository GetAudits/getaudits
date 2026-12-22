# 012. Plan

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1) |
| Spec | [spec.md](spec.md) |
| Research | [research.md](research.md) |

## Summary

Each service, remote and the host keeps its own SemVer version in its manifest. CI on pull requests checks a changed module raised its version. On `main`, after e2e, a publish job per module pushes the unpublished version to GitHub Packages (container image for services, npm package of built files for remotes and the host) and tags it. Deploy jobs then take that package: images are copied to ECR under the version tag and the functions move to it; remote files are unpacked into their version folder. Rollback works by version.

## Assumptions

| # | Assumption | Status |
|---|---|---|
| A1 | Versions live in each module's manifest (D1). `tools/module_versions.py` reads them; no new dependency (Python `tomllib`, `json`). | Decided |
| A2 | The bump check compares each changed module's version with `main`'s using the areas in `tools/ci_changes.py`; shared code changes require every dependent module to bump. | Decided |
| A3 | Service image name `ghcr.io/getaudits/<module>-service:<version>`, labelled with the commit (`org.opencontainers.image.revision`). | Decided |
| A4 | Image copy GHCR to ECR by `docker pull`, `docker tag`, `docker push` (`cd/service-image.sh`), so ECR gets a single image manifest; `buildx imagetools create` was dropped because it can write an image index Lambda refuses (T3 to T5 log). | Decided |
| A5 | A remote package holds its `dist/` plus `remote.json`, built with base `/remotes/<m>/<version>/` (R1). The host package holds the host's `dist/` built with base `/`, no `remote.json`, and deploys to the bucket root. Packages are published from a staged folder with its own `package.json` (no `private` flag); the workspace manifests stay private. If R1 fails, remote packages hold per-stage builds and this assumption changes in tasks.md. | Decided (T1: R1 holds; the e2e stack builds every remote with the root-relative base) |
| A6 | The deploy jobs publish, so each needs `packages: write` and `contents: write` (tags) on `GITHUB_TOKEN`. | Decided |
| A7 | Tags named by kind (`<module>-service/vX.Y.Z`, `<module>-remote/vX.Y.Z`, `host/vX.Y.Z`), created through the REST API with the workflow token (`contents: write` on the publish job only). | Decided |
| A8 | Nothing is ever deleted (BR-012-03). | Decided |

## Constitution check

No application data, tenant tables or UI change. Article 11 (boundaries): no new runtime dependency. The em dash and product name guardrails apply to every new file.

## AWS resources

None new. The deploy role (runbook section 1) keeps ECR push and Lambda update; ECR repositories stay in the base stack.

## Test plan

- `tools/tests/test_module_versions.py`: module discovery, version read, bump check against a fake base (pass and fail), shared code fan-out.
- `tools/tests/test_workflows.py`: publish jobs per module (needs, permissions, skip when published), deploy jobs consume the package version, tags job, rollback by version.
- e2e: the stack serves a remote built with the root-relative base (R1).

## Risks

- R1 fails: remotes stay built per stage; packages still record each version.
- GitHub Packages storage limits on the free plan: images are small Lambda images; kept, never deleted (BR-012-03). Check usage monthly.

## Traceability

| FR | Tasks |
|---|---|
| FR-012-01, 02, 09 | T1, T2 |
| FR-012-03, 04, 07 | T3, T4 |
| FR-012-05 | T1, T5 |
| FR-012-06 | T4, T5 |
| FR-012-08 | T6 |
