# 013. Plan

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1) |
| Spec | [spec.md](spec.md) |
| Research | [research.md](research.md) |

## Summary

Terraform describes the dev stage (one file per area, a shared `modules/service` for every service). The pipeline builds images, pushes them to ECR, runs migrations and moves the functions over OIDC; the host and remotes go to the web bucket. Provisioning is a second action of the platform migration app, written in `getaudits_platform.provision`.

## Assumptions

| # | Assumption | Status |
|---|---|---|
| A1 | Dev uses one RDS PostgreSQL instance, no RDS Proxy, one IAM role per service | Decided |
| A2 | Terraform state stays on the product owner's machine for now; an S3 backend follows | Deferred |
| A3 | The public API (011) is not yet in the Terraform; CI skips its steps while its variables are empty | Deferred |
| A4 | The Lambda Web Adapter base image is mirrored to GitHub Packages, so builds are not rate limited by the public registry | Decided |
| A5 | Provisioning runs as the owner connection in one transaction; the Cognito invite is the last step before the commit | Decided |

## Design: provisioning

The migration app's `/events` reads the event: no action (or `migrate`) migrates; `provision-tenant` validates the request, refuses a taken code, inserts the tenant, calls `platform.seed_tenant_defaults`, finds the Owner role and the `GLOBAL` hierarchy node, sends the invite, inserts the user and its Owner role, then commits. Errors answer 400 (`invalid`, `tenant_exists`), 502 (the sign-in service) or 500. The migration function gets `GETAUDITS_USER_POOL_ID`; its role already allows `AdminCreateUser` on the pool.
