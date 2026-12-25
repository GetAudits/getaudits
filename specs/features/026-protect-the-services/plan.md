# 026. Plan

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1) |
| Spec | [spec.md](spec.md) |

## Constitution check

| Article | Complies | Notes |
|---|---|---|
| 1 Spec before code | Yes | This spec, research, plan and tasks |
| 2 Tenant isolation | Yes | `platform.sign_in_failures` belongs to no tenant (the account may not exist); it is reached only through one narrow function and holds scrambled values |
| 3 Server-side access | Yes | The guard is added in front of the existing token and rights checks and replaces none |
| 4 Nothing deleted | Yes | Only refused uploads are removed, before they become a record |
| 5 Activity log | Yes | Nothing a person creates changes |
| 8 Report, never certify | Yes | The spec says what the feature does not do |

## Parts

| Part | Where | What |
|---|---|---|
| Guard | `services/shared/src/getaudits_shared/edge.py` | ASGI middleware, installed by every service's `app.py`; rules from `GETAUDITS_EDGE_SECRET`, `GETAUDITS_EDGE_ORIGIN`, `GETAUDITS_EDGE_PER_MINUTE` |
| File checks | `services/shared/src/getaudits_shared/filecheck.py` | One check used by the six upload routes; standard library only |
| Sign-in limit | platform migration 0022, `sign_in_limits.py`, `routes/sign_in.py` | A table and a `SECURITY DEFINER` function that counts and adds |
| Site | `deploy/terraform/dev/web.tf` | Secret header to each API, a function that writes the visitor's address, a stricter content security policy |
| Services | `deploy/terraform/dev/services.tf`, module `service` | The three settings on each API function; throttling on each gateway |
| Local | `tools/local-stack.py`, `web/e2e/stack/gateway.mjs` | The same headers and policy, so browser tests run with the guard on |

## Rollout

The site must send the header before the services ask for it. First apply with `edge_guard=false`, then apply again without it. Rolling back is `edge_guard=false`.

No new packages.

## Assumptions

| Assumption | Status |
|---|---|
| Our own code rather than AWS WAF or GuardDuty | Decided (product owner, 25-12-2026) |
| Limits: 600 a minute, 20 and 60 per 15 minutes | Decided, open for review |
