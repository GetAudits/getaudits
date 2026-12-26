# GetAudits

New to the team? Start with the [GetAudits handbook](https://github.com/GetAudits/getaudits-handbook): setup, architecture and how we work.

A fresh build of GetAudits, a multi-tenant audit, inspection and corrective-action platform: React micro-frontends, Python microservices, hosted on AWS. Started 18-12-2026.

The recorded GetAudits portal (`screens/output-live`, 32 screens and 43 recorded API responses) and the demo recordings (`screens/demo`) are the reference for screens and behaviour. `portal-app/` is a click-through rebuild of those recordings with no backend; nothing here imports from it.

**Reference paths.** Paths that start with `screens/`, `portal-app/` or `specs/portal-app/` point into the reference repository `srikrishnatejakamma/GetAduits` (local clone at `../../GetAudits`). That repository is private and holds recorded data that may include account details, so it is not copied here.

## Stack

| Layer | Choice | Record |
|---|---|---|
| Frontend | React, as micro-frontends: one host app and one remote per module | [ADR-001](specs/architecture-decisions.md) |
| Backend | Python microservices, one per module | [ADR-002](specs/architecture-decisions.md) |
| Hosting | AWS | [ADR-003](specs/architecture-decisions.md) |

## Layout

```
getaudits/ (this repository)
  specs/                  source of truth (SDD)
    product.md
    constitution.md
    architecture-decisions.md
    templates/
    features/NNN-name/    spec.md, research.md, plan.md, tasks.md
  web/                    created in feature 001 implement phase
    host/                 shell app
    remotes/<module>/     one per module
    packages/ui-kit/      shared UI kit
    packages/ui-parts/    charts, stepper and other larger parts, bundled by the remotes that use them
  services/<module>/      Python microservices, created per feature
  deploy/terraform/       AWS infrastructure as code (Terraform)
  deploy/lambdas/         Cognito trigger code
```

Each feature's `tasks.md` records what is built, task by task, with the evidence and any deviation in its Implementation log.

## Local development

Prerequisites: Node 22 and pnpm 10, uv (Python 3.12 or later), Docker.

```
pnpm install                   # web workspace
uv sync                        # Python workspace
docker compose up -d           # Postgres 16 on localhost:5433 (set GETAUDITS_PG_PORT to change)

uv run ruff check --fix . && uv run ruff format .
uv run ruff check . && uv run ruff format --check .
uv run pytest
pnpm -r lint
pnpm -r test
```

Database tests read `GETAUDITS_TEST_DATABASE_URL` (default `postgresql://postgres:postgres@localhost:5433/getaudits`, the local throwaway compose credentials). Size budgets for the web bundles are in `web/budgets.json`.

Builds and their checks:

```
pnpm -r build                  # tsc, vite, size budget and duplicate-React checks per package
pnpm check:first-load          # host plus configuration within the first page load budget
pnpm check:guardrails          # every file against the guard hook's rules
```

End to end, with Postgres running (`docker compose up -d`):

```
pnpm e2e                       # builds the stack, starts it, runs the Playwright specs
```

`pnpm e2e` builds the host with the fake sign-in, two versions of the configuration remote, the forms, schedules, audits, actions, reports and notifications remotes into `web/e2e/.stack`, recreates a seeded database with every service's schema, a local grant signing key and an empty files folder, then starts the fake issuer (port 8701), the platform service (8702), the forms service (8703), the schedules service (8704), the audits service (8705), the actions, reports and notifications services (8706, 8707, 8708), the event consumers (8714 to 8718), the platform and audits internal apps (8722, 8721), the sweepers (actions reminders 8731, notifications 8732, workflows 8733, action schedules 8734, webhooks 8735; `POST /events` runs one pass, as EventBridge does in AWS), the feature 009 services (workflows 8710, media 8711, their consumers 8725 and 8726, the platform's audit trail consumer 8728), the relay and a gateway on http://127.0.0.1:4300 shaped like CloudFront. Playwright uses the installed Microsoft Edge; set `PW_CHANNEL=chromium` to use Playwright's Chromium (`pnpm --filter @getaudits/e2e exec playwright install chromium` first). To click around the same stack by hand, run `pnpm --filter @getaudits/e2e prepare-stack` once, then `uv run python tools/local-stack.py issuer`, `uv run python tools/local-stack.py platform`, `uv run python tools/local-stack.py forms`, `uv run python tools/local-stack.py schedules`, the audits commands in [Audits module](#audits-module) and `node web/e2e/stack/gateway.mjs`, and sign in with a subject such as `e2e-a-admin`. The feature 006 processes start the same way: `uv run python tools/local-stack.py actions`, `reports`, `notifications`, `internal platform`, `internal audits`, `consumer <service>` and `sweeper <actions|notifications|workflows|action-schedules|webhooks>`. Emails are never sent locally: each is a JSON line in `web/e2e/.stack/mail.jsonl`. The feature 006 specs read that file: `actions-loop.spec.ts` follows a failed answer to a raised action, its submission with a photo and root cause, the report and its PDF, the distribution emails and the assignee's notices; `assignee.spec.ts` signs a third party in with an emailed code.

## Start a new module

Every module starts from the two templates: `services/_template` (Python service) and `web/remotes/_template` (React remote). Pick a lowercase name with letters and digits only (for example `audits`), then:

