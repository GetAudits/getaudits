# 011. Plan

RPI phase 2. Reads spec.md and research.md. No code.

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1); assumptions below are Decided by that merge unless marked otherwise |
| Feature | 011 Public API |
| Inputs | spec.md, research.md, constitution.md, architecture-decisions.md, 001 to 009 plans |

## Summary

One public address, `/v1`, served by a new API Gateway REST API. A platform Lambda authorizer checks the bearer key, applies the key's usage plan and mints a 5 minute access grant (ADR-005) for the target service. Each service adds a `public` router to its existing app, mounted only in its public function, so a service still reads only its own schema. Keys are managed in the configuration remote beside the 009 webhooks.

## Assumptions

| # | Assumption | Status |
|---|---|---|
| A1 | Key format `ga_<8 char prefix>_<43 char secret>` (32 random bytes, URL-safe base64); stored as prefix plus SHA-256 of the whole key; constant-time compare. | Decided |
| A2 | Permissions map to grant actions: `reporting:read` gives `audit:api:read`, `action:api:read`, `analytics:api:read`; `locations:write` gives `location:api:write`; `users:write` gives `user:api:write`; `departments:write` gives `department:api:write`; `actions:read` and `actions:write` give `action:api:read` and `action:api:write`; `schedules:read` and `schedules:write` the same for `schedule`. The actions sit on each entity's existing feature row (`feat:audits`, `feat:actions`, `feat:analytics`, `feat:locations`, `feat:users`, `feat:departments`, `feat:schedules`; `ENTITY_FEATURES` in `authorizer.py`), so services check a key's grant the way they check a person's; the keys page itself is the catalogue row `feat:api_keys`, licence tier Full (changed in T1; there is no `feat:public_api` row). | Decided |
| A3 | The grant for a key carries `sub` = the key id, `actor_kind` = `api_key` and `actor_name`; activity logs write "API key: <name>". Shared `Grant` gains `actor_kind` (default `user`) so existing grants are unchanged. | Decided |
| A4 | Public routers live in each service under `routes/public/` and are mounted by `public_app.py` (`create_public_app`); the host-facing app never mounts them. Same container image, a new Lambda handler per service. | Decided |
| A5 | The authorizer runs as a platform function (`authorizer_main:app`, factory in `authorizer_app.py`, logic in `authorizer.py`), a REQUEST authorizer that answers a Deny with a reason for every refused key; the gateway's access denied response is set to 401 with the GetAudits error shape (T10), since a Deny would otherwise reach the client as 403. Gateway authorizer result caching is off (TTL 0), so a revoked key is refused on its next request (FR-011-01 "Revoke stops it at once"; changed in T1 from a 60 second cache, which would have let a revoked key work for up to a minute). It records `last_used_at` at most once a minute per key. | Decided (changed in T1) |
| A6 | Usage plans (research R2, R3, confirmed in T1): one default plan (10 per second, burst 20, 100,000 per day) on the REST API with API key source `AUTHORIZER`. On key create the platform creates a gateway API key whose value is the SHA-256 hex of the key id (64 characters, inside the 20 to 128 allowed) and adds it to the plan; the authorizer returns the same value as `usageIdentifierKey`, so the secret never reaches the gateway. Revoke disables the gateway key. Gateway keys only count usage: access is decided by the authorizer, as AWS advises. AWS applies plan limits on a best-effort basis, so they protect the service but are not a billing guarantee; the keys page says so. With no usage plan configured (local stack, tests) the platform skips the gateway step. The platform names the plan (`GETAUDITS_PUBLIC_API_USAGE_PLAN` = `getaudits-<stage>-public`) and looks its id up once, so the platform stack needs no reference to the public-api stack (changed in T10). Refusals at the limit answer 429 with `Retry-After` (1 second for the rate, 3600 for the daily quota; T11). | Decided (T1, T10) |
| A7 | Idempotency: shared helper stores (key id, Idempotency-Key, SHA-256 of method, path and body, status, response) for 24 hours in the owning service's `idempotency_records`; a different body with the same key returns 409 `idempotency_key_reused`. A daily sweep deletes expired rows (existing sweeper pattern). | Decided |
| A8 | Cursor = URL-safe base64 of (sort value, id), signed with nothing (it carries no secret); invalid cursors return 400 `invalid_cursor`. | Decided |
| A9 | Public models are separate pydantic models with camel case aliases, so internal model changes never break v1. Request bodies refuse unknown fields (422), so a misspelt field is reported (T3). | Decided |
| A10 | `external_id` columns (up to 100 visible characters other than "/", so an id is one path segment; unique per tenant where not null) on platform locations, users and departments; batch upserts run each row in its own savepoint inside one transaction and report per row; a write takes a transaction lock on the external id, so two puts at once cannot both create. Key changes write `activity_log.user_name` "API key: <name>" (migration 0013, T4). | Decided (changed in T4) |
| A11 | Reporting `updatedSince` uses each row's `updated_at`; for audits and actions the existing `audits_updated` and `actions_updated` indexes on (tenant_id, updated_at DESC) serve it (audits 0003 added a duplicate; 0004 drops it). Action reporting reads analytics `action_facts`, so `updatedSince` there is on `changed_at`; analytics 0004 indexes `(tenant_id, changed_at)` and `(tenant_id, raised_at DESC, action_id DESC)` for its paging. | Decided |
| A12 | The merged public OpenAPI document is built by `tools/public_openapi.py` from each service's public app and committed as `docs/public-api/openapi.json`; the contract test uses the existing `getaudits_shared.openapi_export.breaking_changes` (there is no `tools/check_openapi.py`) and the repo CI job refuses removals and renames against the base branch. The tool also writes the same bytes into the platform package, which serves them at `GET /v1/openapi.json` (no key; the gateway sends that one path to the platform public function without the authorizer) and to the keys page at `GET /api/platform/api-keys/reference`. FastAPI's own 422 schema is replaced by the GetAudits error shape and shared 401, 403, 404, 422 and 429 answers. (Changed in T12.) | Decided (T12) |
| A13 | Local stack: `tools/local-stack.py public` runs the real authorizer app and the five public apps in one process (port 8740), each with its own service's settings; the e2e gateway asks the authorizer at `/events`, answers a refusal as 401 with its reason, and passes the grant on, as API Gateway does. Usage plan limits are not applied locally. (Changed in T12: the real authorizer instead of an equivalent.) | Decided (T12) |
| A14 | No new packages. | Decided |
| A15 | A key sends schedule ids only, so the schedules public function resolves them as the product's screen does (004 plan A6): locations and active people from the platform internal function (`locations`, `recipients`) and published checklists from a new audits internal operation `checklists` (audits keeps the checklist copies from `checklist.changed`). The key's `schedule:api:*` actions are read as the product's schedule actions with `others`, so the 004 checks, generation, edit and archive code runs unchanged. T10 grants the schedules public function invoke rights on the platform and audits internal functions. | Decided |

