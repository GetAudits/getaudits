# Runbook: first deploy and AWS-only checks

For the product owner. The dev stage was first deployed with these steps on 21 and 22 December 2026 (feature 013): Terraform, images, migrations, routes, repository variables, the first full CI deploy and the first tenant. Corrections found on that run are in `specs/features/013-terraform-deploy/tasks.md`. **The checks in section 4 have not been run against AWS** unless marked; record what you find there.

Claude may plan and apply the dev Terraform only through `cd/tf-dev.sh`, and run the `aws` steps below with your profile after proving the account (CLAUDE.md, Safety). Deleting anything in AWS, another stage, and any plan that deletes or replaces are for you; the one replacement the wrapper allows is an API Gateway deployment snapshot, new one first, which holds no data (#490).

## 1. Decide

- [ ] **Region.** One AWS region for the stage (dev: ap-southeast-2). `cd/tf-dev.sh` passes it as `-var region` and it is the repository variable `AWS_REGION`; no code holds a region name (plan A5).
- [ ] **Domain.** The site starts on the CloudFront domain (`https://<id>.cloudfront.net`). A custom domain needs a certificate in `us-east-1` for CloudFront and a change to `deploy/terraform/dev/web.tf`; not built yet.
- [ ] **AWS account and role.** An account per stage, or one account for both. The deploy role GitHub Actions assumes through OIDC is in `deploy/terraform/dev/github.tf` (it reuses the account's OIDC provider for `token.actions.githubusercontent.com` when one exists; trust limited to this repository's `dev` environment, which allows deployments from `main` only). Its ARN is the output `github_deploy_role_arn` and goes in `AWS_DEPLOY_ROLE_ARN`. It may: write the web bucket, invalidate the distribution, push to each service's ECR repository, update each service's functions and invoke each migration function. Nothing else.
- [ ] **Hosted UI domain.** The Cognito domain is `getaudits-<stage>-<random suffix>` (`deploy/terraform/dev/identity.tf`), so a taken prefix does not stop the apply. People sign in on the site's own page; the domain serves the code flow and sign-out.
- [ ] **Support address (feature 008).** Where new template requests and Build it for me files are announced, the Terraform variable `support_email`. Without it requests are still saved and shown on My requests, and no email is sent.
- [ ] **Email sender (feature 006).** An address in a domain you control, the Terraform variable `email_sender`. Without it SES has no identity and the services run with email not configured (in-app notices still work; the delivery log records email as not sent). Decide whether to leave the SES sandbox (an AWS support request); until then SES only delivers to verified addresses. Keep the address out of the repository, which is public: put it in `deploy/terraform/dev/local.auto.tfvars`, which git ignores. If the address is already verified in the account for something else, also set `email_sender_exists = true`, so Terraform reads it and never changes it.
- [ ] **Alarm address (#674).** Set the Terraform variable `alert_email` in `local.auto.tfvars` to whoever looks after the stage, then plan and apply. AWS mails that address a link to confirm; until it is clicked, alarms change colour in CloudWatch but nobody is told.
- [ ] **Pending decisions in the plan.** A25: add `pyyaml` so the workflow tests parse YAML (now they read it as text). A28: database passwords reach the functions in their environment, set by Terraform (no AWS SDK needed, but readable by anyone allowed to read the function configuration, and a rotated password needs an apply), or a run-time read with `boto3`.

## 2. GitHub settings

- [ ] **The GitHub environment `dev`**, with a deployment branch rule allowing `main` only (the deploy role trusts this environment, so the rule is what keeps other branches out). No reviewers: approvals were removed (constitution amendment 1), and a merge deploys on its own. Deploy jobs are skipped until `AWS_DEPLOY_ROLE_ARN` is set, so set that variable last.
- [ ] **Repository variables** (Settings, Secrets and variables, Actions, Variables). No secrets are needed; AWS access comes from the OIDC role.

| Variable | Value | Where it comes from |
|---|---|---|
| `AWS_REGION` | the region chosen above | your decision |
| `AWS_DEPLOY_ROLE_ARN` | the deploy role's ARN | IAM |
| `WEB_BUCKET` | web bucket name | Terraform output, `cd/repo_vars.py` |
| `CLOUDFRONT_DISTRIBUTION_ID` | distribution id | Terraform output, `cd/repo_vars.py` |
| `SITE_URL` | `https://<distribution domain>` without a trailing slash | Terraform output, `cd/repo_vars.py` |
| `COGNITO_AUTHORITY` | `https://cognito-idp.<region>.amazonaws.com/<user pool id>`, built into the host for sign-in | Terraform output `cognito_authority` (`cd/repo_vars.py`) |
| `COGNITO_CLIENT_ID` | the web app client id, built into the host | Terraform output `user_pool_client_id` |
| `COGNITO_LOGOUT_URL` | `https://<hosted UI domain>.auth.<region>.amazoncognito.com/logout`, built into the host | Terraform output `cognito_logout_url` |
| `PLATFORM_ECR_REPOSITORY` | `getaudits-dev-platform` | Terraform output, `cd/repo_vars.py` |
| `PLATFORM_API_FUNCTION` | `getaudits-dev-platform-api` | Terraform output, `cd/repo_vars.py` |
| `PLATFORM_MIGRATE_FUNCTION` | `getaudits-dev-platform-migrate` | Terraform output, `cd/repo_vars.py` |
| `FORMS_ECR_REPOSITORY` | `getaudits-dev-forms` | Terraform output, `cd/repo_vars.py` |
| `FORMS_API_FUNCTION` | `getaudits-dev-forms-api` | Terraform output, `cd/repo_vars.py` |
| `FORMS_MIGRATE_FUNCTION` | `getaudits-dev-forms-migrate` | Terraform output, `cd/repo_vars.py` |
| `FORMS_RELAY_FUNCTION` | `getaudits-dev-forms-relay` | Terraform output, `cd/repo_vars.py` |
| `FORMS_INTERNAL_FUNCTION` | `getaudits-dev-forms-internal` | Terraform output, `cd/repo_vars.py` (009 T12, configuration health) |
| `SCHEDULES_ECR_REPOSITORY` | `getaudits-dev-schedules` | Terraform output, `cd/repo_vars.py` |
| `SCHEDULES_API_FUNCTION` | `getaudits-dev-schedules-api` | Terraform output, `cd/repo_vars.py` |
| `SCHEDULES_MIGRATE_FUNCTION` | `getaudits-dev-schedules-migrate` | Terraform output, `cd/repo_vars.py` |
| `SCHEDULES_EXTEND_FUNCTION` | `getaudits-dev-schedules-extend` | Terraform output, `cd/repo_vars.py` |
| `SCHEDULES_RELAY_FUNCTION` | `getaudits-dev-schedules-relay` | Terraform output, `cd/repo_vars.py` |
| `SCHEDULES_CONSUMER_FUNCTION` | `getaudits-dev-schedules-consumer` | Terraform output, `cd/repo_vars.py` |
| `SCHEDULES_INTERNAL_FUNCTION` | `getaudits-dev-schedules-internal` | Terraform output, `cd/repo_vars.py` (007 T22) |
| `AUDITS_ECR_REPOSITORY` | `getaudits-dev-audits` | Terraform output, `cd/repo_vars.py` |
| `AUDITS_API_FUNCTION` | `getaudits-dev-audits-api` | Terraform output, `cd/repo_vars.py` |
| `AUDITS_MIGRATE_FUNCTION` | `getaudits-dev-audits-migrate` | Terraform output, `cd/repo_vars.py` |
| `AUDITS_RELAY_FUNCTION` | `getaudits-dev-audits-relay` | Terraform output, `cd/repo_vars.py` |
| `AUDITS_CONSUMER_FUNCTION` | `getaudits-dev-audits-consumer` | Terraform output, `cd/repo_vars.py` |
| `PLATFORM_INTERNAL_FUNCTION` | `getaudits-dev-platform-internal` | Terraform output, `cd/repo_vars.py` (feature 006) |
| `PLATFORM_CONSUMER_FUNCTION` | `getaudits-dev-platform-consumer` | Terraform output, `cd/repo_vars.py` (009 T16, the audit trail) |
| `PLATFORM_TRIALS_FUNCTION` | `getaudits-dev-platform-trials` | Terraform output, `cd/repo_vars.py` (022 T5, emails before a trial ends) |
| `AUDITS_INTERNAL_FUNCTION` | `getaudits-dev-audits-internal` | Terraform output, `cd/repo_vars.py` (feature 006) |
| `ACTIONS_ECR_REPOSITORY` | `getaudits-dev-actions` | Terraform output, `cd/repo_vars.py` |
| `ACTIONS_API_FUNCTION` | `getaudits-dev-actions-api` | Terraform output, `cd/repo_vars.py` |
| `ACTIONS_MIGRATE_FUNCTION` | `getaudits-dev-actions-migrate` | Terraform output, `cd/repo_vars.py` |
| `ACTIONS_RELAY_FUNCTION` | `getaudits-dev-actions-relay` | Terraform output, `cd/repo_vars.py` |
| `ACTIONS_CONSUMER_FUNCTION` | `getaudits-dev-actions-consumer` | Terraform output, `cd/repo_vars.py` |
| `ACTIONS_REMINDERS_FUNCTION` | `getaudits-dev-actions-reminders` | Terraform output, `cd/repo_vars.py` |
| `ACTIONS_INTERNAL_FUNCTION` | `getaudits-dev-actions-internal` | Terraform output, `cd/repo_vars.py` (007 T22) |
| `ACTIONS_SCHEDULES_FUNCTION` | `getaudits-dev-actions-schedules` | Terraform output, `cd/repo_vars.py` (009 T23, action schedules) |
| `REPORTS_ECR_REPOSITORY` | `getaudits-dev-reports` | Terraform output, `cd/repo_vars.py` |
| `REPORTS_API_FUNCTION` | `getaudits-dev-reports-api` | Terraform output, `cd/repo_vars.py` |
| `REPORTS_MIGRATE_FUNCTION` | `getaudits-dev-reports-migrate` | Terraform output, `cd/repo_vars.py` |
| `REPORTS_RELAY_FUNCTION` | `getaudits-dev-reports-relay` | Terraform output, `cd/repo_vars.py` |
| `REPORTS_CONSUMER_FUNCTION` | `getaudits-dev-reports-consumer` | Terraform output, `cd/repo_vars.py` |
| `NOTIFICATIONS_ECR_REPOSITORY` | `getaudits-dev-notifications` | Terraform output, `cd/repo_vars.py` |
| `NOTIFICATIONS_API_FUNCTION` | `getaudits-dev-notifications-api` | Terraform output, `cd/repo_vars.py` |
| `NOTIFICATIONS_MIGRATE_FUNCTION` | `getaudits-dev-notifications-migrate` | Terraform output, `cd/repo_vars.py` |
| `NOTIFICATIONS_CONSUMER_FUNCTION` | `getaudits-dev-notifications-consumer` | Terraform output, `cd/repo_vars.py` |
| `NOTIFICATIONS_SWEEPER_FUNCTION` | `getaudits-dev-notifications-sweeper` | Terraform output, `cd/repo_vars.py` |
| `NOTIFICATIONS_SES_FUNCTION` | `getaudits-dev-notifications-ses` | Terraform output, `cd/repo_vars.py` |
| `NOTIFICATIONS_RELAY_FUNCTION` | `getaudits-dev-notifications-relay` | Terraform output, `cd/repo_vars.py` (009 T16) |
| `NOTIFICATIONS_WEBHOOKS_FUNCTION` | `getaudits-dev-notifications-webhooks` | Terraform output, `cd/repo_vars.py` (009 T25, webhook deliveries) |
| `ANALYTICS_ECR_REPOSITORY` | `getaudits-dev-analytics` | Terraform output, `cd/repo_vars.py` |
| `ANALYTICS_API_FUNCTION` | `getaudits-dev-analytics-api` | Terraform output, `cd/repo_vars.py` |
| `ANALYTICS_MIGRATE_FUNCTION` | `getaudits-dev-analytics-migrate` | Terraform output, `cd/repo_vars.py` |
| `ANALYTICS_CONSUMER_FUNCTION` | `getaudits-dev-analytics-consumer` | Terraform output, `cd/repo_vars.py` |
| `ANALYTICS_RELAY_FUNCTION` | `getaudits-dev-analytics-relay` | Terraform output, `cd/repo_vars.py` (009 T16) |
| `ANALYTICS_INTERNAL_FUNCTION` | `getaudits-dev-analytics-internal` | Terraform output, `cd/repo_vars.py` (010 T10: Copilot's read tools) |
| `WORKFLOWS_ECR_REPOSITORY` | `getaudits-dev-workflows` | Terraform output, `cd/repo_vars.py` |
| `WORKFLOWS_API_FUNCTION` | `getaudits-dev-workflows-api` | Terraform output, `cd/repo_vars.py` |
| `WORKFLOWS_MIGRATE_FUNCTION` | `getaudits-dev-workflows-migrate` | Terraform output, `cd/repo_vars.py` |
| `WORKFLOWS_RELAY_FUNCTION` | `getaudits-dev-workflows-relay` | Terraform output, `cd/repo_vars.py` |
| `WORKFLOWS_CONSUMER_FUNCTION` | `getaudits-dev-workflows-consumer` | Terraform output, `cd/repo_vars.py` |
| `WORKFLOWS_SWEEPER_FUNCTION` | `getaudits-dev-workflows-sweeper` | Terraform output, `cd/repo_vars.py` |
| `MEDIA_ECR_REPOSITORY` | `getaudits-dev-media` | Terraform output, `cd/repo_vars.py` |
| `MEDIA_API_FUNCTION` | `getaudits-dev-media-api` | Terraform output, `cd/repo_vars.py` |
| `MEDIA_MIGRATE_FUNCTION` | `getaudits-dev-media-migrate` | Terraform output, `cd/repo_vars.py` |
| `MEDIA_RELAY_FUNCTION` | `getaudits-dev-media-relay` | Terraform output, `cd/repo_vars.py` |
| `MEDIA_CONSUMER_FUNCTION` | `getaudits-dev-media-consumer` | Terraform output, `cd/repo_vars.py` |
| `COPILOT_ECR_REPOSITORY` | `getaudits-dev-copilot` | Terraform output, `cd/repo_vars.py` |
| `COPILOT_API_FUNCTION` | `getaudits-dev-copilot-api` | Terraform output, `cd/repo_vars.py` |
| `COPILOT_MIGRATE_FUNCTION` | `getaudits-dev-copilot-migrate` | Terraform output, `cd/repo_vars.py` |
| `COPILOT_RELAY_FUNCTION` | `getaudits-dev-copilot-relay` | Terraform output, `cd/repo_vars.py` |
| `COPILOT_SWEEPER_FUNCTION` | `getaudits-dev-copilot-sweeper` | Terraform output, `cd/repo_vars.py` |
| `JOINING_ECR_REPOSITORY` | `getaudits-dev-joining` | Terraform output, `cd/repo_vars.py` |
| `JOINING_API_FUNCTION` | `getaudits-dev-joining-api` | Terraform output, `cd/repo_vars.py` |
| `JOINING_MIGRATE_FUNCTION` | `getaudits-dev-joining-migrate` | Terraform output, `cd/repo_vars.py` |
| `JOINING_RELAY_FUNCTION` | `getaudits-dev-joining-relay` | Terraform output, `cd/repo_vars.py` |
| `JOINING_SWEEPER_FUNCTION` | `getaudits-dev-joining-sweeper` | Terraform output, `cd/repo_vars.py` |
| `PLATFORM_PUBLIC_FUNCTION` | `getaudits-dev-platform-public` | Terraform output `functions`, `cd/repo_vars.py` (feature 011) |
| `PLATFORM_AUTHORIZER_FUNCTION` | `getaudits-dev-platform-authorizer` | Terraform output `functions`, `cd/repo_vars.py` (feature 011) |
| `AUDITS_PUBLIC_FUNCTION` | `getaudits-dev-audits-public` | Terraform output `functions`, `cd/repo_vars.py` (feature 011) |
| `ACTIONS_PUBLIC_FUNCTION` | `getaudits-dev-actions-public` | Terraform output `functions`, `cd/repo_vars.py` (feature 011) |
| `SCHEDULES_PUBLIC_FUNCTION` | `getaudits-dev-schedules-public` | Terraform output `functions`, `cd/repo_vars.py` (feature 011) |
| `ANALYTICS_PUBLIC_FUNCTION` | `getaudits-dev-analytics-public` | Terraform output `functions`, `cd/repo_vars.py` (feature 011) |
| `REVIEW_BOT` | `on` to start the review bot (optional; it spends Actions minutes on every pull request) | your decision, with the secret `ANTHROPIC_API_KEY` or `CLAUDE_CODE_OAUTH_TOKEN` |

Once `AWS_DEPLOY_ROLE_ARN` is set, a push to `main` also runs the checks the deploys depend on in `ci.yml`; before that, a push to `main` runs nothing (the pull request already ran every check).

## 3. First deploy, in order

The dev stage is Terraform in `deploy/terraform/dev` (ADR-006, feature 013): one file per area and the shared module `deploy/terraform/modules/service` for every service. `cd/tf-dev.sh` runs it with your local AWS profile: it exports short-lived credentials, stops unless they belong to the account in `GETAUDITS_DEV_ACCOUNT`, plans into a saved plan, prints how many resources it would create, change and delete, and with `apply` applies that saved plan only when it deletes and replaces nothing. A plan that deletes is for you to read and apply by hand. The state is in S3 (`getaudits-dev-tfstate-<account>-<region>`, key `dev/terraform.tfstate`, versioned and private, with a lock file per run): the first run creates that bucket and moves a local `terraform.tfstate` into it, keeping the local file as `terraform.tfstate.migrated`, so any machine signed in to the account plans against the same state. Every run takes `-var image_tag=<tag>`, the tag the functions start on; Terraform ignores later image moves, which the pipeline makes. Settings that suit only some stages are variables (`deploy/terraform/dev/variables.tf`): `email_sender`, `support_email`, `ai_region`, `ai_model`, `ai_monthly_tokens`, `sms`, `database_mode` (`instance` by default, one small RDS PostgreSQL instance that works on the AWS free plan; `aurora` for Aurora Serverless v2) and `api_domains`.

Each service's functions need an image in its ECR repository before they can be created, and CloudFront needs each API's domain for its `/api/<service>/*` route while the services need the site's address, so the order is:

1. [ ] Sign in: `aws login --region <region> --profile getaudits-dev` (or `aws sso login`). Set `GETAUDITS_DEV_ACCOUNT=<account id>` in your shell; the scripts never print or store it. `GETAUDITS_DEV_PROFILE` and `GETAUDITS_DEV_REGION` override the profile and region.
2. [ ] Create the ECR repositories only: `bash cd/tf-dev.sh apply -var image_tag=first -target=aws_ecr_repository.service`.
3. [ ] Push the **first images** of all twelve services (platform, forms, schedules, audits, actions, reports, notifications, analytics, workflows, media, copilot, joining): `bash cd/push-images.sh first`. It signs Docker in to ECR in a temporary config, builds each `services/<service>/Dockerfile` without provenance (Lambda refuses image indexes) and pushes it. `DOCKER=<path>` points it at another Docker binary (Rancher Desktop works).
4. [ ] Plan and apply everything: `bash cd/tf-dev.sh plan -var image_tag=first`, read the counts, then `bash cd/tf-dev.sh apply -var image_tag=first`. This makes the network, the database and its secret, Cognito with the sign-in triggers, the web bucket and CloudFront, the events topic with a queue and dead-letter queue (and alarm) for each consuming service, SES, the service buckets and keys, the twelve services (API, migration, internal, relay, consumer and sweeper functions as each needs), and the GitHub OIDC deploy role.
5. [ ] Run every migration once: `aws lambda invoke --function-name getaudits-dev-<service>-migrate --payload '{}' --cli-binary-format raw-in-base64-out out.json` for platform, forms, schedules, audits, actions, reports, notifications, analytics, workflows, media, copilot and joining; each `out.json` must say `"status":"ok"`.
6. [ ] Add the CloudFront API routes: the second apply passes the output `api_domains` back in. `cd/tf-dev.sh` reads that output from the state itself, so a plain `bash cd/tf-dev.sh apply -var image_tag=first` adds the routes.
7. [ ] Set the repository variables (section 2) from the outputs: `terraform -chdir=deploy/terraform/dev output -json | python cd/repo_vars.py > vars.env`, then `gh variable set -f vars.env`, and delete `vars.env` (the role ARN names the account). Then start the full deploy: Actions, CI, Run workflow on `main` with no base. It builds, tests, pushes each image, migrates, moves the functions, publishes the host and every remote (analytics first in `remotes.json`, so the home opens it) and runs the smoke test. Every later merge deploys what it changed.
8. [ ] Create a tenant and its first Owner with the platform migration function (feature 013). It writes the tenant, its defaults, its first company (named after the tenant) and the Owner in one transaction and sends the Owner a Cognito invite with a temporary password; a taken code is refused, and a failed invite keeps nothing, so the call can be repeated:
   `aws lambda invoke --function-name "$PLATFORM_MIGRATE_FUNCTION" --cli-binary-format raw-in-base64-out --payload '{"action":"provision-tenant","name":"<tenant name>","code":"<2 to 20 letters or digits>","owner":{"email":"<owner email>","first_name":"<first>","last_name":"<last>"}}' out.json`
   The Owner signs in on the site's own sign-in page with the emailed temporary password and chooses a new one there, then invites everyone else from Users (step 9). Do not use the demo seed in a shared stage.

9. [ ] **Inviting people (feature 002).** The platform API has `GETAUDITS_IDENTITY=cognito` and `GETAUDITS_USER_POOL_ID`, and may call `AdminCreateUser`, `AdminDisableUser` and `AdminEnableUser` on that user pool only. After the first Owner exists (step 8), invite the rest from Configuration, Users: Cognito creates each person with `custom:tenant_id` set and sends the invite email. Archiving a person disables them in Cognito; restoring enables them.
   - [ ] Invite a test address you can read and confirm the invite email arrives, the temporary password works, and the first sign-in asks for a new password.
   - [ ] Cognito's built-in email has a low daily sending limit (check the current quota in the AWS documentation). Before inviting many people, connect the user pool to Amazon SES in the same region; this is a separate decision for you.
   - [ ] Licence seats: a tier with no limit is not limited. To set one, run `uv run python -m getaudits_platform.support seats --tenant <tenant id> --tier FULL --seats <n>` with `GETAUDITS_SUPPORT_DATABASE_URL` set to the database owner url (the secret in the output `database_secret_arn`), from a machine that can reach the database inside the VPC. To move the Owner, use `support transfer-owner --tenant <tenant id> --to <email>`.

10. [ ] **Sign-in methods and mobile codes (feature 009).** The user pool runs the sign-in triggers (`lambdas/sign_in`: pre authentication, define, create and verify auth challenge); they invoke the platform internal function, which an EventBridge rule keeps warm every 5 minutes because Cognito gives a trigger 5 seconds. The site's own sign-in page sends the password to the platform, which checks it with Cognito (`ADMIN_USER_PASSWORD_AUTH`); the browser never signs in to Cognito directly. The web client also allows the custom auth flow (code sign-in), with callback `https://<site>/auth/callback` and sign-out `https://<site>/login`. Mobile codes are off until you do all of these:
   - [ ] In Amazon SNS for the region, move the account out of the SMS sandbox and raise the monthly SMS spend limit (both are AWS support requests; check current limits and prices in the AWS documentation).
   - [ ] For numbers in India, register with a DLT operator: the sender id (header), the principal entity id, and one content template whose text matches what the platform sends exactly: `{#var#} is your GetAudits sign-in code. It expires in 5 minutes.` (sign-in, `routes/sign_in.py`) and `{#var#} is your GetAudits code to verify this mobile number. It expires in 5 minutes.` (verify, `routes/my_sign_in.py`). Register a template for each; DLT gives each its own template id.
   - [ ] Apply with `-var 'sms={enabled=true,sender_id="<header>",entity_id="<entity id>",template_id="<sign-in template id>",verify_template_id="<verify template id>"}'`. This sets `GETAUDITS_SMS=sns` and lets the platform API publish SMS. Without it the Governance page shows mobile sign-in as not available.
11. [ ] **Billing (features 009 and 022).** The plans and prices are in `services/platform/src/getaudits_platform/plans.json`. With test keys from the Razorpay dashboard (Account and settings, API keys) in `RAZORPAY_KEY_ID` and `RAZORPAY_KEY_SECRET`, run `uv run python tools/razorpay_setup.py --stage <stage> --secret-out <a file outside the repository>`. It makes each plan in Razorpay once, saves the plan ids in `plans.json` (commit it: the next deploy uses them) and writes the secret file. Store that file as the Secrets Manager secret `getaudits-<stage>-razorpay` (the platform may read only that name), then delete the file. In the Razorpay dashboard, add the webhook `https://<site>/api/platform/billing/webhook` with the file's `webhookSecret` and the `subscription.*` events. Restart the platform API function (or deploy) so it reads the secret. Without the secret or the ids, Billing shows the plans and prices and says checkout is not set up. A `plans` list in the secret (the shape of `getaudits_platform.billing.Plan`) wins over `plans.json`; leave it out unless a stage needs its own plans. To give a tenant a plan by hand (for example an invoice paid outside Razorpay), run `uv run python -m getaudits_platform.support plan-set --tenant <tenant id> --plan <code> --expires <YYYY-MM-DD>` the same way as the seats command.
12. [ ] **Public API (feature 011).** `deploy/terraform/dev/public_api.tf` (013 T6): a regional REST API whose `/v1` routes call each service's public function (`getaudits-dev-<service>-public` for platform, audits, actions, schedules and analytics), a TOKEN authorizer (`getaudits-dev-platform-authorizer`, result caching off so a revoked key is refused at once), gateway responses in the GetAudits error shape, the usage plan `getaudits-<stage>-public` (10 a second, burst 20, 100,000 a day), access logs and alarms. The output `public_api_url` is the address to give customers, with `/v1/openapi.json`. The platform finds the usage plan by its name and adds each new key; before the API exists, New API key answers 503 `gateway_unavailable`. `cd/repo_vars.py` sets the `*_PUBLIC_FUNCTION` and `PLATFORM_AUTHORIZER_FUNCTION` variables, so each platform, audits, actions, schedules and analytics deploy moves these functions to the new image. API Gateway writes its logs through one role per account and region; the Terraform sets it (`aws_api_gateway_account`), as the account had none. Any change to a route, method or the authorizer replaces the API's deployment (the published snapshot of its routes, no data), so `cd/tf-dev.sh` refuses that plan: read it and apply it yourself (`terraform -chdir=deploy/terraform/dev apply tfplan` with the dev credentials).

Copilot (feature 010): `-var ai_region=<region>` sets where the model runs (the region chosen in feature 010 research R3; without it the model runs in the stage's region), `-var ai_model=<model id>` the model and `-var ai_monthly_tokens=<tokens>` the allowance per organisation and month.

## 4. Checks that need a real account

- [ ] **Cognito and `tenant_id`.** Sign in and confirm the access token carries `tenant_id` (pre token trigger, event version 2). Access token customisation needs the Essentials plan, which `identity.tf` selects. Checked on dev on 22-12-2026: the Owner's token carried it and `/me` answered with the tenant. If the claim is missing, the fallback in the plan is the ID token.
- [ ] **CloudFront caching.** `/remotes.json` is fetched fresh after a release (cache policy with minimum and default TTL 0); `/remotes/<name>/<version>/` files cache long; an app route such as `/configuration/locations` returns the page shell, and a missing remote file returns 404.
- [ ] **Database connections.** With `database_mode = instance` there is no RDS Proxy: each function opens its own connection. Use the app for a few minutes, then check the instance's CloudWatch metric `DatabaseConnections` against the instance class's connection limit. With `aurora`, check `DatabaseConnectionsCurrentlySessionPinned` stays at 0 (plan R3).
- [ ] **Access grants (feature 003).** Sign in, open Forms, and confirm the forms calls succeed: the host asks the platform for a grant (`GET /api/platform/me/access-grant`), the platform signs it with the KMS key, and the forms service checks it against `/api/platform/access-keys.json`. A user without checklist access gets 403 from the forms API. Signing happens once per user and service every 5 minutes; note the grant request time (003 plan R3).
- [ ] **Daily schedule extension (feature 004).** Invoke `getaudits-dev-schedules-extend` once by hand (`aws lambda invoke --function-name getaudits-dev-schedules-extend --payload '{}' --cli-binary-format raw-in-base64-out out.json`); `out.json` must say `"status":"ok"` with the number of tenants and schedules extended. Next morning, confirm the 02:00 UTC rule ran it (the function's log group `/aws/lambda/getaudits-dev-schedules-extend`) and that the alarms `ExtendErrors` and `ExtendFailures` stayed OK.
- [ ] **Events between services (feature 005).** Publish a checklist in Forms; within about a minute it is startable in Audits (forms relay, topic, audits queue, audits consumer). Start an audit from a schedule occurrence; within about a minute the occurrence shows the audit (audits relay, schedules consumer). Both dead-letter queues stay empty and the alarms `<Service>DeadLetterAlarm`, `RelayErrors` and `ConsumerErrors` stay OK.
- [ ] **Attachments (feature 005).** On a phone, take a photo on a question and confirm it uploads (the browser posts straight to the attachments bucket; a CORS error in the browser console means the bucket's allowed origin does not match the site address), shows as a thumbnail, and opens larger. Remove it and confirm the object is tagged `state=removed`.
- [ ] **Actions, reports and notifications (feature 006).** Submit an audit with a failed answer and confirm an action is raised (audits relay, actions consumer, platform internal function). Upload evidence on the action (evidence bucket CORS, as for attachments). Open the audit's report and download the PDF (reports consumer, audits internal function, reports bucket); the 7-day link opens without signing in. Assign an action to a third-party email you can read and confirm the code email arrives (SES sender, configuration set). Mark a notification read and confirm the host's count drops.
- [ ] **Email events (feature 006).** Send to the SES mailbox simulator's bounce address (see the SES documentation) and confirm the delivery shows `bounced` in Notifications, Delivery log, and the address is skipped for 30 days. The dead-letter alarm `SesEventsDeadLetterAlarm` and the alarms `SesErrors`, `SweeperErrors` and `RemindersErrors` stay OK.
- [ ] **Template requests (feature 008).** As a new tenant's owner, sign in and confirm get started opens once. Send Build it for me with a small PDF (the browser posts straight to the requests bucket; a CORS error means the bucket's allowed origin is not the site's address) and confirm the support address gets one email with the tenant id and reference. Run the support command through the forms migration function: `aws lambda invoke --function-name getaudits-dev-forms-migrate --payload '{"op":"support","command":"show","tenant":"<tenant id>","ref":"REQ-000001"}' --cli-binary-format raw-in-base64-out out.json`; fetch the file with `aws s3 cp s3://<RequestsBucketName>/<storage_key> .`; then set a status (`"command":"set-status","status":"done","reply":"<text>"`) and confirm the requester's email and My requests show it.
- [ ] **Analytics backfill (feature 007).** After the first analytics deploy, load each existing tenant's audits and actions once. Invoke the migration function with `{"op": "backfill", "tenant_id": "<tenant id>", "next": null}` (`aws lambda invoke --function-name getaudits-dev-analytics-migrate --payload '<event>' --cli-binary-format raw-in-base64-out out.json`). Each call runs for at most 4 minutes; while `out.json` has a `next` cursor, invoke again with that cursor as `next`. It is safe to run again at any time (AC-007-10). Then open Analytics and confirm the home figures match the audits list for the same period. The analytics service cannot list tenants, so run it once per tenant id.
- [ ] **Public API keys (feature 011).** In Configuration, API keys, make a key with Write locations and copy it. `curl -H "Authorization: Bearer <key>" <public_api_url>v1/locations` answers 200; `<public_api_url>v1/actions` answers 403; without the header, 401 `missing_key`. `curl <public_api_url>v1/openapi.json` answers without a key. Send about 30 requests at once and confirm some answer 429 with `Retry-After` (limits are best effort; note what you see). Rotate the key: both secrets work, and the old one answers 401 `invalid_key` after 24 hours. Revoke it: the next request answers 401 `key_revoked`. In API Gateway, the key shows in the usage plan `getaudits-<stage>-public`, and is disabled after revoke. The alarms on 5XX errors and throttles stay OK.
- [ ] **Sign-in with a mobile code (feature 009).** Turn on mobile sign-in in Configuration, Governance; verify your number in Account; sign out; open `https://<site>/login/<tenant code>`, ask for a code and sign in with it. Then confirm: the session keeps working past the access token's lifetime (code sign-in tokens refresh through the token endpoint; this was not verified), after five wrong answers the code stops working and a new one is needed, and the sign-in takes under about 5 seconds after a quiet period (the triggers have a 5 second limit and call the platform internal function, which may cold start inside the VPC; Cognito retries a trigger that times out). People who forget their password use the link on the sign-in page (feature 034), which restarts the password expiry clock and ends their sessions.
- [ ] **Billing (feature 009).** With Razorpay test keys, buy a plan from Configuration, Billing; confirm the webhook arrives (the platform log shows it, and Billing shows the new expiry and seats). Send the same webhook again from the dashboard and confirm nothing changes twice.
- [ ] **Copilot on Amazon Bedrock (feature 010).** Before AI is turned on for anyone: (1) in the Amazon Bedrock console of the region in `ai_region` (eu-west-1 by plan A2), confirm the account may use the Claude model named in `ai_model` (`anthropic.claude-opus-5-5` by default), requesting access there if the console asks for it (the console steps were not verified in research; follow what it shows); (2) look at the copilot API role: its `bedrock-mantle:CreateInference` statement is scoped to the service, region and account (resource `*`), not to one model, because research R3 could not confirm the model ARN format; if the AWS Service Authorization Reference now gives that format, narrow the statement to the model in `ai_model` (a Terraform change with its own task), and check that the deny on `bedrock-mantle:CallWithBearerToken` is there; (3) decide each organisation's monthly allowance and set `-var ai_monthly_tokens=<tokens>` if 2,000,000 does not suit (tokens are counted per organisation and calendar month, input and output together). Then, as an administrator, open Copilot, read the notice and turn AI on; ask Copilot "Which locations scored lowest this month?" and confirm the answer streams in as it is written (the function URL streams; a reply that arrives all at once means the CloudFront origin or `AWS_LWA_INVOKE_MODE` is wrong), that its figures link to Analytics, and that the log line `model reply` in `/aws/lambda/getaudits-<stage>-copilot-api` shows an `inference_geo` that matches the geography of the chosen region (the field names a geography, for example `eu`, not a single region, so it cannot confirm eu-west-1 itself; the Regional endpoint in `ai_region` is what keeps inference there, plan A2). Use Create with AI once and Convert document with a two page PDF; open the management view's AI insights tab. AI settings shows the month's usage going up. Note what each costs from the Bedrock usage in Cost Explorer: costs were not verified.
- [ ] **Migration on deploy.** Approve a platform deploy and confirm the job stops, and the API keeps its image, when the migration answers anything but ok.
- [ ] **Rollback.** `manifest.mjs rollback configuration --store s3://<web bucket>`, invalidate `/remotes.json`, reload: the earlier version loads and the host files are unchanged.
- [ ] **Size on a real phone.** The budgets (host 180 KB, remote 50 KB, first page load 220 KB, compressed) are checked in CI; load the site on a mid-range phone over a field-grade connection and note the time to the first screen (plan, Field first).
- [ ] **Costs.** Sizes in the Terraform (one `db.t4g.micro` instance, or Aurora 0.5 to 2 ACU; one NAT gateway; Lambda memory) are plan choices; costs were not verified. The keep-warm rule invokes the platform internal function about 8,600 times a month.

### The front door secret (feature 026)

CloudFront sends each API a secret header, and the APIs refuse calls without it. A new stage needs two applies: `bash cd/tf-dev.sh apply -var image_tag=<tag> -var edge_guard=false`, wait for CloudFront to finish, then the same without `edge_guard`. If the site answers "not from site" everywhere, apply with `edge_guard=false` and look at the header before switching it on again.

### GetAudits' own staff (feature 027)

The Staff pages show only to people of one organisation, GetAudits' own. Put its code in the git-ignored `local.auto.tfvars` as `staff_tenant = "<code>"` and apply. Its Owner is then the first product owner and adds the others under Staff, Team. Empty the value and apply to switch the pages off.

Staff sign in at `https://<site>/staff/sign-in` (feature 033). Every member of staff needs a second step: someone without one is asked to set it up before any staff page opens. A staff session ends after 30 minutes without activity and after 12 hours at most. Staff invite customers and colleagues under Staff, Invitations. A colleague invited as product owner is sent the link only after a second product owner agrees, when there is more than one.

### Adding the joining service to a running stage (feature 033)

Do these before the release that brings it is merged, or its deploy jobs have nothing to deploy to:

1. `bash cd/tf-dev.sh apply -var image_tag=<running tag> -target='aws_ecr_repository.service["joining"]'`, then `bash cd/push-images.sh <running tag> joining`.
2. `bash cd/tf-dev.sh plan -var image_tag=<running tag>`, read it, then `apply`. Run the same apply once more: it adds the site's `/api/joining/*` route, which needs the address the first one made.
3. Set the new `JOINING_*` repository variables with `cd/repo_vars.py` (section 3, step 7).

### A lost phone and the second step (feature 031)

A person with a second step who loses their phone asks an administrator: Setup, Users, Reset second step. Only an Owner can reset an Owner. Advise every organisation to have a second person who can help.

When an organisation's only Owner loses their phone, nobody inside it can reset them. GetAudits support does it:

1. Check who is asking, away from the request itself: call the telephone number already on the account, and have a second member of staff confirm it. An email alone is not enough, because the request may come from someone who has taken over the mailbox. Write down who checked and how.
2. Prove the AWS account (`aws sts get-caller-identity`), then turn the step off: `aws cognito-idp admin-set-user-mfa-preference --user-pool-id <pool> --username <email> --software-token-mfa-settings Enabled=false,PreferredMfa=false`. Then remove the lost phone's key: `aws cognito-idp admin-delete-software-token --user-pool-id <pool> --username <email>`; an answer that nothing was found is fine. AWS CLI 2.32.2 does not have this command yet, so update the CLI if it is refused. The old key is not asked for once the step is off, and setting up again replaces it.
3. Invoke `getaudits-<stage>-platform-migrate` with `{"action": "reset-second-step", "tenant": "<code>", "email": "<email>", "by": "<who checked>"}` (`aws lambda invoke`, as in section 4) and confirm the answer says `ok`. It clears GetAudits' own record, ends the Owner's sessions and writes the activity log.
4. Ask the Owner to sign in and set the second step up again in My account.

On a new stage, first apply the Terraform that turns the pool's second step to optional; until then Set up answers that it is not available.

### A forgotten password (feature 034)

A person asks for a link on the sign-in page (Forgot your password?). It works once, for one hour, and they can have 3 an hour. When someone says no email came:

1. Ask them to look in their junk folder and to check the address. The page gives the same answer for an address with no account, so a typing mistake looks like a lost email.
2. Check that the person is in Users and is not archived. An archived person gets no email.
3. Look in the platform function's log for `a password_reset email was not sent` or `a password link was not made`. Neither line holds the address.

Never send or set a password for someone. Choosing a password by link does not remove a second step (see above). To check a stage: ask for a link for a test person, set a password, confirm the "password was changed" email arrives, that the link then says it no longer works, and that another browser signed in as them is signed out.

## 5. Rolling back

- Run the **Rollback** workflow (Actions, Rollback, Run workflow): pick the target (`<module>-service` or `<module>-remote`) and the version to return to, for example `0.1.0`, or leave the version empty for the one before the current. `python3 tools/module_versions.py` lists each module's version and whether it is published; the tags (`forms-service/v0.1.0`) show which commit each version came from. The workflow runs `cd/rollback-version.sh`, then `cd/smoke.sh`.
- A service: a version ECR no longer holds is copied from `ghcr.io/getaudits/<module>-service:<version>` first; then `cd/rollback.sh` moves every function that runs the service's image (the public API ones included, the migration function left alone) to that version. By hand it is `bash cd/rollback-version.sh service <module> <version>` with your AWS profile and `REPOSITORY` and `REGISTRY` set.
- A remote: a version folder missing from the bucket is unpacked from `@getaudits/remote-<module>@<version>` first; then `remotes.json` points at it (section "Release and rollback of a remote" in the README). Migrations are not rolled back; a migration that must be undone needs a new migration.
- After every set of deploys on `main`, the `smoke` job in `ci.yml` checks the site, `remotes.json` and each service's health route through CloudFront (`cd/smoke.sh`, needs the `SITE_URL` variable).
- The host: run CI on `main` by hand (Actions, CI, Run workflow) from the previous commit's branch or revert the change; the host deploy publishes that build.