```
cp -r services/_template services/<module>
cp -r web/remotes/_template web/remotes/<module>
```

In both copies replace `template` with the module name and `Template` with its capitalised form, in folder names, file names and file contents (the package becomes `getaudits_<module>`, the routes `/api/<module>`, the remote `@getaudits/remote-<module>`). Add the remote to `web/tools/checks/federation-allowlist.json` with the same reason the template has (plan R2). Then run, from the repository root:

```
uv sync --all-packages
uv run ruff check --fix services/<module>
uv run ruff format services/<module>
uv run ruff check services/<module>
uv run ruff format --check services/<module>
uv run pytest services/<module>
pnpm install --prefer-offline --no-frozen-lockfile
pnpm --filter @getaudits/remote-<module> lint
pnpm --filter @getaudits/remote-<module> test
pnpm --filter @getaudits/remote-<module> build
pnpm --filter @getaudits/remote-<module> dev    # the remote in the stub host
```

`uv run python tools/check_templates.py` does exactly this on a copy of the repository in a temporary folder (CI runs it in the `templates` job of `ci.yml`). A new module also needs its area in `tools/ci_changes.py` and its jobs in `ci.yml` (copy the `platform` job and the configuration parts of `web` and `deploy-configuration`), an entry in `remotes.json` on its first deploy, and, once it has tables, its own schema, migrations, forced row-level security and a cross-tenant test, as the platform service has.

## Configuration module

Feature 002 builds the Configuration area: the `configuration` remote (`web/remotes/configuration`) and the platform service (`services/platform`). Screens: Companies, Locations, Users, Roles, Permissions (permission sets and preview access), Tags and categories, Departments, Custom fields, Associations and Location hierarchy. Each screen appears only for users whose permission sets grant it; the service checks every request again.

Access is a catalogue of rows (`services/platform/src/getaudits_platform/features.py`). Each row has the levels Off, Read only, Edit and Full, and a licence tier (Full, Lite, Guest) caps the level a set can grant. An administrator can only grant access they hold. There is no delete: records are archived and restored.

Checklists come from the forms service (feature 003). A permission set's Checklists row can be limited to chosen checklists, to every checklist of chosen departments, or to every checklist with chosen tags; the platform puts that selection in the access grant and the forms service applies it, so a checklist given a department or tag later is included automatically. Departments list and change their checklists, Tags count the checklists that carry each tag, and Associations link checklists to locations, custom fields or both. The configuration remote has a second generated client for the forms API (`src/api/forms/generated`); `generate:api` writes both.

People are invited, disabled and enabled through the sign-in service. `GETAUDITS_IDENTITY` picks it: `cognito` in AWS (with `GETAUDITS_USER_POOL_ID`), `fake` for the local stack and tests, where `GETAUDITS_FAKE_IDENTITY_LOG` names a file that records each invite. `pnpm e2e` sets both; an invited person can then sign in on the local stack.

Support commands, run against the tenant's database with `GETAUDITS_SUPPORT_DATABASE_URL` set to an owner url (each writes the activity log as user "support"):

```
uv run python -m getaudits_platform.support seats --tenant <tenant id> --tier FULL --seats 25
uv run python -m getaudits_platform.support seats --tenant <tenant id> --tier LITE --unlimited
uv run python -m getaudits_platform.support transfer-owner --tenant <tenant id> --to <email>
```

A tier with no seat limit is not limited. The API contract is `services/platform/openapi.json`; after changing an endpoint, regenerate it and the remote's client:

```
uv run python -m getaudits_platform.export_openapi
pnpm --filter @getaudits/remote-configuration generate:api
```

The old system's action names and how they map to the new ones are in [docs/migration/action-names.md](docs/migration/action-names.md).

## Infrastructure: Terraform

The dev stage is Terraform in `deploy/terraform/dev` (ADR-006, feature 013): one file per area (network, database, identity, web, events, email, buckets, ECR, the eleven services, the public API, the GitHub deploy role) and the shared module `deploy/terraform/modules/service` for each service's functions. The Cognito trigger code Terraform zips is in `deploy/lambdas`. Checks that need no AWS, as CI runs them:

```
terraform fmt -check -recursive deploy/terraform
terraform -chdir=deploy/terraform/dev init -backend=false
terraform -chdir=deploy/terraform/dev validate
uv run pytest deploy            # the Cognito triggers
```

Plans and applies go through `cd/tf-dev.sh` with the dev account's profile; it proves the account, keeps the state in S3 and applies only a plan that deletes nothing. The first deploy, the variables and the AWS-only checks are in [docs/runbook.md](docs/runbook.md). The CDK app that came before was removed (013 T8).

## Forms module

Feature 003 builds Forms: the `forms` remote (`web/remotes/forms`) and the forms service (`services/forms`, schema `forms`). Screens: the Checklist builder library (My checklists and Archived checklists, as cards or a list, with bulk actions), Checklists, and the builder itself (pages, sections, ten question types, answer presets, favourites, conditions, scoring, bulk edit, autosave, publish with checks, version history, discard, unpublish and a phone preview). A checklist has one editable draft and frozen published versions; audits always use a published version.