## Constitution check

| Article | How |
|---|---|
| 1 Spec first | This folder. |
| 2 Tenant isolation | Every public route runs in `tenant_transaction` with the grant's tenant; cross-tenant tests for every endpoint (AC-011-07). |
| 3 Entitlement on the server | Grants carry key permissions as actions; routes check them as today. |
| 4 Archive, never delete | Sync archives on `active: false`; keys are revoked, not deleted. |
| 5 Activity log | Every API change logs with the key as actor (A3). |
| 6 Contracts | Public OpenAPI is versioned and contract-tested (A12). |
| 7 Budgets | Configuration remote: API keys page lazy loaded, 30 KB budget. |

## AWS resources

New stack `public-api`: REST API (regional) with a Lambda REQUEST authorizer (platform image, `authorizer_main:app` behind the Lambda Web Adapter, result caching off; plan A5), a default usage plan, and one Lambda integration per service public handler; access logs and 5xx and throttle alarms. Synth and template tests only.

## Test plan

| Level | What |
|---|---|
| Unit | key format and hashing; permission to action mapping; cursor encode and decode; idempotency helper |
| Service | each public endpoint with a key grant: allowed, 403 without the permission, 404 for another tenant, paging, idempotency, activity log actor |
| Infra | template tests: REST API, authorizer, usage plan, key source AUTHORIZER, integrations, alarms |
| Web | API keys page: create shows secret once, rotate, revoke, accessibility |
| End to end | create key in the page, call `/v1/locations/{externalId}` and `/v1/audits` through the local gateway, revoke, call again gets 401 |

## Risks

| Risk | Mitigation |
|---|---|
| Usage plan facts differ from research (A6) | T1 checks AWS documentation first; fallback is per key counting in the authorizer with a DynamoDB counter, recorded as a plan change |
| Leaked key | Shown once, hashed, revocable at once, prefix visible to find it, expiry option |
| Public routes reach internal fields | Separate public models (A9); contract test (A12) |

## Traceability

| FR | Task |
|---|---|
| FR-011-01 to 05 | T1, T2, T10, T11 |
| FR-011-06 to 11 | T3, T12 |
| FR-011-12, 13 | T6 |
| FR-011-14, 15 | T7 |
| FR-011-16 to 19 | T4, T5 |
| FR-011-20, 21 | T8 |
| FR-011-22, 23 | T9 |
