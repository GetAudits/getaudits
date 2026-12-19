# 001. Plan

RPI phase 2. Reads spec.md and research.md (including the trial build result and the product owner decisions of 18-12-2026). No code.

| | |
|---|---|
| Status | Plan written 18-12-2026; awaits product owner review |
| Feature | 001 Foundation |
| Inputs | spec.md, research.md, constitution.md, architecture-decisions.md |

## Summary

One monorepo (this repository) holds a React host, a UI kit, one pilot remote (Configuration: Companies and Locations), a Python platform service (FastAPI, PostgreSQL with row-level security), a shared Python package, and one AWS CDK app. Remotes load at runtime from `/remotes.json` through `@module-federation/vite` 1.26.1 with the setup proven in the trial build. Everything except real AWS runs locally: Postgres in Docker, a fake JWT issuer in place of Cognito, and Playwright against built apps. The implementer cannot deploy; deploy is deferred to the product owner and only `cdk synth` and template assertions are checked.

## Assumptions

One row per open question. "Pending" means the product owner has not yet confirmed it.

| # | Assumption | Status |
|---|---|---|
| A1 | Replacement build: recorded shapes are kept (32-character lowercase hex ids, `status` as a number, policy capsule and `actionScopes` structure from research Q11). Migration is a later feature. The unexplained `accountId` and `schemaName` fields are not carried. | Decided |
| A2 | Sign-in is Cognito (user pool, hosted UI, authorization code with PKCE). A pre token generation Lambda adds a `tenant_id` claim to the access token from a Cognito custom attribute. Roles and entitlements live in the platform database, not in Cognito groups. | Decided (Cognito); claim design pending |
| A3 | Scopes combine as a union (rules in "Entitlement rules"). | Decided |
| A4 | Budgets: host 180 KB, remote 50 KB, first load 220 KB, gzip, kept in `web/budgets.json`. | Decided |
| A5 | AWS region is a setting (`GETAUDITS_REGION`, CDK context), never a literal in code. Pricing and residency are not claimed. | Deferred to product owner before first deploy |
| A6 | Empty `entityIds`, `locationIds` and `departmentIds` in a policy capsule mean "no restriction on that dimension" (the recorded Admin has all three empty). Research could not confirm this. | Decided (product owner, 18-12-2026) |
| A7 | `status` is a smallint: 1 active, 2 archived. Research inferred 1 = active; 2 is a new value. | Decided (product owner, 18-12-2026) |
| A8 | Company fields are name, code, description, status (inferred; the create form was never recorded). Code is auto-generated per tenant when omitted, in the form `<tenant code>-CO-<5 digits>`. Location code follows the recorded `GA-LOC-11650` pattern: `<tenant code>-LOC-<5 digits>`, with manual override. | Decided (product owner, 18-12-2026) |
| A9 | Location `tags` are stored as a text array on the location. Tag categories are a later configuration screen; the form offers the tags already in use in the tenant plus free entry. | Decided (product owner, 18-12-2026) |
| A10 | Policy feature keys for the pilot are `feat:companies` and `feat:locations`, with actions `company:portal:view|create|edit|archive` and `location:portal:view|create|edit|archive`. Recorded keys for these two features were not captured. The Configuration menu item needs either feature. | Decided (product owner, 18-12-2026) |
| A11 | System policies (Admin FULL, Auditor LITE, Guest GUEST) have a null `policyPayload` in recordings. Their grants come from a table in code: FULL grants every pilot action and no scope restriction; LITE and GUEST grant no Configuration action. | Decided (product owner, 18-12-2026) |
| A12 | Pipelines run on GitHub Actions with path filters and an AWS OIDC role (the repository is on GitHub). Deploy jobs are written but cannot be run by the implementer. | Decided (product owner, 18-12-2026) |
| A13 | Python 3.12 or later (local 3.13; ruff target py312), `uv` workspaces, `ruff`, `pytest`, Alembic migrations, `psycopg` 3 as driver with `prepare_threshold=None`. TypeScript with `pnpm` workspaces, Vitest, Playwright, `@hey-api/openapi-ts`, `oidc-client-ts` for the Cognito flow. Research left the driver and library choices open; these are plan choices. | Decided (product owner, 18-12-2026) |
| A14 | The API is served same-origin through CloudFront at `/api/<service>/*`, so no CORS is needed. The service itself serves under `/api/platform`. | Decided (product owner, 18-12-2026) |
| A15 | Seat limits per licence tier are stored on the tenant (`seat_limits` JSON) but not enforced in 001, because no screen creates users. | Decided (product owner, 18-12-2026) |
| A16 | The Google Maps address helper, location Review and QR step, report recipients, company clone, restore from archive, and the users, roles and permissions screens are out of 001. Address, coordinates and time zone are typed by hand. | Follows spec Out of scope |
| A17 | Dev mode federation was not verified in the trial. The stub host (FR-001-09) therefore mounts a remote's exposed component directly, without federation. Federation is exercised only on built (`vite preview`) output. | Plan choice |
| A18 | Licence tier is a ceiling: a policy of tier T counts for users of tier T or higher (GUEST < LITE < FULL). | Decided (product owner, 18-12-2026) |
| A19 | A custom policy's `policy_payload` uses the recorded capsule fields plus the recorded `policies` map shape (`feature -> actionScopes -> action -> {hierarchyPaths, tags, exactEntityIds, departments}`). | Decided (product owner, 18-12-2026) |
| A20 | List endpoints show rows covered by a capsule that also grants the view action (scope and action from the same policy); `/me` companies follow scope only. | Decided (product owner, 18-12-2026) |
| A21 | A user limited to listed locations cannot create a location; create needs a capsule with no location limit covering the company. | Decided (product owner, 18-12-2026) |
| A22 | Foreign keys between tenant tables are composite `(tenant_id, <fk>)` against `UNIQUE (tenant_id, id)`, so the database rejects a cross-tenant link (task T11b). | Decided (product owner, 18-12-2026) |
| A23 | The manifest tool's S3 store talks to S3 through a small injected client interface (GetObject, PutObject with `If-Match` or `If-None-Match: *`, HeadObject) and does not depend on the AWS SDK. Running it against a real bucket needs `@aws-sdk/client-s3` (version to be chosen then), wired in by the deploy pipeline in T26. | Decided (product owner approved `@aws-sdk/client-s3` for T26, 18-12-2026; T26 added `@aws-sdk/client-s3` 3.1193.0 to `web/tools/manifest`, loaded by `bin/manifest.mjs` only for an `s3://` store through `src/awsS3.ts`) |
| A24 | Rollback history: each `set-version` appends `{name, from, to, at}` to `remotes-history.json` next to `remotes.json` (the manifest schema allows no extra fields). `rollback <remote>` without a version goes back to the version recorded before the current one, so two rollbacks in a row return to where they started. The history is a helper, not the source of truth: a failed history write after a good manifest write is reported as a warning. | Decided (implementation, T22; within FR-001-18) |
| A25 | Workflow tests (`tools/tests/test_workflows.py`) check the YAML as text and by job block, because no YAML parser is named in this plan. Adding `pyyaml` as a dev dependency would let the test parse the files and check structure exactly. | Pending (product owner) |
| A26 | Deploys (T26): every deploy job runs only on a push to `main` once `AWS_DEPLOY_ROLE_ARN` is set (until then it is skipped; added after the first merge, when GitHub created `dev` without reviewers and the deploys started and failed at the credentials step), behind the GitHub environment `dev` (approval set by the product owner in GitHub), and is the only job allowed an AWS token (OIDC role). Repository variables the product owner sets: `AWS_REGION`, `AWS_DEPLOY_ROLE_ARN`, `WEB_BUCKET`, `SITE_URL`, `CLOUDFRONT_DISTRIBUTION_ID`, `PLATFORM_ECR_REPOSITORY`, `PLATFORM_MIGRATE_FUNCTION`, `PLATFORM_API_FUNCTION`. A remote's version is `<package version>-<commit>`; the first deploy writes `remotes.json` from `web/remotes/<name>/remote.json` when the bucket has none, later deploys use `manifest set-version`. The platform deploy moves the migration function to the new image and runs it, then moves the API function; stack changes go through the CDK stacks, run by the product owner. | Decided (implementation, T26; within FR-001-17, 20) |
| A27 | CDK (T27): `aws-cdk-lib` 2.279.0 and `constructs` 10.8.1 in `infra/` (a uv workspace member without a build package), CDK CLI `aws-cdk` 2.1151.0 run with `npx` (the packages behind "AWS CDK app (Python)" and `cdk synth` in this plan). The `/api/platform/*` CloudFront behaviour is added only when context `platform_api_domain` is set, because the HTTP API lives in the later `platform` stack and a reference from `base` would be circular; the first deploy is base, then platform, then base again with that context (runbook, T29). App routes reach `index.html` through a CloudFront Function on the default behaviour, not through 403/404 error pages, so a missing remote file stays a 404. Aurora PostgreSQL 16.9; snapshot on delete; Cognito on the Essentials plan for access token customisation (risk R7 stays open until a real deploy). | Decided (implementation, T27; within FR-001-16) |
| A28 | Platform stack (T28). Database credentials reach the functions as CloudFormation secret references (`{{resolve:secretsmanager:...}}`), which CloudFormation resolves into the function environment at deploy time: no AWS SDK in the image, but the values are visible to anyone allowed to read the function configuration, and a rotated password needs a stack deploy. The alternative is reading the secrets at run time, which needs `boto3` (or the AWS Parameters and Secrets extension) in the image. Both database passwords are generated from letters and digits only, so they are safe inside a connection URL. The migration function runs `getaudits_platform.migrate_app` (the Web Adapter needs a web server as the command); the pipeline's invoke reaches its `/events` route, which upgrades to head and sets the `platform_app` password from the app secret; the pipeline checks the answer says `"status":"ok"`. The function image comes from the platform ECR repository with the tag in context `platform_image_tag` (required). Two resources sit in `base` although they serve the platform: the image repository (T29: so the first image can be pushed before the platform functions are created) and the proxy's security group (to avoid a dependency cycle between the stacks). | Pending (product owner: secret references or run-time read with `boto3`) |

