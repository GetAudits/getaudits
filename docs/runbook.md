# Runbook: first deploy and AWS-only checks

For the product owner. Feature 001 was built and tested without AWS: templates were checked with `cdk synth` and assertion tests, the deploy jobs were checked as text, and the manifest tool's S3 path was tested with a stand-in client. **The steps below have not been run against AWS.** Expect to correct names, limits and permissions on the first real run, and record what changed in `specs/features/001-foundation/tasks.md`.

Commands that change AWS (`cdk bootstrap`, `cdk deploy`, `aws ... put`, and the like) are for you to run; the repository's guard hook blocks them for Claude.

## 1. Decide

- [ ] **Region.** One AWS region for both stages. It is passed as context (`-c region=<region>`) and set as the repository variable `AWS_REGION`; no code holds a region name (plan A5).
- [ ] **Domain.** The site starts on the CloudFront domain (`https://<id>.cloudfront.net`). A custom domain needs a certificate in `us-east-1` for CloudFront and a change to the base stack; not built yet.
- [ ] **AWS account and role.** An account per stage, or one account for both. A deploy role that GitHub Actions can assume through OIDC (an IAM OIDC identity provider for `token.actions.githubusercontent.com`, trust limited to this repository and the `dev` environment). Its ARN goes in `AWS_DEPLOY_ROLE_ARN`. It needs: S3 write on the web bucket, CloudFront invalidation on the distribution, ECR push on each service's repository, and Lambda update on each service's functions plus invoke on each migration function. Nothing else.
- [ ] **Hosted UI domain.** The Cognito hosted UI domain uses the prefix `getaudits-<stage>`. If it is taken in your region, change `domain_prefix` in `infra/stacks/base.py`.
- [ ] **Support address (feature 008).** Where new template requests and Build it for me files are announced, passed as `-c support_email=<address>` to every `cdk` command. Without it requests are still saved and shown on My requests, and no email is sent.
- [ ] **Email sender (feature 006).** An address in a domain you control, passed as `-c email_sender=<address>` to every `cdk` command. Without it the email stack has no identity and the services run with email not configured (in-app notices still work; the delivery log records email as not sent). Decide whether to leave the SES sandbox (an AWS support request); until then SES only delivers to verified addresses.
- [ ] **Pending decisions in the plan.** A25: add `pyyaml` so the workflow tests parse YAML (now they read it as text). A28: database passwords reach the functions as CloudFormation secret references in their environment (no AWS SDK needed, but readable by anyone allowed to read the function configuration, and a rotated password needs a stack deploy), or a run-time read with `boto3`.

## 2. GitHub settings

- [ ] **The GitHub environment `dev`**, with **required reviewers** (you). Every deploy job waits there for approval. GitHub created `dev` automatically on the first run, **without** reviewers, so add them before anything else. Deploy jobs are skipped until `AWS_DEPLOY_ROLE_ARN` is set, so set that variable last.
- [ ] **Repository variables** (Settings, Secrets and variables, Actions, Variables). No secrets are needed; AWS access comes from the OIDC role.

