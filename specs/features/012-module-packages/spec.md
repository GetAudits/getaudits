# 012. Module packages: each module a versioned, deployable artifact on GitHub Packages

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1); open questions take the recommended option and are listed in Decisions for the product owner's later review |
| Phase | 7 |
| Depends on | 001 (CI and CD pipeline, manifest tool), 010 and 011 (their stacks are deployed the same way) |
| Business spec | Product owner, 21-12-2026: "use github package each module should be deployable artifact" and "use version for each packages". |
| Rules used | none |
| Remote / service | every service under `services/<module>`, every remote under `web/remotes/<module>`, `web/host`, `.github/workflows/ci.yml`, `cd/`, `tools/` |

## Why

Today a deploy builds straight from the commit: images are tagged with the commit and remotes with `<package version>-<commit>`. Nothing records which version of a module is live, a module cannot be redeployed or rolled back by version, and the same build cannot be promoted to another stage. A versioned package per module, published once and deployed from the package, fixes all three.

## Users and goals

| Persona | Goal |
|---|---|
| Product owner | See which version of each module is live and roll one back by version |
| Developer | Raise a module's version when it changes; the pipeline publishes and deploys it |
| Operator (later stages) | Deploy the exact package tested in dev, without rebuilding |

## User stories

- **US-012-01** As a developer, I want every module to carry its own version, so that each change to a module produces a new, named release of it.
- **US-012-02** As the product owner, I want each module published to GitHub Packages under that version, so that every deployable build is kept and can be found.
- **US-012-03** As the product owner, I want deploys to use the published package for the version, so that what runs is exactly what was published.
- **US-012-04** As the product owner, I want to roll a module back to an earlier version by name.

## Functional requirements

- **FR-012-01** A module is one service (`services/<module>`), one remote (`web/remotes/<module>`) or the host (`web/host`). Its version is the `version` in its own manifest (`pyproject.toml` for a service, `package.json` for a remote or the host), in SemVer `MAJOR.MINOR.PATCH`.
- **FR-012-02** A pull request that changes a module's files (as `tools/ci_changes.py` groups them, tests included) must raise that module's version above the version on `main`; CI fails otherwise and names the module. A change to shared code (`services/shared`, `web/packages/*`) counts as a change to every module that builds it.
- **FR-012-03** On `main`, for each module whose version is not yet published, CI publishes it after the checks and e2e pass: a service as the container image `ghcr.io/getaudits/<module>-service:<version>`; a remote as the npm package `@getaudits/remote-<module>@<version>` and the host as `@getaudits/host@<version>` on `npm.pkg.github.com`, holding the built files. The workspace `package.json` files stay `"private": true` (so nothing is published from the workspace by mistake); CI publishes from a staged copy of the built files with its own `package.json` (name, version, `publishConfig.registry`, no `private`). Each package records the commit it was built from.
- **FR-012-04** A published version is never overwritten or deleted. Publishing a version that already exists is skipped, not an error.
- **FR-012-05** A remote package is built once and works on any stage: its files are addressed from the site's own origin (`/remotes/<module>/<version>/`), not a full site URL, and it carries the remote's `remote.json`. The host package holds the host's own build, addressed from the site root (`/`), with no `remote.json`; it deploys to the bucket root as today.
- **FR-012-06** Deploy jobs take the published package of the version: a service image is copied from GitHub Packages to the stage's ECR repository under the same version tag (Lambda runs images from ECR only, research R2) and the functions move to it; a remote's files are unpacked into `remotes/<module>/<version>/` and `remotes.json` points at that version.
- **FR-012-07** After a module is published, CI creates a tag on the commit that names the kind, so a service and a remote of the same module never share a tag: `<module>-service/v<version>`, `<module>-remote/v<version>` and `host/v<version>`.
- **FR-012-08** The Rollback workflow takes a version: a service moves back to that version's image (copied to ECR first if needed); a remote's `remotes.json` entry moves back to that version.
- **FR-012-09** `tools/module_versions.py` lists every module with its version, whether that version is published and which version is live on dev (when AWS is configured).

## Business rules

- **BR-012-01** One version per module; modules move independently. Patch for fixes, minor for new behaviour, major for a breaking API change (the OpenAPI rule in the constitution still applies).
- **BR-012-02** Packages are private to the GetAudits organization.
- **BR-012-03** No package, image or tag is deleted by the pipeline.

## Data

No application data. Package metadata only: version, commit, build time.

## Outputs

Packages under the GetAudits organization's Packages tab; tags by kind (FR-012-07); the versions table from `tools/module_versions.py`.

## Acceptance criteria

- **AC-012-01** A pull request that changes `services/forms` without raising its version fails CI with a message naming forms; raising it passes.
- **AC-012-02** After a merge that raises the forms service to 0.2.0, `ghcr.io/getaudits/forms-service:0.2.0` exists, and the tag `forms-service/v0.2.0` exists.
- **AC-012-03** After a merge that raises the forms remote to 1.1.0, `@getaudits/remote-forms@1.1.0` exists, and the same package's files serve the remote on dev from `/remotes/forms/1.1.0/`.
- **AC-012-04** The dev forms functions run the ECR image tagged with the published version.
- **AC-012-05** Re-running the publish for an existing version changes nothing.
- **AC-012-06** Rolling back the forms service to 0.1.0 moves its functions to the 0.1.0 image; migrations are not reverted.
- **AC-012-07** `tools/module_versions.py` lists every module with version, published and live columns.

## Out of scope

- Stages other than dev (the packages make promotion possible; the stage itself is later work).
- Publishing shared libraries (`services/shared`, `web/packages/*`) as their own packages: they are built into the modules that use them.
- Public packages.

## Decisions (recommended options, approved by merge)

| # | Question | Decision |
|---|---|---|
| D1 | Where does a module's version live? | In its own manifest (FR-012-01); no central version file. |
| D2 | Must every change raise the version? | Yes, any change to a module's files (FR-012-02), so every deployed build has its own version. |
| D3 | Who creates release tags, and how are they named? | CI, on publish (FR-012-07), named by kind (`forms-service/v0.2.0`, `forms-remote/v1.1.0`, `host/v1.0.0`). CLAUDE.md said the product owner creates `<module>/vX.Y.Z`; this changes that rule. |
| D4 | Service images: GitHub Packages only? | GitHub Packages is the record; ECR holds a copy because Lambda cannot run images from another registry (R2). |