The forms service does not read the platform's tables. It learns who may do what from an access grant (ADR-005): the host asks the platform for one (`GET /api/platform/me/access-grant?service=forms`), keeps it for its five minutes and sends it as `X-Access-Grant` on every `/api/forms/*` call; remotes never see it. The service checks the Cognito token as usual, then the grant's signature, audience, expiry and that it belongs to the same person and tenant, and takes the checklist actions and scope from it. Settings:

| Setting | Service | Value |
|---|---|---|
| `GETAUDITS_ACCESS_SIGNER` | platform | `kms` in AWS (with `GETAUDITS_ACCESS_KMS_KEY_ID`), `local` on the local stack (with `GETAUDITS_ACCESS_KEY_FILE`, a PEM key the stack writes) |
| `GETAUDITS_ACCESS_JWKS_URL` | forms | the platform's `/api/platform/access-keys.json` |

After changing a forms endpoint, regenerate the contract and the remote's clients (the remote has one for forms and one for platform lookups):

```
uv run python -m getaudits_forms.export_openapi
pnpm --filter @getaudits/remote-forms generate:api
```

The field types and the scoring cases live once, in `web/remotes/forms/tests/fieldTypes.json` and `scoreCases.json`; the service's tests check its own lists and scoring against them, so the builder's preview and the service cannot drift apart.

### Get started and the template library

Feature 008 adds, in the same remote and service: the template library (`/forms/templates`: 105 read-only templates in 21 industries, with search, an industry filter, Preview and a Sample report scored like a real audit, and Use this template, which makes a draft copy with new ids), and get started (`/forms/get-started`: Start from template with an industry step, Start from scratch, Build it for me, Request a template, Learn, My requests and Skip to home). The host sends a user to get started once per browser session while `/me` says `getStarted.required` (full checklist access, tenant not done); the platform marks a tenant done on Skip to home, its first published checklist or its first template use.

Templates are JSON files in `services/forms/src/getaudits_forms/library/<industry>/<id>.json`. The service checks every file when it starts and `services/forms/tests/test_library_files.py` checks them in CI: the schema, the publish rules, at least one scored question, sample answers that fail 1 to 3 questions, and the wording rules (no compliance or certification claims). A template that names a standard sets `standardNamed` and shows a note that it is a starting point, not the standard.

| Setting | Service | Value |
|---|---|---|
| `GETAUDITS_TEMPLATE_REQUESTS_BUCKET` | forms | the private requests bucket in AWS; locally `GETAUDITS_LOCAL_BLOBS_DIR` and `GETAUDITS_LOCAL_BLOBS_SECRET` instead |
| `GETAUDITS_SUPPORT_EMAIL` | forms | where new requests are emailed (context `support_email`); unset means requests are saved and no email is sent |
| `GETAUDITS_PLATFORM_FUNCTION` | forms | the platform internal function, to mark get started done; locally `GETAUDITS_PLATFORM_INVOKE_URL` |

Support answers requests one tenant at a time with the support command (in AWS, as `{"op": "support", ...}` on the forms migration function; see the runbook):

```
GETAUDITS_SUPPORT_DATABASE_URL=postgresql://... uv run python -m getaudits_forms.support list --tenant <tenant id>
... show --tenant <tenant id> --ref REQ-000001
... set-status --tenant <tenant id> --ref REQ-000001 --status done --reply "Added to the library."
```

## Schedules module

Feature 004 builds Schedules: the `schedules` remote (`web/remotes/schedules`) and the schedules service (`services/schedules`, schema `schedules`). A schedule is a recurrence rule (once, daily, weekly, monthly or yearly, with an end) and picks of locations, checklists and assignees; each location's occurrences use that location's time zone. Screens: the occurrence list with status tabs, filters and a column chooser; Calendar (month and week, keyboard navigation) and Summary (by location, checklist or assignee) views on the same filters; the four-step schedule form with a preview of what it creates (new, edit, clone, and edit this and following events); a side panel per occurrence to skip with a reason, lock or unlock, reassign or edit; the schedule view with archive, restore and activity; archived schedules; and import from a CSV template, where every row is checked and nothing is created unless all rows are valid.

Occurrences are rows created 90 days ahead when a schedule is saved, then extended once a day. Like forms, the service learns access from the platform's access grant (`X-Access-Grant`, `GETAUDITS_ACCESS_JWKS_URL`); people without `schedule:portal:others` see only occurrences assigned to them. The daily job runs in AWS as its own function at 02:00 UTC; to run it by hand against a database:

```
GETAUDITS_DATABASE_URL=postgresql://schedules_app:...@host/getaudits uv run python -m getaudits_schedules.extend_app
```

It asks `schedules.tenants_to_extend` which tenants are due (tenant ids only) and extends each inside that tenant's own transaction. After changing a schedules endpoint, regenerate the contract and the remote's clients (schedules, platform and forms):

```
uv run python -m getaudits_schedules.export_openapi
pnpm --filter @getaudits/remote-schedules generate:api
```

## Audits module

Feature 005 builds Audits: the `audits` remote (`web/remotes/audits`) and the audits service (`services/audits`, schema `audits`). Screens: the audits list (Manage reports) with filters, chips, a column chooser and archived audits; Start a new audit, by location or by checklist, with setup fields, or from a schedule occurrence; running an audit page by page with all ten field types, notes, photos and PDF files, a live score and save as you go; submit, with a list of what is still missing; and the read-only view of a submitted audit with reopen, archive, restore and its activity log.