| Variable | Value | Where it comes from |
|---|---|---|
| `AWS_REGION` | the region chosen above | your decision |
| `AWS_DEPLOY_ROLE_ARN` | the deploy role's ARN | IAM |
| `WEB_BUCKET` | web bucket name | base stack output `WebBucketName` |
| `CLOUDFRONT_DISTRIBUTION_ID` | distribution id | base stack output `DistributionId` |
| `SITE_URL` | `https://<distribution domain>` without a trailing slash | base stack output `SiteUrl` |
| `PLATFORM_ECR_REPOSITORY` | `getaudits-dev-platform` | base stack output `ImageRepository` |
| `PLATFORM_API_FUNCTION` | `getaudits-dev-platform-api` | platform stack output `ApiFunctionName` |
| `PLATFORM_MIGRATE_FUNCTION` | `getaudits-dev-platform-migrate` | platform stack output `MigrateFunctionName` |
| `FORMS_ECR_REPOSITORY` | `getaudits-dev-forms` | base stack output `FormsImageRepository` |
| `FORMS_API_FUNCTION` | `getaudits-dev-forms-api` | forms stack output `ApiFunctionName` |
| `FORMS_MIGRATE_FUNCTION` | `getaudits-dev-forms-migrate` | forms stack output `MigrateFunctionName` |
| `FORMS_RELAY_FUNCTION` | `getaudits-dev-forms-relay` | forms stack output `RelayFunctionName` |
| `SCHEDULES_ECR_REPOSITORY` | `getaudits-dev-schedules` | base stack output `SchedulesImageRepository` |
| `SCHEDULES_API_FUNCTION` | `getaudits-dev-schedules-api` | schedules stack output `ApiFunctionName` |
| `SCHEDULES_MIGRATE_FUNCTION` | `getaudits-dev-schedules-migrate` | schedules stack output `MigrateFunctionName` |
| `SCHEDULES_EXTEND_FUNCTION` | `getaudits-dev-schedules-extend` | schedules stack output `ExtendFunctionName` |
| `SCHEDULES_RELAY_FUNCTION` | `getaudits-dev-schedules-relay` | schedules stack output `RelayFunctionName` |
| `SCHEDULES_CONSUMER_FUNCTION` | `getaudits-dev-schedules-consumer` | schedules stack output `ConsumerFunctionName` |
| `AUDITS_ECR_REPOSITORY` | `getaudits-dev-audits` | base stack output `AuditsImageRepository` |
| `AUDITS_API_FUNCTION` | `getaudits-dev-audits-api` | audits stack output `ApiFunctionName` |
| `AUDITS_MIGRATE_FUNCTION` | `getaudits-dev-audits-migrate` | audits stack output `MigrateFunctionName` |
| `AUDITS_RELAY_FUNCTION` | `getaudits-dev-audits-relay` | audits stack output `RelayFunctionName` |
| `AUDITS_CONSUMER_FUNCTION` | `getaudits-dev-audits-consumer` | audits stack output `ConsumerFunctionName` |
| `PLATFORM_INTERNAL_FUNCTION` | `getaudits-dev-platform-internal` | platform stack output `InternalFunctionName` (feature 006) |
| `AUDITS_INTERNAL_FUNCTION` | `getaudits-dev-audits-internal` | audits stack output `InternalFunctionName` (feature 006) |
| `ACTIONS_ECR_REPOSITORY` | `getaudits-dev-actions` | base stack output `ActionsImageRepository` |
| `ACTIONS_API_FUNCTION` | `getaudits-dev-actions-api` | actions stack output `ApiFunctionName` |
| `ACTIONS_MIGRATE_FUNCTION` | `getaudits-dev-actions-migrate` | actions stack output `MigrateFunctionName` |
| `ACTIONS_RELAY_FUNCTION` | `getaudits-dev-actions-relay` | actions stack output `RelayFunctionName` |
| `ACTIONS_CONSUMER_FUNCTION` | `getaudits-dev-actions-consumer` | actions stack output `ConsumerFunctionName` |
| `ACTIONS_REMINDERS_FUNCTION` | `getaudits-dev-actions-reminders` | actions stack output `RemindersFunctionName` |
| `REPORTS_ECR_REPOSITORY` | `getaudits-dev-reports` | base stack output `ReportsImageRepository` |
| `REPORTS_API_FUNCTION` | `getaudits-dev-reports-api` | reports stack output `ApiFunctionName` |
| `REPORTS_MIGRATE_FUNCTION` | `getaudits-dev-reports-migrate` | reports stack output `MigrateFunctionName` |
| `REPORTS_RELAY_FUNCTION` | `getaudits-dev-reports-relay` | reports stack output `RelayFunctionName` |
| `REPORTS_CONSUMER_FUNCTION` | `getaudits-dev-reports-consumer` | reports stack output `ConsumerFunctionName` |
| `NOTIFICATIONS_ECR_REPOSITORY` | `getaudits-dev-notifications` | base stack output `NotificationsImageRepository` |
| `NOTIFICATIONS_API_FUNCTION` | `getaudits-dev-notifications-api` | notifications stack output `ApiFunctionName` |
| `NOTIFICATIONS_MIGRATE_FUNCTION` | `getaudits-dev-notifications-migrate` | notifications stack output `MigrateFunctionName` |
| `NOTIFICATIONS_CONSUMER_FUNCTION` | `getaudits-dev-notifications-consumer` | notifications stack output `ConsumerFunctionName` |
| `NOTIFICATIONS_SWEEPER_FUNCTION` | `getaudits-dev-notifications-sweeper` | notifications stack output `SweeperFunctionName` |
| `NOTIFICATIONS_SES_FUNCTION` | `getaudits-dev-notifications-ses` | notifications stack output `SesFunctionName` |
| `ANALYTICS_ECR_REPOSITORY` | `getaudits-dev-analytics` | base stack output `AnalyticsImageRepository` |
| `ANALYTICS_API_FUNCTION` | `getaudits-dev-analytics-api` | analytics stack output `ApiFunctionName` |
| `ANALYTICS_MIGRATE_FUNCTION` | `getaudits-dev-analytics-migrate` | analytics stack output `MigrateFunctionName` |
| `ANALYTICS_CONSUMER_FUNCTION` | `getaudits-dev-analytics-consumer` | analytics stack output `ConsumerFunctionName` |
| `PLATFORM_PUBLIC_FUNCTION` | `getaudits-dev-public-platform-public` | public-api stack output `PlatformPublicFunctionName` (feature 011; leave unset until that stack exists) |
| `PLATFORM_AUTHORIZER_FUNCTION` | `getaudits-dev-public-authorizer` | public-api stack output `AuthorizerFunctionName` (feature 011; leave unset until that stack exists) |
| `AUDITS_PUBLIC_FUNCTION` | `getaudits-dev-public-audits-public` | public-api stack output `AuditsPublicFunctionName` (feature 011; leave unset until that stack exists) |
| `ACTIONS_PUBLIC_FUNCTION` | `getaudits-dev-public-actions-public` | public-api stack output `ActionsPublicFunctionName` (feature 011; leave unset until that stack exists) |
| `SCHEDULES_PUBLIC_FUNCTION` | `getaudits-dev-public-schedules-public` | public-api stack output `SchedulesPublicFunctionName` (feature 011; leave unset until that stack exists) |
| `ANALYTICS_PUBLIC_FUNCTION` | `getaudits-dev-public-analytics-public` | public-api stack output `AnalyticsPublicFunctionName` (feature 011; leave unset until that stack exists) |
| `REVIEW_BOT` | `on` to start the review bot (optional; it spends Actions minutes on every pull request) | your decision, with the secret `ANTHROPIC_API_KEY` or `CLAUDE_CODE_OAUTH_TOKEN` |

