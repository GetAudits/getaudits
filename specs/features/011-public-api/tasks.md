# 011. Tasks

RPI phase 2 output. Follow in order; one pull request per task or small group; every task test first. Builds after 007 and 009 group 7.

Board: feature #333; tasks T1 to T13 are #334 to #346 in order.

## Group 1: keys and access

| # | Task | FR / AC | Files | Done when | Status |
|---|---|---|---|---|---|
| T1 | Check research R2 and R3 against AWS documentation and settle A6; platform migration `api_keys`; key create, list, rotate, revoke API (configuration full access); catalogue rows (A2) | FR-011-01, 02, 04, AC-011-05 | `services/platform/*`, `services/shared/*`, plan.md A6 | migrations up and down; cross-tenant test; secret returned once; rotation window works | done |
| T2 | Platform `authorizer_app.py`: key lookup, status and expiry, grant with key actor (A3), last used (A5) | FR-011-03, 04, AC-011-05 | `services/platform/*`, `services/shared/access_grant.py`, tests | revoked and expired keys refused; grant actions match permissions | done |
| T3 | Shared public conventions: `create_public_app`, cursor (A8), idempotency helper (A7), error mapping, camel case base model (A9) | FR-011-06 to 10, AC-011-04 | `services/shared/*`, tests | unit tests pass | done |

## Group 2: data sync

| # | Task | FR / AC | Files | Done when | Status |
|---|---|---|---|---|---|
| T4 | `external_id` migration (A10); locations put, get, list, batch | FR-011-16, AC-011-02 | `services/platform/*` | AC-011-02 at service level; batch reports per row | todo |
| T5 | Users (invitation, seats, archive) and departments; external id link | FR-011-17 to 19, AC-011-03 | `services/platform/*` | AC-011-03 at service level | todo |

## Group 3: reporting, actions, schedules

| # | Task | FR / AC | Files | Done when | Status |
|---|---|---|---|---|---|
| T6 | Audits public routes: list with filters and `updatedSince` (A11), one audit with answers | FR-011-12, 13, AC-011-01 | `services/audits/*` | AC-011-01; no file contents or signatures in answers | todo |
| T7 | Analytics public routes: action reporting, schedule completion | FR-011-14, 15 | `services/analytics/*` | figures match the 007 dashboard queries | todo |
| T8 | Actions public routes: create with routing and notifications, list, get, comment; `external_reference`; idempotency table | FR-011-20, 21, AC-011-04 | `services/actions/*` | AC-011-04 | todo |
| T9 | Schedules public routes: create, update, archive, list, get, occurrences; idempotency table | FR-011-22, 23 | `services/schedules/*` | same checks as the product routes | todo |

## Group 4: delivery

| # | Task | FR / AC | Files | Done when | Status |
|---|---|---|---|---|---|
| T10 | Infra stack `public-api` (plan AWS resources); public handlers per service; CI deploy job wiring, off until AWS is set up | FR-011-05, AC-011-06 | `infra/*`, `.github/workflows/ci.yml` | synth and template tests pass | todo |
| T11 | Configuration remote: API keys page (list, create with secret once, rotate, revoke, limits shown) | FR-011-01, 05, AC-011-09 | `web/remotes/configuration/*` | tests and accessibility check pass; size budget kept | todo |
| T12 | `tools/public_openapi.py`, `docs/public-api/openapi.json`, contract test (A12); in-product reference page; local gateway `/v1` (A13); end-to-end spec | FR-011-11, AC-011-07, 08 | `tools/*`, `docs/*`, `web/e2e/*` | e2e passes; contract test fails on a removed field | todo |
| T13 | README "Public API" section and runbook steps (keys, limits, rotation) | FR-011-06 | `README.md`, `docs/runbook.md` | docs tests pass | todo |

## Implementation log