Packages added during implementation of T1 to T6 (not named above; recorded 18-12-2026, see the tasks.md Implementation log): `pyjwt` (Cognito token check), `tzdata` (time zone data for `zoneinfo` on Windows), `httpx2` (HTTP client used by FastAPI's test client; published from the `pydantic/httpx2` repository, checked 18-12-2026), `hatchling` (build backend for the workspace packages). Exact versions are in `uv.lock`.

Web test packages for the UI kit (T12 to T14), Decided (product owner, 18-12-2026): `jsdom` 31.3.0 (DOM for Vitest), `@types/react` 19.3.4, `@types/react-dom` 19.3.0, `@types/jest-axe` 3.5.9, `@testing-library/user-event` 14.6.15, with the packages this plan already names (`react` and `react-dom` 19.3.1, `@testing-library/react` 16.3.3 with `@testing-library/dom` 10.4.2, `jest-axe` 11.0.0). Decided (product owner replied "continue" to the approval question, 18-12-2026): the same packages and versions as dev dependencies of the other web packages that render React in tests (`host-contract` from T15, then host, dev-host and remotes); no new package or version, recorded in the T15 log entry.

Packages added during implementation of T1 to T6 (not named above; recorded 18-12-2026, see the tasks.md Implementation log): `pyjwt` (Cognito token check), `tzdata` (time zone data for `zoneinfo` on Windows), `httpx2` (HTTP client used by FastAPI's test client; published from the `pydantic/httpx2` repository, checked 18-12-2026), `hatchling` (build backend for the workspace packages). Exact versions are in `uv.lock`.

## Constitution check

| Article | Complies | Notes |
|---|---|---|
| 1 Spec before code | Yes | Spec, research approved; this plan and tasks.md precede code. Spec updates go in the same change. |
| 2 Tenants never see each other | Yes | RLS forced on every tenant table; `BEGIN` plus `SET LOCAL` per request; automated per-table test (AC-001-07). |
| 3 Entitlement on the server | Yes | Company and location scopes and action checks enforced in the service; menu hiding is only a convenience. |
| 4 Submitted audit is evidence | N/A | No audits in 001. Records are archived, never deleted; the activity log is append-only. |
| 5 Every change logged | Yes | Create, update and archive write to `activity_log` in the same transaction (FR-001-15, AC-001-09). |
| 6 Field first | Yes | Budgets enforced in CI (host 180, remote 50, first load 220 KB gzip). Real-phone check is deferred. |
| 7 Times exact and local | Yes | UTC in storage; `DateTimeText` shows the location time zone; time zone validated as IANA name. |
| 8 Report, never certify | Yes | No generated reports in 001. No text in this feature claims compliance or certification. |
| 9 AI drafts, people decide | N/A | No AI features. |
| 10 Personal data minimised | Yes | Users hold name, email, phone. Logs and the activity log carry ids, not tokens or contact details. |
| 11 Boundaries of the build | Yes | Remote talks only to the platform service; the service owns the `platform` schema; OpenAPI is the contract (snapshot test guards breaking changes). |
| 12 Accessible basics | Yes | Keyboard, focus, labels in the UI kit; axe tests per component; contrast test of tokens in both themes. |

## Repository layout

```
getaudits/ (repository root)
  package.json, pnpm-workspace.yaml, tsconfig.base.json, eslint config   web workspace root
  pyproject.toml (uv workspace), ruff and pytest config                  python workspace root
  docker-compose.yml                  local Postgres 16
  README.md                           local commands, template use, deploy checklist
  web/
    budgets.json
    host/                             @getaudits/host
    remotes/_template/                template remote (FR-001-09, US-001-05)
    remotes/configuration/            @getaudits/remote-configuration
    packages/ui-kit/                  @getaudits/ui-kit
    packages/host-contract/           @getaudits/host-contract (types, events, manifest schema, useHost)
    packages/dev-host/                stub host for standalone remote development
    tools/checks/                     check-size, check-federation
    tools/manifest/                   set-version, rollback, verify (local and S3 stores)
    e2e/                              Playwright tests and local stack launcher
  services/
    shared/                           getaudits_shared
    platform/                         getaudits_platform
    _template/                        template service
  infra/                              CDK app (Python)
  tools/                              check_templates.py, local stack scripts
.github/workflows/ (repo root)        one workflow per remote, service, host, infra
```

## Frontend

### Host (`web/host`)

- Routes: `/` (landing, first allowed module), `/login`, `/auth/callback`, `/:remote/*` (remote area), `/not-allowed`, `*` (not found).
- Roles and access: the menu and route guard use the entitlement from `GET /api/platform/me` (feature keys in `policies`, and `licenseType`). A remote entry in `remotes.json` lists `requires.anyFeature` and `requires.licences`; the host hides the item and the guard shows `/not-allowed` (AC-001-02).
- Auth: an `AuthProvider` interface with two implementations. `cognito` uses `oidc-client-ts` against the hosted UI (PKCE) and is loaded lazily after the sign-in redirect decision. `fake` (tests and local only) fetches tokens from the fake issuer. The build flag `VITE_AUTH` selects one; a CI check fails the production build if the `fake` code is present. Tokens stay in host memory; the session is restored with a refresh token held by `oidc-client-ts` in session storage (decision on storage left to implementation, noted in risks).
- Company switcher: lists `me.companies`; the selected company is held by the host. A change emits `company-changed`, and the remote area is re-mounted with `key={companyId}`, so remote state and caches reset (AC-001-01). The API client sends `X-Company-Id`.
- Remote loading: `fetch('/remotes.json', {cache:'no-store'})`, then `registerRemotes(list, {force:true})`, then `loadRemote('<name>/App')` wrapped in `React.lazy` and a `RemoteBoundary` (error panel with a retry button, keeps menu alive, FR-001-05).
- Exposed modules: none. Shared: `react`, `react-dom`, `react-router`, `@getaudits/ui-kit`, `@getaudits/host-contract`, all `singleton: true`.
- Budget: 180 KB gzip initial. Tactics if tight: lazy `oidc-client-ts`, ui-kit entry points split per component group, lazy-load the error panel. See risk R1.

Host federation config (from the trial): `federation({ name: 'host', remotes: {}, shared: { react: {singleton:true}, 'react-dom': {singleton:true}, 'react-router': {singleton:true}, '@getaudits/ui-kit': {singleton:true}, '@getaudits/host-contract': {singleton:true} } })`.

### Remote manifest (`/remotes.json`)

```
{ "schema": 1, "remotes": [ { "name": "configuration", "version": "1.0.0",
  "entry": "https://<origin>/remotes/configuration/1.0.0/mf-manifest.json",
  "label": "Configuration", "path": "configuration",
  "requires": { "anyFeature": ["feat:companies","feat:locations"], "licences": ["FULL"] } } ] }
```

Served `no-cache`. Versioned asset paths are immutable. `host-contract` exports a JSON Schema and a validator for this file.

### Remote `configuration` (`web/remotes/configuration`)

- Exposes `./App` (default export, renders nested routes `companies`, `locations`, with a list, a create dialog or page, an edit page, and an archive confirm).
- Roles: needs `feat:companies` or `feat:locations` actions; each screen checks the action keys from `useHost().entitlement` for buttons, and the server checks again.
- Config (from the trial): `federation({ name: 'configuration', filename: 'remoteEntry.js', exposes: {'./App': './src/App.tsx'}, manifest: true, shared: { react: {singleton:true, import:false}, 'react-dom': {...}, 'react-router': {...}, '@getaudits/ui-kit': {...}, '@getaudits/host-contract': {...} } })` with `base` set to the absolute assets URL from `REMOTE_BASE_URL` (`https://<origin>/remotes/configuration/<version>/`).
- Federation runtime copy (about 20 KB in the trial): tried in task T19 in this order: (1) add `@module-federation/runtime` to `shared` with `import:false` and share it from the host; (2) a build alias to a host-provided global; (3) fallback, accept the copy, because the measured remote (34 KB) still fits 50 KB. If the fallback is taken, `check-federation` reports it as a named warning with an allowlist entry and the decision goes in the implementation log. See risk R2. Outcome (T19, 18-12-2026): fallback (3) taken. Option 1 had no effect (the plugin's own runtime import does not go through `shared`); option 2 was assessed and not built, because it needs a shim over five runtime entry points tied to plugin internals. The remote is about 33 KB gzip with a 19.6 KB runtime copy.
- Size budget: 50 KB gzip (JS and CSS of the exposed module and its chunks, from `mf-manifest.json`).
- API client: generated by `@hey-api/openapi-ts` from `services/platform/openapi.json` into `src/api/generated` (committed). A thin adapter `src/api/client.ts` injects the host's `apiClient.fetch`. CI regenerates and fails on a diff.

### UI kit (`web/packages/ui-kit`)

Public exports (all typed):

| Export | Purpose |
|---|---|
| `ThemeProvider`, `useTheme`, `tokens.css` | Light and dark via `data-theme`; tokens modelled on portal-app `theme.css` (reference only; brand colours and font to be confirmed by the product owner) |
| `AppShell`, `Sidebar`, `Header`, `PageHeader` | Layout |
| `Button`, `IconButton`, `TextField`, `TextArea`, `SelectField`, `Checkbox`, `TagField`, `FormRow`, `FormErrors` | Form set, labelled, with error text tied by `aria-describedby` |
| `DataTable<T>` | Controlled: `columns`, `rows`, `page`, `size`, `total`, `sort`, `onChange`, `filters`, `loading`, `emptyState`, `rowActions`. The caller does the server query. |
| `FilterBar`, `Pagination`, `SearchBox` | Filters and paging |
| `Dialog`, `ConfirmDialog`, `ToastProvider`, `useToast` | Overlays with focus trap and Escape |
| `ErrorPanel`, `EmptyState`, `Spinner` | States |
| `DateTimeText({ value, timeZone })` | Formats a UTC instant in the given IANA zone and shows the zone name |

Tests: Vitest with Testing Library and `jest-axe` per component, a keyboard test per interactive component, and `tokens.contrast.test.ts` that computes WCAG ratios for token pairs in both themes (4.5 for text).

### Host contract (`web/packages/host-contract`)

```
type Session = { userId; name; tenantId; licenceType }
type CompanyRef = { id; name; code }
type Entitlement = { policies: Record<string, ...>; policyCapsules: Capsule[]; flags: ... }  // recorded shape
interface ApiClient { fetch(path: string, init?: RequestInit): Promise<Response> }  // attaches token and X-Company-Id
interface HostApi { session; company: CompanyRef; companies: CompanyRef[]; entitlement; apiClient; on<E extends keyof HostEvents>(e, handler): () => void }
type HostEvents = { 'company-changed': { companyId: string }; 'signed-out': {} }
useHost(): HostApi ; useCompany(): CompanyRef ; useCan(action: string): boolean
```

`useHost` reads a React context created in this package, which is a shared singleton, so host and remotes see the same context. Remotes receive no token (FR-001-01).

### Dev stub host (`web/packages/dev-host`)

A small Vite app. `pnpm --filter <remote> dev` starts it with a fake session, two fake companies, and an API client pointed at `VITE_API_BASE`. It imports the remote's `App` directly (A17).

## Backend

### Shared package (`services/shared`, `getaudits_shared`)

| Module | Public signatures |
|---|---|
| `ids` | `new_id() -> str` (uuid4 hex, 32 chars); `is_id(s) -> bool`; `normalize_id(s) -> str` (accepts 32 hex or dashed UUID, returns 32 hex or raises) |
| `settings` | `BaseServiceSettings` (pydantic settings): `database_url`, `region`, `cognito_issuer`, `cognito_client_id`, `jwks_url`, `log_level`; region has no default literal |
| `errors` | `ApiError(status, code, message, details=None)`; `install_error_handlers(app)`; body `{"error": {"code","message","details","requestId"}}` |
| `auth` | `Claims(sub, tenant_id, token_use, exp)`; `TokenVerifier(issuer, client_id, jwks_url)` with `verify(token) -> Claims`; FastAPI dependency `current_claims`. Checks signature, `iss`, `client_id`, `token_use == "access"`, expiry. |
| `db` | `validate_tenant_id(s) -> str` (32 hex or UUID, returns the 32 hex form); `tenant_transaction(pool, tenant_id)` async context manager that runs `BEGIN`, then `SET LOCAL app.tenant_id = '<validated literal>'`, yields a cursor, commits or rolls back; `make_pool(settings)` with `prepare_threshold=None`. `set_config` and plain `SET` are never used. |
| `entitlement` | `Capsule`, `Entitlement.from_capsules(list[Capsule])`; `allows_company(ent, company_id)`; `allows_location(ent, company_id, location_id)`; `allows_action(ent, feature, action)`; `visible_company_ids(ent, all_companies)` |
| `timeutil` | `utc_now()`; `ensure_utc(dt)` (rejects naive); `to_zone(dt, tz_name)`; `validate_timezone(name)` |
| `activity` | `write_activity(cur, *, tenant_id, user_id, action, entity_type, entity_id, before, after, request_id)` writes inside the caller's transaction |
| `pagination` | `Page[T]` model `{items,total,totalPages,page,size}`; `PageParams` (page from 1, size 1 to 100) |
| `testing` | `FakeIssuer` (RSA keys, JWKS endpoint, `mint(sub, tenant_id, **claims)`), `pg_url` and `tenant_factory` pytest fixtures; never imported by production code |

### Entitlement rules (union)

Each policy capsule (recorded fields `entityIds`, `departmentIds`, `locationIds`, `checklistIds`) is evaluated on its own. A user's entitlement is the union over the capsules of all their roles' policies.

- Company C is visible under a capsule if both `entityIds` and `locationIds` are empty, or C is in `entityIds`, or C holds a location listed in `locationIds`.
- Location L (in company C) is visible under a capsule if (`entityIds` empty or C in `entityIds`) and (`locationIds` empty or L in `locationIds`).
- An action is allowed if any capsule's policies grant that action key in that feature. The licence tier is a ceiling: the user's `licenseType` must be in the policy's tier set.
- On a target (a company or a location), the action and the scope must come from the same capsule. A policy of tier T is usable by users of tier T or higher (GUEST < LITE < FULL). Creating a location needs a capsule with no location limit that covers the company. (Added in implementation T8 to T10.)
- Custom policy `policy_payload` mirrors one recorded capsule plus the recorded `policies` map: `entityIds`, `departmentIds`, `locationIds`, `checklistIds`, `flags`, and `policies: {feature: {actionScopes: {action: {hierarchyPaths, tags, exactEntityIds, departments}}}}`. (Added in T8.)
- Department, checklist, tag and hierarchy path scopes are stored and returned but enforced by the modules that own that data (spec Business rules).

### Platform service (`services/platform`, `getaudits_platform`)

All routes sit under `/api/platform`. Every route except `/health` needs a bearer token. Error shape is the shared one.

| Endpoint | Request | Response | Notes |
|---|---|---|---|
| `GET /health` | none | `{status}` | no auth, no database |
| `GET /me` | none | `MeResponse`: `user` (id, name, email, phone, licenseType, roleIds, roleNames, tags, hierarchyNodeId), `tenant` (id, name, code), `companies[]` (entitled only), `entitlement` (`policyCapsules`, `policies`, `flags`, `actionPlanLimit`, `userFlags`) | the "who am I and what can I see" call |
| `GET /companies` | `page,size,search,name,code,status` (status default 1; 2 for the archived toggle) | `Page[CompanyOut]` | needs `company:portal:view`; filtered by entitlement |
| `POST /companies` | `CompanyIn{name, code?, description?}` | `CompanyOut` 201 | `company:portal:create`; 409 on duplicate code |
| `GET /companies/{id}` | | `CompanyOut` | 403 `out_of_scope` if not entitled |
| `PUT /companies/{id}` | `CompanyIn` | `CompanyOut` | `company:portal:edit` |
| `POST /companies/{id}/archive` | | `CompanyOut` | `company:portal:archive`; sets status 2 |
| `GET /locations` | `page,size,search,name,company_id,code,tags,address,status` | `Page[LocationOut]` | `location:portal:view`; entitlement filter; `X-Company-Id` header narrows further |
| `POST /locations` | `LocationIn{name, companyId, code?, tags[], street, city, state, postcode, country, latitude, longitude, timeZone, hierarchyNodeId}` | `LocationOut` 201 | `location:portal:create`; company must be entitled |
| `GET /locations/{id}`, `PUT /locations/{id}`, `POST /locations/{id}/archive` | | `LocationOut` | as above; direct request for a location outside scope is 403 `out_of_scope` (AC-001-08) |
| `GET /hierarchy-nodes` | `hierarchy_type?` | `list[HierarchyNodeOut]` | read-only, feeds the location form |

`X-Company-Id` naming a company outside the entitlement returns 403 `company_not_entitled`; a malformed value returns 400 `invalid_company_id`. Errors added in implementation: 403 `forbidden` when no policy grants the action, 403 `out_of_scope` when it is granted but not for that target, 404 `not_found` for an id of another tenant, 403 `unknown_user` or `user_inactive` when the token subject has no active user in the tenant, 422 `unknown_company`, `company_archived` or `unknown_hierarchy_node` on location writes, 409 `duplicate_code`. `/me` lists the companies the user's scopes cover (for the company switcher); list endpoints show rows covered by a capsule that also grants the view action. `actionPlanLimit` is null and `flags` and `userFlags` are empty in 001 (not stored yet). Archiving an archived record returns it unchanged and writes no log row. The export command has `--check` (file up to date) and `--against <old.json>` (breaking changes). Validation: latitude -90 to 90, longitude -180 to 180, `timeZone` a valid IANA name, `hierarchyNodeId` must exist in the tenant. OpenAPI is written to `services/platform/openapi.json` by `python -m getaudits_platform.export_openapi`; a snapshot test fails on any change not accompanied by an updated file, and a breaking-change check blocks removed fields or paths in the same major version.

### Database (schema `platform`)

Ids are `char(32)` with a check `~ '^[0-9a-f]{32}$'`. All timestamps are `timestamptz` UTC.

| Table | Columns (besides id, created_at, updated_at) | Notes |
|---|---|---|
| `tenants` | name, code (unique), storage_code, ref_code, status, auth_realm, seat_limits jsonb, deleted_at | RLS: `id = tenant setting` |
| `hierarchy_types` | tenant_id, type, name, is_analytics_spine, status | |
| `hierarchy_nodes` | tenant_id, hierarchy_type_id, hierarchy_level_id (null), parent_id, name, code, path, metadata jsonb, status, tags text[] | seed: "Global Root", code GLOBAL, path `/` |
| `companies` | tenant_id, name, code, description, status | unique (tenant_id, code) |
| `locations` | tenant_id, company_id, name, code, tags text[], street, city, state, postcode, country, latitude, longitude, time_zone, hierarchy_node_id, status | unique (tenant_id, code); index (tenant_id, company_id) |
| `users` | tenant_id, auth_subject (Cognito sub, unique per tenant), name, email, phone, status, tags text[], hierarchy_node_id, licence_type | |
| `roles` | tenant_id, hierarchy_node_id, name, description, is_system, status, licence_type | system roles reject update and archive in the service and by trigger |
| `policies` | tenant_id, name, description, licence_type, is_system, policy_payload jsonb, status | |
| `user_roles`, `role_policies` | tenant_id and the two ids | many to many |
| `code_counters` | tenant_id, kind, next_value | row lock per allocation |
| `activity_log` | tenant_id, user_id, at, action, entity_type, entity_id, before jsonb, after jsonb, request_id | append-only |

Migrations: Alembic in `services/platform/migrations`, version table in the `platform` schema. Migration 0001 creates roles and schema, 0002 tables, 0003 RLS and grants, 0004 activity log triggers. Migration 0005 (T11b, A22) adds `UNIQUE (tenant_id, id)` to each tenant table with an id and makes every foreign key between tenant tables composite, `(tenant_id, <column>) REFERENCES <parent> (tenant_id, id)`, so the database rejects a link to another tenant's row; only `tenant_id -> tenants (id)` stays single column. `test_tables_covered.py` fails on a new single-column foreign key between tenant tables. Two database roles: `platform_owner` (runs migrations, owns tables) and `platform_app` (runtime; `NOBYPASSRLS`, no `CREATE`, no ownership). Every tenant table has `ENABLE` and `FORCE ROW LEVEL SECURITY` with policy `USING (tenant_id = current_setting('app.tenant_id', true)) WITH CHECK (same)`; with the setting unset, no rows match. `platform_app` has `INSERT, SELECT` only on `activity_log`, plus a trigger that raises on `UPDATE` and `DELETE`. Time zone and `status` columns have check constraints.

Outbox events: none in 001 (no consumer yet). The table and publisher come with the first feature that needs one.

Request flow: verify token, `BEGIN`, `SET LOCAL app.tenant_id` from the `tenant_id` claim, load user by `auth_subject`, build entitlement, check action and scope, run the work and `write_activity`, commit. Implemented as `getaudits_platform.context.request_context` (one async context per request); `create_app(settings, token_verifier=, pool=)` opens and closes the pool in the app lifespan.

## AWS resources

Region comes from CDK context `region` (settings, not literal). Two environments, `dev` and `pilot`, as stage names in one app. Names are `getaudits-<env>-<stack>`. Resource sizes below are plan choices and costs are not verified.

| Stack | Resources |
|---|---|
| `base` (stateful, termination protection) | VPC with private subnets and one NAT gateway (the service must reach Cognito for signing keys); Aurora PostgreSQL Serverless v2 cluster (min 0.5 ACU) with master secret; Cognito user pool, app client (PKCE, no secret), hosted UI domain, pre token generation Lambda; private S3 bucket for web assets with CloudFront (origin access control); behaviours: default to host files, `/remotes/*` long cache (versioned paths), `/remotes.json` minimum TTL 0 and `no-cache`, `/api/platform/*` to the platform API |
| `platform` | Lambda container image with Lambda Web Adapter; HTTP API; its own RDS Proxy (own stack avoids a circular secret dependency) with the `platform_app` secret; migration function (same image, migration command) run by the pipeline before the new version goes live; alarms including `DatabaseConnectionsCurrentlySessionPinned` |

Deploy order: `base`, then `platform`, then host and remote assets. Host and remotes are static files in the bucket, not stacks.

## Pipelines (GitHub Actions, one workflow run as a DAG)

Changed 19-12-2026 (product owner: fewer builds, a DAG, free plan minutes): the seven per-area workflows were replaced by `.github/workflows/ci.yml`. A `changes` job checks the board links and decides once which areas changed (`tools/ci_changes.py`); each job below runs only for its area.

| Job | Runs when | Steps |
|---|---|---|
| `repo` | every pull request | guardrail scan, tools tests |
| `platform` | `services/platform/**`, `services/shared/**`, Python lock files | ruff, pytest against Postgres, OpenAPI file up to date and no breaking change; image build only when the Dockerfile or dependencies change |
| `web` | any web package or root web setting | one install; lint and test of the changed packages and their dependents (pnpm package graph); build in dependency order, always including host and configuration; API client drift check; first-load budget |
| `infra` | `infra/**` | pytest assertions, `cdk synth` for both stages |
| `templates` | template folders | copies templates and runs their tests (AC-001-10) |
| `e2e` | host, configuration, shared web packages, platform | after `platform` and `web` pass: the end to end specs |
| `gate` | pull requests | the one result to watch; then the automatic merge |
| `deploy-platform`, `deploy-host`, `deploy-configuration` | push to `main`, AWS set up, area changed, after `e2e` | as before: migration function then API image; host files and page shell; versioned remote folder, `manifest verify`, `manifest set-version`, `/remotes.json` invalidation (environment `dev`, approval) |

Drafts and pushes to `main` run nothing until deploys exist; the review bot runs only with `REVIEW_BOT=on`.

Rollback of a remote: `manifest set-version configuration <previous>` (or the `rollback` shortcut), which rewrites only the manifest entry (FR-001-18). The tool refuses a version whose assets do not exist (business rule). Writes use a conditional write on the manifest object's ETag to avoid lost updates.

## Local development

- `docker compose up -d` starts Postgres 16. Tests read `GETAUDITS_TEST_DATABASE_URL`; a local Postgres install works the same way.
- `uv run pytest` in `services/shared` and `services/platform`; the fixtures create a fresh database, run Alembic, and make two tenants.
- The fake issuer runs in-process in tests and as `python -m getaudits_shared.testing.fake_issuer` for the end to end stack.
- `pnpm e2e` builds the host (fake sign-in) and two versions of the configuration remote, recreates a seeded database in the compose Postgres, then starts the fake issuer, the platform service (uvicorn) and one local gateway, and runs Playwright. The gateway replaces `vite preview` (T24): it gives the browser one origin laid out like CloudFront (`/api/*`, `/issuer/*`, `/remotes.json`, `/remotes/<name>/<version>/`, host files), so the rollback spec can use the real manifest tool against a store shaped like the web bucket. Postgres must already be running (`docker compose up -d`).
- Checks that need AWS and are not run by the implementer: any `cdk deploy`, real Cognito sign-in, CloudFront cache behaviour, RDS Proxy pinning metric, real-phone size check. `cdk synth` and the CDK assertion tests run locally.

## Test plan

| AC | Type | Test file | Data setup | Expected |
|---|---|---|---|---|
| AC-001-01 | unit and e2e | `web/host/src/session/CompanyProvider.test.tsx`; `web/e2e/tests/company-switch.spec.ts` | user with two companies, each with a distinct location | after switching, the remote shows only the new company's rows; first company's names absent from the DOM |
| AC-001-02 | unit and e2e | `web/host/src/menu/menu.test.ts`; `web/e2e/tests/menu-role.spec.ts` | Auditor (LITE) user without the configuration features | no Configuration menu item; `/configuration` shows "not allowed" |
| AC-001-03 | unit and e2e | `web/host/src/remotes/RemoteBoundary.test.tsx`; `web/e2e/tests/remote-failure.spec.ts` | remotes.json entry pointing at a 500 URL; a second case where the remote throws on render | error panel in the remote area; menu and company switcher work |
| AC-001-04 | unit and e2e | `web/tools/manifest/tests/rollback.test.ts`; `web/e2e/tests/rollback.spec.ts` | two built versions of the remote in a local store | after `rollback`, reload serves v1 and host files are unchanged (hash compare); refusing a missing version |
| AC-001-05 | unit | `web/tools/checks/tests/duplicate-react.test.ts` | a fixture remote built with `import:true` for react | check exits non-zero and the message names `react` |
| AC-001-06 | unit | `web/tools/checks/tests/size.test.ts` | fixture dist directories, one over budget | exits non-zero and prints size against budget for each bundle |
| AC-001-07 | integration | `services/platform/tests/test_rls_isolation.py` and `test_tables_covered.py` | tenants A and B with rows in every tenant table | A's token sees none of B's rows through the API and through `platform_app` SQL; a table lacking RLS or lacking a test entry fails `test_tables_covered` |
| AC-001-08 | integration | `services/platform/tests/test_location_scope.py` | user with a capsule `locationIds=[L1]`; L2 in the same company | list returns L1 only; `GET` and `PUT` of L2 return 403 `out_of_scope`; union case with a second capsule granting L2 |
| AC-001-09 | integration | `services/platform/tests/test_activity_log.py` | create company and location as a user | log row holds user id, time, tenant, `after` values; update and archive rows hold `before` and `after`; app role cannot `UPDATE` or `DELETE` the log |
| AC-001-10 | integration | `tools/tests/test_templates.py` | copy `web/remotes/_template` and `services/_template` to a temp folder, rename | install, test and build commands from the README pass |

Other tests that back the plan: `getaudits_shared` unit tests (ids, `validate_tenant_id` accepts 32 hex and UUID and rejects injection strings, time zones, errors, union rules, token verification with the fake issuer including expired, wrong issuer and wrong client); `test_no_pinning.py` (no `set_config` in the source, `pg_prepared_statements` empty after a request); `test_openapi_snapshot.py`; CDK assertion tests (`infra/tests`); a region test that fails on any hard-coded AWS region literal in `infra/` and `services/`.

## Risks

| # | Risk | Mitigation or fallback |
|---|---|---|
| R1 | Host budget: the trial host was 170 KB before auth, UI kit and shell code; 180 KB may not hold. | Lazy-load the Cognito library and heavy kit parts; per-group kit entry points; `check-size` runs on every host build from T16 so growth is seen early. If still over, product owner raises the host budget or the shell moves less code into the first load. |
| R2 | Remotes may not be able to drop the federation runtime copy (about 20 KB). | Try shared runtime, then alias; else accept the copy (remote measured 34 KB of 50) as a named, allowlisted exception, and tell the product owner. |
| R3 | Duplicate-React check relies on the `_virtual_mf-localSharedImportMap*.js` file name and `import:!1` form, which can change in a plugin update. | Pin 1.26.1 exactly; the check fails closed (fails if the file is missing); the second check scans chunks for the react package marker. |
| R4 | Only one remote was tried. Several remotes, version skew and dev mode are unverified. | Plan covers one remote; template remote tested alongside it in e2e; log findings. |
| R5 | Prepared statements or a stray `SET` would pin RDS Proxy connections. | `prepare_threshold=None`, source scan test, pinned-connection alarm in CDK. Real behaviour needs AWS and is checked by the product owner after deploy. |
| R6 | NAT gateway adds fixed cost; the service needs it only for signing keys. | Accepted for the pilot; later option is an API Gateway JWT authorizer. Cost not verified. |
| R7 | The `tenant_id` token claim relies on a pre token generation trigger that customises access tokens; trigger version and tier availability were not verified. | Test issuer mints the same claim; if unavailable, fall back to the ID token. Real check is AWS-only. |
| R8 | Entitlement rule A6 (empty means all) is a guess. A wrong guess either over-exposes or locks out. | Product owner confirms; the rule lives in one function with a table of test cases. |
| R9 | Token storage in the browser (session storage versus memory) is a security trade-off not researched. | Default to memory plus refresh through the hosted UI session; revisit with a security review. This is not an attestation of any standard. |
| R10 | Absolute `base` for remotes needs the CloudFront origin known at build time. | Origin is a build setting; `base` stack deploys first and prints it. |
| R11 | Fake auth code reaching production. | `VITE_AUTH` build flag, dead-code removal, CI grep check on production bundles. |
| R12 | Archive and restore semantics, company fields and tags are provisional (screens not recorded). | Listed as assumptions A7 to A9; the OpenAPI snapshot makes later changes visible. |

## Traceability

| FR | Tasks | Tests |
|---|---|---|
| FR-001-01 | T16, T28 | `web/host/src/auth/auth.test.ts`; `test_auth.py` |
| FR-001-02 | T16 | `CompanyProvider.test.tsx`; e2e company-switch |
| FR-001-03 | T17 | `menu.test.ts` |
| FR-001-04 | T15, T17, T22 | `remotes.test.ts`; manifest schema test |
| FR-001-05 | T17 | `RemoteBoundary.test.tsx`; e2e remote-failure |
| FR-001-06 | T15, T16 | `events.test.ts` |
| FR-001-07 | T19, T23 | `duplicate-react.test.ts` |
| FR-001-08 | T12, T13, T14 | component tests, axe, contrast test |
| FR-001-09 | T18 | `dev-host.test.tsx`; template tests |
| FR-001-10 | T9, T10, T20, T21 | platform API tests; remote screen tests; e2e |
| FR-001-11 | T6, T8, T9, T10 | `test_me.py`; `test_system_roles.py` |
| FR-001-12 | T2, T3, T4, T6 | shared unit tests |
| FR-001-13 | T6, T7 | `test_rls_isolation.py`; `test_roles_no_bypass.py` |
| FR-001-14 | T11, T19 | `test_openapi_snapshot.py`; client drift check |
| FR-001-15 | T6, T9, T10 | `test_activity_log.py` |
| FR-001-16 | T27, T28 | `infra/tests` assertions; `cdk synth` |
| FR-001-17 | T22, T26 | manifest tests; workflow lint |
| FR-001-18 | T22 | `rollback.test.ts` |
| FR-001-19 | T23, T26 | `size.test.ts` |
| FR-001-20 | T26, T28 | workflow lint; migration function assertions |

Deferred or partly met: none of the 20 FRs is dropped. Parts that wait: real AWS deploy of FR-001-16, 17 and 20 (product owner), the real-phone size validation behind FR-001-19, and enforcement of department, checklist, tag and hierarchy scopes (owning modules).
