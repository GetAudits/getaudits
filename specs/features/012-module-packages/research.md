# 012. Research

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1) |
| Feature | [spec.md](spec.md) |

## Inputs read

- `.github/workflows/ci.yml`: deploy jobs build each image and tag it `${GITHUB_SHA::12}`; remote deploys version as `<package.json version>-<commit>` and build with `REMOTE_BASE_URL` set to the full site URL.
- `web/remotes/forms/vite.config.ts` lines 4 to 8: the remote's assets "must load from an absolute URL"; base comes from `REMOTE_BASE_URL`.
- `services/forms/pyproject.toml`: `version = "0.1.0"`; `web/remotes/forms/package.json`: `"version": "1.0.0"`.
- `cd/rollback.sh` (#446, merged before this feature): rolls a service back by image tag. A remote rolls back through `web/tools/manifest` (`set-version`).

## Questions answered

| # | Question | Answer | Source |
|---|---|---|---|
| R1 | Can a remote be built once for any site? | Not settled. The comment in `vite.config.ts` says assets need an absolute URL; whether a root-relative base (`/remotes/<m>/<v>/`) works with the host's federation loader is to be proved in T1 with a built remote served by the e2e stack. Fallback: keep building remotes per stage at deploy time from the package's source commit. | `web/remotes/forms/vite.config.ts` |
| R2 | Can Lambda run an image from ghcr.io? | No evidence it can. The Lambda guide says to specify "the Amazon ECR repository URI" and "The Amazon ECR repository must be in the same AWS Region as the Lambda function"; other registries are mentioned only for base images. So images are copied to ECR. | https://docs.aws.amazon.com/lambda/latest/dg/images-create.html |
| R3 | npm packages on GitHub Packages | "GitHub Packages only supports scoped npm packages" (`@NAMESPACE/PACKAGE-NAME`), so names are `@getaudits/...`. Whether a version can be republished was not found on that page: T3 treats an existing version as published and skips it (FR-012-04). | https://docs.github.com/en/packages/working-with-a-github-packages-registry/working-with-the-npm-registry |
| R4 | Pushing to ghcr.io from Actions | Use `GITHUB_TOKEN` "to publish packages associated with the workflow repository". The permission name (`packages: write`) is not quoted on that page; T3 confirms it on the first run. | https://docs.github.com/en/packages/working-with-a-github-packages-registry/working-with-the-container-registry |