Answers are saved in small batches against the audit's revision. Offline, changes and files wait on the device (IndexedDB) and are sent in order when the connection returns; a save that meets a newer revision stops and offers to reload. Submit checks required answers and the comments and photos an answer asks for, on the device and again on the server, then scores the audit with the same rules as the forms preview (`web/packages/checklist`, cases in `answerCases.json`).

The service keeps its own copy of each published checklist version, sent by forms as `checklist.changed`, so audits never read the forms schema. Starting, submitting and reopening a linked audit send `audit.started`, `audit.submitted` and `audit.reopened` to schedules, which moves the occurrence to In progress or Completed. Events go from each service's outbox through a relay to SNS, then to one SQS queue per consuming service (`deploy/terraform/dev/events.tf`, routes from `event_routes.json`).

Attachments live in a private bucket. The browser uploads straight to it with a presigned form valid for 10 minutes and limited to the declared type and 10 MB, downloads use 5-minute links, and a file's type is checked from its first bytes. Settings:

| Setting | Where | Value |
|---|---|---|
| `GETAUDITS_AUDIT_FILES_BUCKET` | AWS | the attachments bucket (`AttachmentsBucketName` output of the audits stack) |
| `GETAUDITS_LOCAL_BLOBS_DIR`, `GETAUDITS_LOCAL_BLOBS_SECRET` | local stack only | a folder and HMAC secret, written by `local-stack.py prepare`; never set in AWS |
| `GETAUDITS_ACCESS_JWKS_URL` | both | the platform's `/api/platform/access-keys.json` |

On the local stack, `uv run python tools/local-stack.py audits` runs the service on port 8705 with files in `web/e2e/.stack/blobs`; `uv run python tools/local-stack.py consumer audits` (8714) and `uv run python tools/local-stack.py consumer schedules` (8715) take events; `uv run python tools/local-stack.py relay` reads the forms, schedules and audits outboxes once a second and posts to those consumers. Without the relay and consumers, published checklists never reach audits and occurrences never complete.

After changing an audits endpoint, regenerate the contract and the remote's clients (audits and platform):

```
uv run python -m getaudits_audits.export_openapi
pnpm --filter @getaudits/remote-audits generate:api
```

## Reports module

Feature 006 adds the `reports` remote (`web/remotes/reports`) and the reports service (`services/reports`, schema `reports`). Screens: Summary reports for audits (totals, scores by location and by checklist, the most failed questions) and for actions (totals, overdue, by status, priority and location), each with filters and CSV and PDF downloads; the report of one submitted audit, with its parts in the order the settings give, a PDF and a 7-day link to share; and Report settings, for all checklists or one checklist, with parts and their order, title, description, confidentiality text, logos (PNG or JPEG up to 1 MB) and a preview on an invented sample audit. Without edit access the settings are read only. Reports never claim compliance or certification.

After changing a reports endpoint, regenerate the contract and the remote's clients (reports, platform and forms):

```
uv run python -m getaudits_reports.export_openapi
pnpm --filter @getaudits/remote-reports generate:api
```

## Notifications module

Feature 006 adds the `notifications` remote (`web/remotes/notifications`) and the notifications service (`services/notifications`, schema `notifications`). Everyone can open it: My notifications lists their in-app notifications, newest first with unread ones marked, each opening the thing it is about, read singly or all at once and kept for 90 days; My preferences turns off, for themselves, the notifications an administrator marked as user controlled. With notification settings access (`feat:notifications_admin`) it also shows System notifications (on or off, channels, user control), Custom notifications (score below a value, a failed answer on chosen questions, or an action overdue by more than some days, with scope, recipients, channels and an escalation for actions), Email templates with placeholders and a preview, Channels, the Delivery log (filters, search and CSV export) and Broadcasts (message, start and end, once or daily, audience and the share acknowledged). Distribution rules, which email the report of a submitted audit, need `feat:distribution`. The editors pick people, roles, levels, companies, locations and departments from the platform's `GET /api/platform/notification-picks`, and checklists and their questions from the forms service.

The host shows the person's unread count on the Notifications menu entry (asked on load, every minute, on window focus and after the module marks items read), and broadcasts as banners with Acknowledge above every module. People outside GetAudits who were assigned an action open `/assignee?tenant=<tenant id>` from their email: the host shows only the actions module's assignee page there, without sign-in or the menu, and the page signs in with its own emailed code.

After changing a notifications endpoint, regenerate the contract and the remote's clients (notifications, platform and forms):

```
uv run python -m getaudits_notifications.export_openapi
pnpm --filter @getaudits/remote-notifications generate:api
```

## Analytics module

Feature 007 adds the `analytics` remote (`web/remotes/analytics`) and the analytics service (`services/analytics`, schema `analytics`). The analytics home is the product's home: `remotes.json` lists analytics first, so the host's `/` opens it. Every analytics page shares one filter bar (date range, company, checklist, location, location tags, custom field values, failed only), kept in the address and limited to what the person's access covers. Pages: Home (summaries, trends, upcoming audits, my actions, a layout each person can arrange), Dashboard with each question's answers and comments, Summary with CSV, Trends, Performance and Performance analysis, Action plan (counts, Delayed by, Resend email), Incidents and Incident summary, Insights (audits, actions, schedules, locations), Smart search, Dynamic search, Export (View the first 100 rows; Export up to 50,000 rows as CSV, with the export permission) and Settings (Full licences only). Figures from the actions, schedules or platform service show as No data, with the service named, when that service cannot be reached; they are never guessed.