- 20-12-2026: spec, research, plan and tasks written together (constitution amendment 1); board issues #334 to #346 created under #333.
- 21-12-2026, T1 done. Evidence: research R2 and R3 checked against the AWS API Gateway developer guide (usage plans are a REST API feature and best effort; API key source `AUTHORIZER` with `usageIdentifierKey`), recorded in research.md; plan A6 settled. Deviation: plan A5 cached authorizer results for 60 seconds, which would let a revoked key work for up to a minute against FR-011-01 ("Revoke stops it at once"); caching is now off (A5 updated). FR-011-05 now says the limits are best effort. Platform migration 0011 `api_keys` (hashes only, global prefix index for the authorizer, name unique among keys not revoked, forced row-level security, tenant foreign key to the creator); `getaudits_platform/api_keys.py` (key format A1, hashing, permission to action map A2, gateway key registration A6 with cleanup when the plan step fails); routes `GET /api-keys`, `POST /api-keys`, `POST /api-keys/{id}/rotate`, `POST /api-keys/{id}/revoke` under the new catalogue row `feat:api_keys` (configuration, Full only); activity log without secrets or hashes; at most 20 active keys per tenant under an advisory lock. `test_api_keys_unit.py` 8 passed, `test_api_keys_api.py` 10 passed; platform suite 447 passed; RLS, foreign key and table coverage lists updated. Platform OpenAPI exported and the remotes' platform clients regenerated.
- 21-12-2026, T2 done. Evidence: platform migration 0012 adds `platform.api_key_lookup(prefix)`, a security definer function owned by the no-login role `platform_keys` that may read only the key columns the authorizer needs (the actions reminder pattern), because the authorizer finds a key before it knows the tenant. `getaudits_platform/authorizer.py` checks the bearer key's format, hash (or the previous hash inside the rotation window), revocation, expiry and the tenant's status, writes last use at most once a minute, and answers Allow with a 5 minute grant for the service that owns the path (permissions as feature actions, companies and locations as scope, `actor_kind` `api_key`, actor name "API key: <name>") and the usage plan key; every refusal is a Deny with a reason. Shared `GrantClaims` gains `actor_kind` (left off the wire for people, so their grants are unchanged) and `GrantVerifier.verify_api_key`; a key's grant is refused where a person's is expected. Deviations: the entry point is `authorizer_main:app` with the factory in `authorizer_app.py` (the `main.py` pattern, so tests can import the factory), not `authorizer_app.handler`; a Deny would reach the client as 403, so T10 sets the gateway's access denied response to 401 with the GetAudits error shape (plan A5). `test_authorizer.py` 14 passed; shared 324 passed; platform and shared suites 785 passed.
- 21-12-2026, T3 done. Evidence: `services/shared/src/getaudits_shared/public_api.py`: `create_public_app` (routers under `/v1`, the shared error shape, pool, clock and grant verifier on `app.state`, no served OpenAPI page since T12 builds the reference from `app.openapi()`); `key_grant` (only an API key's grant) and `require_action` (403 `forbidden`); cursor paging (`limit` 1 to 200, default 50; `encode_cursor`, `decode_cursor` with 400 `invalid_cursor`; `CursorPage.build` reads one extra row to know whether a next page exists); `Idempotency` with `idempotency_for(schema)` (header checked, 400 `invalid_idempotency_key`; request hash over method, path and canonical JSON; a transaction advisory lock per key so a concurrent repeat waits and then gets the first answer; 409 `idempotency_key_reused`; a key is free again after 24 hours), `idempotency_table_sql(schema)` for each service's migration (forced row-level security) and `sweep_idempotency` for the daily sweeper; `PublicModel` and `PublicInput` (camel case; inputs refuse unknown fields). Tests: `services/shared/tests/test_public_api.py`, 27 cases, including AC-011-04's repeat-with-the-same-key at helper level against Postgres; shared suite 349 passed.
- 21-12-2026, T3 deviation: public request bodies refuse unknown fields (422 `validation_error`), so a misspelt optional field is reported rather than silently dropped; plan A9 updated. Adding a field in v1 stays additive, because clients only send fields the version documents.
