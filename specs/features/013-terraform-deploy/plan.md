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
| A2 | Terraform state is in S3: the bucket `getaudits-dev-tfstate-<account>-<region>` (versioned, encrypted, private), key `dev/terraform.tfstate`, an S3 lock file per run (Terraform 1.10+, no DynamoDB table). `cd/tf-dev.sh` creates the bucket and moves a local state once (013 T7) | Decided |
| A3 | The public API (011) is in the Terraform (`public_api.tf`; the service module's `http_functions` gives each service its public function and the platform its authorizer). The authorizer is TOKEN, not REQUEST: the Lambda Web Adapter forwards a REQUEST event, which looks like an HTTP request, to the app as that request; the path comes from the `methodArn` (013 T6) | Decided |
| A4 | The Lambda Web Adapter base image is mirrored to GitHub Packages, so builds are not rate limited by the public registry | Decided |
| A5 | Provisioning runs as the owner connection in one transaction; the Cognito invite is the last step before the commit | Decided |

## Design: own sign-in page (T9)

The web client allows `ALLOW_ADMIN_USER_PASSWORD_AUTH` beside custom auth and refresh; no SRP or plain password flow for the browser (009 T28 stands). `CognitoIdentity.sign_in_with_password` calls `AdminInitiateAuth`; Cognito runs the pre-authentication trigger, whose refusal comes back as `UserLambdaValidationException` and is shown in the trigger's words. `NEW_PASSWORD_REQUIRED` returns the session to the page, and `set_new_password` answers it with `AdminRespondToAuthChallenge`. The platform role already allows both calls. The host's `/login` and the tenant's `/login/<code>` show the form when the session is Cognito; tokens go to `useTokens`, so refresh and sign-out work as for a mobile code sign-in. Forgot password stays with the administrator (Users, resend invite) until a reset flow is specified.

## Design: provisioning

The migration app's `/events` reads the event: no action (or `migrate`) migrates; `provision-tenant` validates the request, refuses a taken code, inserts the tenant, calls `platform.seed_tenant_defaults`, finds the Owner role and the `GLOBAL` hierarchy node, sends the invite, inserts the user and its Owner role, then commits. Errors answer 400 (`invalid`, `tenant_exists`), 502 (the sign-in service) or 500. The migration function gets `GETAUDITS_USER_POOL_ID`; its role already allows `AdminCreateUser` on the pool.