An incident is an audit of a checklist whose kind is Incident: in the forms builder, set Checklist kind to Incident and mark single choice or dropdown questions as Category (required to publish), Severity and Initial classification.

The service keeps its own copy of submitted audits, their answers and actions, updated from events by its consumer (`tools/local-stack.py consumer analytics` on the local stack); a reopened and resubmitted audit counts once. After changing an analytics endpoint, regenerate the contract and the remote's client:

```
uv run python -m getaudits_analytics.export_openapi
pnpm --filter @getaudits/remote-analytics generate:api
```

Copilot and AI insights are not part of 007; they come with feature 010 (see Copilot and AI below).

## Copilot and AI (010)

Feature 010 adds the `copilot` remote (`web/remotes/copilot`: the Copilot page and AI settings) and the copilot service (`services/copilot`, schema `copilot`), the only code that calls a model: Claude on Amazon Bedrock through the Messages API endpoint, from the Lambda role. AI is off for every organisation until an administrator with AI settings access reads the notice and turns it on; while it is off the AI buttons, the Copilot menu item and the AI insights tab do not show, and the API answers 403 `ai_disabled`.

- **Copilot** answers questions about audits, actions and schedules from the analytics figures the person can see (read through the analytics internal function with the person's access grant), streamed as written, with each figure linked to its analytics page. Conversations are kept for 90 days of no use.
- **Create with AI and Convert document** in the forms library draft a checklist (from a description, or a PDF, Word file or photos) that opens in preview; Use this draft creates it labelled AI draft until the first saved edit. Uploaded files are deleted within a day.
- **AI insights** on the management view: three to five observations for the page's period and filters, kept for the day per person and filter set, with at most 5 refreshes a day per organisation.

Every AI result is labelled "AI draft. Check it before you rely on it.", never claims compliance or certification (answers that do are asked for once more, then refused), and names, emails and phone numbers are taken out before anything is sent. Each organisation has a monthly token allowance (`GETAUDITS_AI_MONTHLY_TOKENS`, 2,000,000 by default) and each person at most 20 AI requests a minute.

On the local stack and in tests the model is scripted (`GETAUDITS_AI_BACKEND=scripted`, the default): `tools/local-stack.py copilot` reads its answers from `web/e2e/.stack/copilot-script.json`, which `web/e2e/stack/prepare.mjs` writes from `web/e2e/stack/copilotScript.mjs`. Nothing local calls a real model. The end to end spec is `web/e2e/tests/copilot.spec.ts`. In AWS the copilot stack sets `GETAUDITS_AI_BACKEND=bedrock`; the model, region and allowance come from the `ai_model`, `ai_region` and `ai_monthly_tokens` Terraform variables (runbook, section 3 and section 4). After changing a copilot endpoint, regenerate the contract and the clients of the remotes that use it:

```
uv run python -m getaudits_copilot.export_openapi
pnpm --filter @getaudits/remote-copilot --filter @getaudits/remote-forms --filter @getaudits/remote-analytics generate:api
```

## Demo-only modules (009)

Feature 009 builds the modules the demo portal shows, in seven groups, each with its own end to end spec in `web/e2e/tests`:

| Group | Where | What | End to end |
|---|---|---|---|
| Workflows and approvals | `web/remotes/workflows`, `services/workflows` (schema `workflows`) | Workflows with scope, conditions and levels; Pending approvals; the approval page with signatures, linked from audits and actions; overdue levels escalated by the workflows sweeper | `approvals.spec.ts` |
| Media gallery | `web/remotes/media`, `services/media` (schema `media`) | Every photo and file from audits and actions, with filters, search and detail; media reports built as PDF | `media.spec.ts` |
| Management view and configuration health | analytics remote and service | Management, contracts and benchmarking tabs; configuration checks with status and a link to fix each gap | `management.spec.ts` |
| Governance and audit trail | configuration remote, platform service | Location capture at audit start and submit, photo stamps, the tenant date format; one audit trail of every module's activity log, with filters and CSV export | `governance.spec.ts` |
| Billing | configuration remote, platform service, host banner | Plans and seats through Razorpay hosted checkout, signed webhooks applied once, invoices, renewal notices and read only mode when a plan lapses | `billing.spec.ts` |
| People seen and group audits | configuration and audits remotes, audits service | People seen, asked at start where the checklist asks; a group audit starts one audit per checklist | `group-audits.spec.ts` |
| Action schedules and webhooks | actions and notifications remotes and services | Task schedules that raise actions daily, weekly or monthly (the action schedules sweeper, every 15 minutes in AWS); outgoing webhooks with signed delivery, retries, pause after 20 failures, a delivery log and secret rotation (the webhook sweeper, every minute) | `schedules-webhooks.spec.ts` |

Webhooks post only to public https addresses: every address a host resolves to is checked when the webhook is saved and again before each delivery, and redirects are never followed. Each delivery carries `X-GetAudits-Timestamp` and `X-GetAudits-Signature: v1=<hex>`, the HMAC SHA-256 of the timestamp, a full stop and the body, under the webhook's `whsec_` secret. The secret is shown once, when the webhook is added or its secret rotated; the service stores it sealed under `GETAUDITS_WEBHOOK_KEY` (64 hex characters, generated in Secrets Manager by the notifications stack). Without that key the webhook endpoints answer 503.

Sign-in settings in governance (sign-in methods, password expiry, mobile codes on Cognito) follow in 009 T28 to T31.

## Public API

Feature 011 adds a public REST API under `/v1` for a customer's other systems: reporting (`/v1/reporting/actions`, `/v1/reporting/schedule-completion`), audits, actions (raise, list, comment), schedules and occurrences, and locations, users and departments (create, update and batch upsert by external id). The reference is `docs/public-api/openapi.json` (OpenAPI 3.1); the API also serves it without a key at `/v1/openapi.json`, and Configuration, API reference shows it in the product.

**Keys.** Configuration, API keys (feature `feat:api_keys`; Configuration full access) makes a key with a name, permissions (Read reporting, Write locations, Write users, Write departments, Read actions, Write actions, Read schedules, Write schedules), optional company and location limits, and an optional expiry up to 2 years. The whole key (`ga_<prefix>_<secret>`) is shown once; only its hash is stored. A caller sends it as `Authorization: Bearer <key>`. A key acts as itself, never as a person: the activity log names it as `API key: <name>`. A tenant has at most 20 active keys.

**Limits.** Each key may make 10 requests a second with bursts of 20, and 100,000 requests a day (one API Gateway usage plan, `getaudits-<stage>-public`). Above that the API answers 429 with `Retry-After` (1 second for the rate, 3600 for the daily quota). API Gateway applies these on a best-effort basis, and the keys page says so.

**Rotation.** Rotate gives the key a new secret and keeps the old one working for 24 hours, so an integration can switch without downtime. Revoke stops the key on its next request. Expired, revoked and unknown keys get 401 with a code (`key_expired`, `key_revoked`, `invalid_key`, `missing_key`); a key without the permission, or asking outside its companies and locations, gets 403; another tenant's id is 404.

**Conventions.** Errors use one shape, `{"error": {"code", "message", "details", "requestId"}}`. Lists are cursor pages: pass `nextCursor` back as `cursor`; `limit` is at most 200. Creates accept an `Idempotency-Key` header; a repeat within 24 hours with the same body returns the first answer, and the same key with a different body is 409 `idempotency_key_reused`.

After changing a public route, rebuild the reference and its served copy; CI refuses a removed or renamed field, path or operation unless the major version in `info.version` goes up:

```
uv run python tools/public_openapi.py
uv run python tools/public_openapi.py --against <old openapi.json>
```

On the local stack, `uv run python tools/local-stack.py public` runs the key authorizer and every public app on port 8740, and the e2e gateway sends `/v1` through them as API Gateway does (without the usage plan limits).

## Release and rollback of a remote

Each module (service, remote or the host) has its own version in its manifest, and a pull request that changes a module must raise it (`tools/module_versions.py --check`, feature 012). The deploy job publishes a new version to GitHub Packages once (`ghcr.io/getaudits/<module>-service`, `@getaudits/remote-<module>`, `@getaudits/host`) and tags the commit by kind (`forms-service/v0.2.0`, `forms-remote/v1.1.0`, `host/v0.2.0`); a version already published is taken from the package, never rebuilt. `python3 tools/module_versions.py` lists every module's version, whether it is published and (with `--live` and AWS access) what runs on dev. A remote's files go to a versioned folder, `/remotes/<name>/<version>/`, which never changes. `/remotes.json` says which version each remote runs; the host reads it on every page load. The deploy job uploads the folder from the remote's package, then points `remotes.json` at it. The Rollback workflow takes a service or a remote back to a version (runbook section 5). Rollback rewrites only that remote's entry, and the host files stay as they are:

```
pnpm --filter @getaudits/manifest build
node web/tools/manifest/bin/manifest.mjs verify --store s3://<web bucket>
node web/tools/manifest/bin/manifest.mjs set-version configuration <version> --store s3://<web bucket>
node web/tools/manifest/bin/manifest.mjs rollback configuration --store s3://<web bucket>
```

A remote's first release adds its entry from its `remote.json` (`manifest.mjs add-remote web/remotes/forms/remote.json <version> --site <site url> --store s3://<web bucket>`). It writes conditionally, creates `remotes.json` when there is none, and leaves a remote that is already listed unchanged, so the deploy jobs run it every time before `set-version`.

`rollback configuration` without a version goes back to the version before the current one (from `remotes-history.json`). The tool refuses a version that was never uploaded, and refuses to write if `remotes.json` changed meanwhile (exit 2: run it again). Then refresh `/remotes.json` in CloudFront (`aws cloudfront create-invalidation --paths /remotes.json`). Locally the same commands work with `--store <folder>`.

## Deploying

Nothing in this repository deploys by itself: deploy jobs run only on `main`, behind the GitHub environment `dev`, and need approval. The first deploy, the AWS setup and every check that needs a real account are in the product owner's checklist: [docs/runbook.md](docs/runbook.md).

## Reference inputs

- Recorded live portal: `screens/output-live/mapping/` (screens), `screens/output-live/api/` (API responses), `api-endpoints.json`
- Recorded demo site: `screens/demo/output-demo/mapping/`
- What GetAudits is, by module and backend area: the reference repository's GetAudits fit research, section 1
- Recorded screen and API mapping: the reference repository's screen and API link research
- As-built specs of the click-through rebuild: `specs/portal-app/`

Other products are out of scope for this build (product owner, 18-12-2026).

## Design language (014)

One calm look for every screen, in light and dark: few colours, fine lines, more space, one clear figure per screen. The spec is [014 Design language](specs/features/014-design-language/spec.md); its tasks.md records what was built and why.

Where it lives:

- `web/packages/ui-kit/src/tokens.css`: every colour, font, size, space, radius, shadow and motion value, for both themes. The brand colours (vibrant blue and navy, with dark slate and white) are set here; when the exact brand hex values are known, change them here and nowhere else. `tests/tokens.contrast.test.ts` fails any text or control colour pair below WCAG AA.
- `web/packages/ui-kit/src/kit.css`: the components, using tokens only (a test rejects raw colours and raw durations).
- Kit parts every remote uses: `Tabs` (the only tab list; a test fails on any other `role="tablist"`), the filter toolbar (`FilterBar` with search, `FilterButton`, `FilterSelect`, chips, "Clear all" and "More filters"), `Score` and `AuditStrip` (one audit, one mark per question), `ScoreBar` (a score over many audits), `Skeleton` (loading), `DataTable` and `Pagination`.
- The host: the six-area menu (023): Today, Audits, Actions, Checklists, Insights and Setup in a navy rail, each area's pages in a column beside it, and the areas as a bottom bar on a phone. `web/host/src/menu/areas.ts` says which area each page is in; each remote's `remote.json` still lists its `pages`, and a page no area names falls back by the remote's `group`. A breadcrumb sits above every screen; remotes draw no page bars. The Ctrl+K "Go to" palette, and the "Display" menu (theme: light, dark or match device; density: comfortable or compact), remembered per user on the device.
- Font: Archivo for everything, set wide for titles and large figures, served by the host (budget `fonts`, 110 KB).
- The Brief (015): a user who may open analytics lands on `/analytics/brief` (host `HomePage`), which shows what needs them (their actions, audits to finish, audits due) and the position over the last 30 days, from `GET /analytics/v1/brief`; drafts come from the audits internal operation `my_drafts`. Spec: [015 The Brief and the Statement](specs/features/015-brief-and-statement/spec.md).
- The report PDF (015, "the Statement"): `services/reports/src/getaudits_reports/pdf.py` uses the same brand colours with built-in Helvetica, a navy title band, the score with its audit strip, "Submitted and recorded" (never certified) and "Page N of M".

Rules when you build a screen:

- Use kit parts and tokens; never a raw colour, size or duration in a remote's CSS.
- Motion uses the motion tokens and stops for people who ask for reduced motion (the kit does this for every element).
- Nothing on a screen may stick out past the edge of a phone screen.

Checks: the kit tests, and the visual suite `web/e2e/tests/visual.spec.ts`, which visits every built screen in light and dark and checks axe (no serious or critical issue), reduced motion and fit, on a desktop and on a phone, and the screens 018 reshaped (analytics dashboard and trends, get started, templates, the builder) at 360, 390, 820, 1280 and 1920 pixels. The rules each screen follows are in `specs/screen-standards.md`. On CI (Linux) it also compares each screen with its approved snapshot. A screen without one does not fail: its shot goes to the `visual-unapproved` artifact. A screen that changed fails and its new shot is in the `e2e-results` artifact. After looking at them, approve with:

```
pnpm --filter @getaudits/e2e approve-snapshots <downloaded artifact folder>
```

and commit `web/e2e/tests/__screenshots__/`. On a slower machine, `PW_START_TIMEOUT=180000` gives the local stack longer to start.

## Question settings (019)

Each question can be turned off, show a reference picture, raise an action and email named people and roles when it fails, and carry tags. The builder's right panel holds the settings; publishing leaves out disabled questions and refuses a condition that depends on one. Pictures go straight from the browser to private storage through a signed upload (`POST /api/forms/checklists/{id}/pictures`); the run reads them through a 5 minute link from `GET /api/audits/audits/{id}/questions/{questionId}/picture`, which asks the forms service's internal function. The submitted event carries each failed question's settings; the actions consumer raises for a question marked action required even when its configuration raises by hand, and notifications send the "Question failed" system notification to the people it names. End to end: `web/e2e/tests/question-settings.spec.ts`.

## How a feature is built (SDD + RPI)

```
spec.md (approved)
   │
   ▼
1. RESEARCH ──► research.md      facts and options, no design, no code
   │  gate: every [NEEDS CLARIFICATION] resolved or deferred
   ▼
2. PLAN ─────► plan.md + tasks.md   how; no code
   │  gate: every FR maps to a task and a test; constitution check passes
   ▼
3. IMPLEMENT ► code + tests      tasks in order, one at a time
      gate: all acceptance criteria pass; spec, plan and code agree
```

Stories and tasks are tracked on the GetAudits project board; see the [handbook](https://github.com/GetAudits/getaudits-handbook/blob/main/ways-of-working/board.md) for columns, labels and issue types. Each phase ends at a review by the product owner. The next phase starts from the written artifacts, not the previous chat. Agents and working rules: see [CLAUDE.md](CLAUDE.md).

## Feature index

| ID | Feature | Phase | Status | Depends on |
|---|---|---|---|---|
| 001 | [Foundation: host, UI kit, configuration pilot, platform service, AWS pipeline](specs/features/001-foundation/spec.md) | Implement | Plan approved | |
| 002 | [Configuration: people, access and setup data](specs/features/002-configuration-access/spec.md) | Implement | Plan approved | 001, 003 (checklist parts) |
| 003 | [Forms: checklists and the template builder](specs/features/003-forms/spec.md) | Implement | Approved by merge | 001, 002 |
| 004 | [Schedules: recurring audits and their occurrences](specs/features/004-schedules/spec.md) | Implement | Approved by merge | 001, 002, 003 |
| 005 | [Audits: start, run, score, evidence, submit and reopen](specs/features/005-audits/spec.md) | Implement | Approved by merge | 001, 002, 003, 004 |
| 006 | [Reports, actions and notifications](specs/features/006-reports-actions-notifications/spec.md) | Implement | Approved by merge | 001, 002, 003, 004, 005 |
| 007 | [Analytics and dashboards](specs/features/007-analytics/spec.md) | Implement | Approved by merge | 001 to 006 |
| 008 | [Get started and template library](specs/features/008-get-started/spec.md) | Implement | Approved by merge | 001, 002, 003, 005, 006 |
| 009 | [Demo-only modules](specs/features/009-demo-modules/spec.md) | Implement | Approved by merge | 001 to 007 |
| 010 | [Copilot and AI drafting on Amazon Bedrock](specs/features/010-copilot/spec.md) | Implement | Approved by merge | 001 to 003, 007, 009 (AI insights) |
| 011 | [Public API](specs/features/011-public-api/spec.md) | Implement | Approved by merge | 001 to 007, 009 |
| 012 | [Module packages: versioned, deployable artifacts on GitHub Packages](specs/features/012-module-packages/spec.md) | Implement | Approved by merge | 001, 010, 011 |
| 013 | [Deploy on Terraform: dev stage, CI/CD over OIDC, tenant provisioning](specs/features/013-terraform-deploy/spec.md) | Implement | Approved by merge | 001 |
| 014 | [Design language: "The Private Ledger"](specs/features/014-design-language/spec.md) | Implement | Approved by merge | 001, 005 to 007, 012 |
| 015 | [The Brief and the Statement](specs/features/015-brief-and-statement/spec.md) | Implement | Approved by merge | 005 to 007, 014 |
| 016 | [Composed screens: header, Home and Brief](specs/features/016-composed-screens/spec.md) | Done | Approved by merge | 007, 014, 015 |
| 017 | [Menu navigation: every page in the side menu, clean screens](specs/features/017-menu-navigation/spec.md) | Done | Approved by merge | 001, 014, 016 |
| 018 | [Screen standards: GetAudits' own page patterns, on every device](specs/features/018-screen-standards/spec.md) | Done | Approved by merge | 014, 016, 017 |
| 019 | [Question settings: enabled, picture, notify on failure, action required, tags](specs/features/019-question-settings/spec.md) | Done | Approved by merge | 003, 005, 006, 018 |
| 020 | [Sign-in page: brand panel beside the form](specs/features/020-sign-in-page/spec.md) | Done | Approved by merge | 009, 013, 014 |
| 021 | [Sign up for a 14-day free trial](specs/features/021-sign-up-trial/spec.md) | Done | Approved by merge | 009, 013, 020 |
| 022 | [From trial to paid: plans in rupees, onboarding and payment](specs/features/022-trial-to-paid/spec.md) | Done | Approved by merge | 008, 009, 021 |
| 023 | [Six-area design: new menu, new look, audit strip](specs/features/023-six-area-design/spec.md) | Done | Approved by merge | 014 to 020 |
| 024 | [Add it where you need it](specs/features/024-add-in-place/spec.md) | Done | Approved by merge | 002, 003, 005, 008, 009 |
| 025 | [Home page: every screen by area](specs/features/025-home-page/spec.md) | Done | Approved by merge | 023 |
| 026 | [Protect the services from bots, copies of the site and harmful files](specs/features/026-protect-the-services/spec.md) | Done | Approved by merge | 001, 009, 012, 021, 022 |
| 027 | [Help for customers, and the staff pages](specs/features/027-help-and-staff/spec.md) | Done | Approved by merge | 001, 009, 021, 022, 025 |
| 028 | [Maps that show how things connect](specs/features/028-connection-maps/spec.md) | Done | Approved by merge | 002, 003, 004, 007, 009, 023 |
| 029 | [GetAudits on a phone, and the checklist builder](specs/features/029-phone-and-builder/spec.md) | Done | Approved by merge | 003, 014, 018, 019, 023, 027 |
| 030 | [A tour of each screen](specs/features/030-screen-tour/spec.md) | Done | Approved by merge | 014, 023, 027 |
| 031 | [Who is signed in, and a second step at sign-in](specs/features/031-sessions-and-second-step/spec.md) | Done | Approved by merge | 009, 013, 026, 027 |
| 032 | [Change many at once](specs/features/032-change-many/spec.md) | Done | Approved by merge | 001, 002, 008, 024, 029 |
| 033 | [Joining by invitation](specs/features/033-joining/spec.md) | Done | Approved by merge | 001, 002, 021, 022, 026, 027, 031 |
| 034 | [Forgot password](specs/features/034-forgot-password/spec.md) | In progress | Approved by merge | 013, 026, 031, 033 |