Once `AWS_DEPLOY_ROLE_ARN` is set, a push to `main` also runs the checks the deploys depend on in `ci.yml`; before that, a push to `main` runs nothing (the pull request already ran every check).

## 3. First deploy, in order

Each service's functions need an image in its repository before they can be created (the repositories are in the base stack for that reason), the forms, schedules and audits stacks need the platform API (they verify the platform's access grants) and the events stack (their relays publish to its topic; schedules and audits read their queues), and the base stack needs each API's domain for its `/api/platform/*`, `/api/forms/*`, `/api/schedules/*`, `/api/audits/*`, `/api/actions/*`, `/api/reports/*`, `/api/notifications/*` and `/api/analytics/*` routes. Every `cdk` command takes the eight image tags (`-c platform_image_tag=<tag> -c forms_image_tag=<tag> -c schedules_image_tag=<tag> -c audits_image_tag=<tag> -c actions_image_tag=<tag> -c reports_image_tag=<tag> -c notifications_image_tag=<tag> -c analytics_image_tag=<tag>`) and, once decided, `-c email_sender=<address>`. The actions, reports and notifications stacks also need the email stack, and reports needs the audits stack (it invokes the audits internal function). So the order is:

1. [ ] `cdk bootstrap` the account and region (once per account and region).
2. [ ] Deploy **`getaudits-<stage>-base`**: `cd infra && npx --yes aws-cdk@2.1151.0 deploy getaudits-dev-base -c stage=dev -c region=<region> -c platform_image_tag=first -c forms_image_tag=first -c schedules_image_tag=first -c audits_image_tag=first -c actions_image_tag=first -c reports_image_tag=first -c notifications_image_tag=first -c analytics_image_tag=first` (every `cdk` command needs all eight tags). Termination protection is on. Note the outputs, including `ImageRepository`, `FormsImageRepository`, `SchedulesImageRepository` and `AuditsImageRepository`.
3. [ ] Push the **first image** to that repository: `aws ecr get-login-password | docker login --username AWS --password-stdin <registry>`, then `docker build -f services/platform/Dockerfile -t <registry>/getaudits-dev-platform:first .` and `docker push <registry>/getaudits-dev-platform:first`. Do the same for the forms and schedules images: `docker build -f services/forms/Dockerfile -t <registry>/getaudits-dev-forms:first .` `docker build -f services/schedules/Dockerfile -t <registry>/getaudits-dev-schedules:first .` and `docker build -f services/audits/Dockerfile -t <registry>/getaudits-dev-audits:first .`, and push all three.
4. [ ] Deploy **`getaudits-<stage>-platform`**. Note the outputs `ApiDomain` and `AccessGrantKeyId` (the KMS key that signs access grants, ES256; it is kept if the stack is deleted).
5. [ ] Invoke the migration function once: `aws lambda invoke --function-name getaudits-dev-platform-migrate --payload '{}' --cli-binary-format raw-in-base64-out out.json`; `out.json` must say `"status":"ok"`.
6. [ ] Deploy **`getaudits-<stage>-events`** (feature 005): the events topic, a queue and dead-letter queue for each consuming service (schedules and audits), and an alarm on each dead-letter queue. It holds no data of its own beyond messages in flight.
   - [ ] Deploy **`getaudits-<stage>-email`** (feature 006): the SES configuration set and the topic its events go to, and, with `email_sender`, the email identity. SES mails a confirmation link to the sender address; open it before any email can be sent. Deploy it before forms, actions, reports and notifications: they send email from it.
   - [ ] Deploy **`getaudits-<stage>-forms`** (feature 003; feature 008 adds `-c support_email=<address>`). Note its `ApiDomain` and `RequestsBucketName`. Invoke its migration function the same way (`getaudits-dev-forms-migrate`); `out.json` must say `"status":"ok"`. Since feature 008 the stack creates the private template requests bucket (browser uploads allowed only from the site's own address), gives the API and migration function the sender and the support address, and lets the API invoke the platform internal function (it marks get started done).
   - [ ] Deploy **`getaudits-<stage>-schedules`** (feature 004). Note its `ApiDomain`. Invoke its migration function the same way (`getaudits-dev-schedules-migrate`); `out.json` must say `"status":"ok"`. The stack also creates the daily extension function (`getaudits-dev-schedules-extend`) and its EventBridge rule (02:00 UTC).
   - [ ] Deploy **`getaudits-<stage>-audits`** (feature 005). Note its `ApiDomain` and `AttachmentsBucketName`. Invoke its migration function the same way (`getaudits-dev-audits-migrate`); `out.json` must say `"status":"ok"`. The stack creates the private attachments bucket (browser uploads allowed only from the site's own address; removed files expire 30 days after removal).
   - [ ] Deploy **`getaudits-<stage>-actions`**, **`getaudits-<stage>-reports`** and **`getaudits-<stage>-notifications`** (feature 006), after audits. First push their images (`docker build -f services/<service>/Dockerfile -t <registry>/getaudits-dev-<service>:first .` for actions, reports and notifications, to the base stack outputs `ActionsImageRepository`, `ReportsImageRepository` and `NotificationsImageRepository`). Note each `ApiDomain`, and invoke each migration function the same way (`getaudits-dev-actions-migrate`, `getaudits-dev-reports-migrate`, `getaudits-dev-notifications-migrate`); `out.json` must say `"status":"ok"`. Actions creates the private evidence bucket, the reminders sweeper (every 15 minutes) and the generated third-party code key; reports creates the private reports bucket and the generated report link key; notifications creates the sweeper (every 15 minutes) and the email events function with its queue. The platform and audits stacks gained internal functions (`getaudits-dev-platform-internal`, `getaudits-dev-audits-internal`) that only these services, forms (platform only, feature 008) and analytics may invoke.
   - [ ] Push the **first analytics image** (`docker build -f services/analytics/Dockerfile -t <registry>/getaudits-dev-analytics:first .`, then push it to the base stack output `AnalyticsImageRepository`), then deploy **`getaudits-<stage>-analytics`** (feature 007), after actions, reports and schedules (it invokes the audits, schedules, actions and platform internal functions). Note its `ApiDomain`, and invoke its migration function the same way (`getaudits-dev-analytics-migrate`); `out.json` must say `"status":"ok"`. The stack creates the analytics consumer (`getaudits-dev-analytics-consumer`) reading its queue on the events topic; the schedules and actions stacks gained internal functions (`getaudits-dev-schedules-internal`, `getaudits-dev-actions-internal`) that only analytics may invoke.
   - Forms, schedules and audits each get a relay function (`getaudits-dev-<service>-relay`, run every minute); schedules and audits each get a consumer function (`getaudits-dev-<service>-consumer`) reading their queue.
7. [ ] Deploy **base again** with `-c platform_api_domain=<platform ApiDomain> -c forms_api_domain=<forms ApiDomain> -c schedules_api_domain=<schedules ApiDomain> -c audits_api_domain=<audits ApiDomain> -c actions_api_domain=<actions ApiDomain> -c reports_api_domain=<reports ApiDomain> -c notifications_api_domain=<notifications ApiDomain> -c analytics_api_domain=<analytics ApiDomain>`, which adds the CloudFront routes to the eight APIs.
8. [ ] Set the repository variables (section 2), then merge to `main` (or re-run the workflows) and approve the deploy jobs: host first, then the configuration, forms, schedules, audits, actions, reports, notifications and analytics remotes. Analytics is added first in `remotes.json` (`add-remote --first`), so the host's home opens it. A remote's first deploy adds its entry to `remotes.json` from its `remote.json` (`manifest.mjs add-remote`, a conditional write; it creates `remotes.json` when there is none); later deploys leave the entry and move it with `set-version`.
9. [ ] Create a tenant and the first users: seed the tenant in the database (see `getaudits_platform.seed` for the shape; do not use the demo seed in a shared stage), create each Cognito user with the custom attribute `tenant_id` set to the tenant's id, and add the matching user row with `auth_subject` equal to the Cognito `sub`.

10. [ ] **Inviting people (feature 002).** The platform stack sets `GETAUDITS_IDENTITY=cognito` and `GETAUDITS_USER_POOL_ID`, and lets the API function call `AdminCreateUser`, `AdminDisableUser` and `AdminEnableUser` on that user pool only. After the first admin exists (step 8, with the Owner role), invite the rest from Configuration, Users: Cognito creates each person with `custom:tenant_id` set and sends the invite email. Archiving a person disables them in Cognito; restoring enables them.
   - [ ] Invite a test address you can read and confirm the invite email arrives, the temporary password works, and the first sign-in asks for a new password.
   - [ ] Cognito's built-in email has a low daily sending limit (check the current quota in the AWS documentation). Before inviting many people, connect the user pool to Amazon SES in the same region; this is a separate decision for you.
   - [ ] Licence seats: a tier with no limit is not limited. To set one, run `uv run python -m getaudits_platform.support seats --tenant <tenant id> --tier FULL --seats <n>` with `GETAUDITS_SUPPORT_DATABASE_URL` set to the database owner url (the master secret `DatabaseMasterSecret` in the base stack), from a machine that can reach the database inside the VPC. To move the Owner, use `support transfer-owner --tenant <tenant id> --to <email>`.

Later service stack deploys must pass the tags that are live (`-c platform_image_tag=<tag> -c forms_image_tag=<tag> -c schedules_image_tag=<tag> -c audits_image_tag=<tag> -c actions_image_tag=<tag> -c reports_image_tag=<tag> -c notifications_image_tag=<tag> -c analytics_image_tag=<tag>`), or CloudFormation moves the functions back to the tags in the template; the pipeline moves them to each new image (plan A26).

## 4. Checks that need a real account

- [ ] **Cognito and `tenant_id`.** Sign in through the hosted UI and confirm the access token carries `tenant_id` (pre token trigger, event version 2). Access token customisation needs the Essentials plan, which the base stack selects; tier availability was not verified (plan risk R7). If the claim is missing, the fallback in the plan is the ID token.
- [ ] **CloudFront caching.** `/remotes.json` is fetched fresh after a release (cache policy with minimum and default TTL 0); `/remotes/<name>/<version>/` files cache long; an app route such as `/configuration/locations` returns the page shell, and a missing remote file returns 404.
- [ ] **RDS Proxy pinning.** Use the app for a few minutes, then check the CloudWatch metric `DatabaseConnectionsCurrentlySessionPinned` for the platform, forms, schedules and audits proxies: it should stay at 0. The alarm `PinnedConnections` fires above 0 (plan R3).
- [ ] **Access grants (feature 003).** Sign in, open Forms, and confirm the forms calls succeed: the host asks the platform for a grant (`GET /api/platform/me/access-grant`), the platform signs it with the KMS key, and the forms service checks it against `/api/platform/access-keys.json`. A user without checklist access gets 403 from the forms API. Signing happens once per user and service every 5 minutes; note the grant request time (003 plan R3).
- [ ] **Daily schedule extension (feature 004).** Invoke `getaudits-dev-schedules-extend` once by hand (`aws lambda invoke --function-name getaudits-dev-schedules-extend --payload '{}' --cli-binary-format raw-in-base64-out out.json`); `out.json` must say `"status":"ok"` with the number of tenants and schedules extended. Next morning, confirm the 02:00 UTC rule ran it (the function's log group `/aws/lambda/getaudits-dev-schedules-extend`) and that the alarms `ExtendErrors` and `ExtendFailures` stayed OK.
- [ ] **Events between services (feature 005).** Publish a checklist in Forms; within about a minute it is startable in Audits (forms relay, topic, audits queue, audits consumer). Start an audit from a schedule occurrence; within about a minute the occurrence shows the audit (audits relay, schedules consumer). Both dead-letter queues stay empty and the alarms `<Service>DeadLetterAlarm`, `RelayErrors` and `ConsumerErrors` stay OK.
- [ ] **Attachments (feature 005).** On a phone, take a photo on a question and confirm it uploads (the browser posts straight to the attachments bucket; a CORS error in the browser console means the bucket's allowed origin does not match the site address), shows as a thumbnail, and opens larger. Remove it and confirm the object is tagged `state=removed`.
- [ ] **Actions, reports and notifications (feature 006).** Submit an audit with a failed answer and confirm an action is raised (audits relay, actions consumer, platform internal function). Upload evidence on the action (evidence bucket CORS, as for attachments). Open the audit's report and download the PDF (reports consumer, audits internal function, reports bucket); the 7-day link opens without signing in. Assign an action to a third-party email you can read and confirm the code email arrives (SES sender, configuration set). Mark a notification read and confirm the host's count drops.
- [ ] **Email events (feature 006).** Send to the SES mailbox simulator's bounce address (see the SES documentation) and confirm the delivery shows `bounced` in Notifications, Delivery log, and the address is skipped for 30 days. The dead-letter alarm `SesEventsDeadLetterAlarm` and the alarms `SesErrors`, `SweeperErrors` and `RemindersErrors` stay OK.
- [ ] **Template requests (feature 008).** As a new tenant's owner, sign in and confirm get started opens once. Send Build it for me with a small PDF (the browser posts straight to the requests bucket; a CORS error means the bucket's allowed origin is not the site's address) and confirm the support address gets one email with the tenant id and reference. Run the support command through the forms migration function: `aws lambda invoke --function-name getaudits-dev-forms-migrate --payload '{"op":"support","command":"show","tenant":"<tenant id>","ref":"REQ-000001"}' --cli-binary-format raw-in-base64-out out.json`; fetch the file with `aws s3 cp s3://<RequestsBucketName>/<storage_key> .`; then set a status (`"command":"set-status","status":"done","reply":"<text>"`) and confirm the requester's email and My requests show it.
- [ ] **Analytics backfill (feature 007).** After the first analytics deploy, load each existing tenant's audits and actions once. Invoke the migration function with `{"op": "backfill", "tenant_id": "<tenant id>", "next": null}` (`aws lambda invoke --function-name getaudits-dev-analytics-migrate --payload '<event>' --cli-binary-format raw-in-base64-out out.json`). Each call runs for at most 4 minutes; while `out.json` has a `next` cursor, invoke again with that cursor as `next`. It is safe to run again at any time (AC-007-10). Then open Analytics and confirm the home figures match the audits list for the same period. The analytics service cannot list tenants, so run it once per tenant id.
- [ ] **Migration on deploy.** Approve a platform deploy and confirm the job stops, and the API keeps its image, when the migration answers anything but ok.
- [ ] **Rollback.** `manifest.mjs rollback configuration --store s3://<web bucket>`, invalidate `/remotes.json`, reload: the earlier version loads and the host files are unchanged.
- [ ] **Size on a real phone.** The budgets (host 180 KB, remote 50 KB, first page load 220 KB, compressed) are checked in CI; load the site on a mid-range phone over a field-grade connection and note the time to the first screen (plan, Field first).
- [ ] **Costs.** Sizes in the stacks (Aurora 0.5 to 2 ACU, one NAT gateway, Lambda memory) are plan choices; costs were not verified.

## 5. Rolling back

- A remote: section "Release and rollback of a remote" in the README.
- A service: point all of its functions (API, migration and any relay, consumer, internal, sweeper or email events function) at the previous image tag (`aws lambda update-function-code --image-uri <registry>/getaudits-dev-platform:<previous tag>`). Migrations are not rolled back by this; a migration that must be undone needs a new migration.
- The host: re-run the host workflow on the previous commit and approve its deploy.
