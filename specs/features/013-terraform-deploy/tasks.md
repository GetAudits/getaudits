# 013. Tasks

RPI phase 2 output. Follow in order; one pull request per task; every task test first.

Board: feature #470.

| # | Task | FR / AC | Files | Done when | Status |
|---|---|---|---|---|---|
| T1 | Terraform for the dev stage and the apply wrapper | FR-013-01 | `deploy/terraform/*`, `cd/tf-dev.sh` | apply with no deletes; site answers | done (#459, #460, #461, #462) |
| T2 | CI deploys over OIDC; merges start the deploy; images from the mirrored adapter, single manifests | FR-013-02, AC-013-01 | `.github/workflows/*`, `tools/automerge.py`, `cd/repo_vars.py` | a merge deploys every changed module and smoke passes | done (#463, #464, #465, #466, #467, #468) |
| T3 | Host built with the Cognito settings | FR-013-03, AC-013-02 | `deploy/terraform/dev/outputs.tf`, `cd/repo_vars.py`, `.github/workflows/ci.yml` | the site opens the hosted UI | done (#469) |
| T4 | Provision a tenant and its first Owner (#471) | FR-013-04, 05, AC-013-03, 04 | `services/platform/src/getaudits_platform/{provision,migrate_app}.py`, tests, `deploy/terraform/dev/services.tf`, `docs/runbook.md` | tests pass; a dev tenant and Owner exist and the Owner signs in | done (#472, #476) |
| T9 | GetAudits' own email and password sign-in page (#474) | FR-013-06, 07, AC-013-05, 06 | `services/platform/src/getaudits_platform/{identity.py,routes/sign_in.py}`, `web/host/src/shell/signIn.tsx`, `deploy/terraform/dev/identity.tf`, `infra/stacks/base.py`, tests | tests pass; the Owner signs in on the dev site | done (#475, #476) |
| T5 | Runbook first deploy written for Terraform (#479) | FR-013-01 | `docs/runbook.md` | the runbook names no CDK step for dev | done |
| T6 | Public API (011) in Terraform (#480) | A3 | `deploy/terraform/dev/*` | public API variables set; CI updates its functions | in progress |
| T7 | Terraform state in S3 with locking (#481) | A2 | `deploy/terraform/dev/*` | state no longer only on one machine | done |
| T8 | Remove the CDK `infra/` (#482) | ADR-006 | `infra/`, CI | nothing deploys with CDK | todo |

## Implementation log

- T1: the free plan refused Aurora, so dev uses one RDS instance (A1). The account's existing GitHub OIDC provider is read, not created.
- T1: the master user on RDS is not a superuser; role hardening changes only attributes a role holds (R5).
- T2: pushes by the workflow token start no CI, so the automerge dispatches CI on `main` with the previous commit as the base (R2). The OIDC trust takes the immutable subject too (R3). The adapter is mirrored to GitHub Packages after the public registry rate limited a build (A4). Deploy images are single manifests (R4). Parallel remote deploys retry the manifest and history writes.
- T3: CI built the host without `VITE_COGNITO_*`; the first fixed host was built and published by hand through the runbook's `s3 cp` and invalidation steps while the pull request ran.
- T2: deploys after a partial change skipped every deploy job: the implicit `success()` of a job's condition counts jobs skipped further up (the tests of unchanged modules, through `e2e`), so only full deploys ran. Each deploy job now runs on `!cancelled()` with `e2e` and its own test job succeeded.
- T9: the Cognito hosted UI answered "Invalid parameter in request" to the first Owner's password, before any trigger ran: the web client allowed no password flow (009 T28). The product owner chose GetAudits' own sign-in page (22-12-2026), so the platform signs in with the admin password flow instead of opening a password flow to the browser.
- T9: with password sign-in allowed, Cognito answered "Error in authentication": its sign-in trigger waits at most 5 seconds, and the platform internal function it asks for the tenant's rules took over 6 seconds to start cold. A schedule calls that function every 5 minutes (an empty payload, refused before any database work), so one instance stays warm.
- T4: the first Owner signed in to "No companies": the host admits nobody without a company in scope, and a new tenant had none, so the Owner could not reach Configuration to add one. Provisioning now also creates the first company, named after the tenant, with its activity log row. GADEV's first company was added through the Companies API as its Owner.
- T9: an unknown email got "This account belongs to no organisation." while a wrong password got the generic answer, so the page told who has an account. Cognito runs the pre-authentication trigger for unknown users too (`userNotFound`); the trigger now lets those through untouched, and Cognito answers as for a wrong password.
- T4, T9: the product owner signed in on the dev site's own sign-in page as the first Owner of the tenant GADEV and reached Get Started (22-12-2026).
- T5: the CDK had two settings the Terraform lacked: the SMS settings for mobile codes (009 T31) and Copilot's monthly allowance (010). Both are Terraform variables now (`sms`, `ai_monthly_tokens`), off by default, so the runbook names no CDK option; nothing changes in AWS until they are set.
- T7: the state moved to S3 on 22-12-2026 (`cd/tf-dev.sh` created the bucket and migrated the local state; the next plan read it and showed no change). The CloudFront routes had been fed back through a local `routes.auto.tfvars.json`, which would have stayed on one machine: the wrapper now reads them from the state's own `api_domains` output into a temporary var file. Two wrapper fixes on that run: the AWS CLI paged its output (`AWS_PAGER` is now empty) and Terraform reads a var file as JSON only when its name ends in `.tfvars.json`.
- T6: the public API went to dev on 22-12-2026 (90 resources). The reference answered 200 and a missing key 401, but any key got 502: the authorizer function never saw the event, because the Lambda Web Adapter took API Gateway's REQUEST authorizer event for an HTTP request to `/v1/...` (404) instead of passing it to `/events`. The CDK stack had the same design and was never deployed, so this was found here. The authorizer is now TOKEN (the path read from the `methodArn`; REQUEST events still work), and the platform's own public functions read the access keys from the platform API inside the module, which broke a dependency cycle. API Gateway had no account log role in the region; the Terraform sets one. Changing the authorizer replaces the API deployment, which `cd/tf-dev.sh` refuses by rule; the product owner applies that plan.
