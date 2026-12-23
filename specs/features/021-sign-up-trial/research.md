# 021. Research

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1) |
| Spec | [spec.md](spec.md) |

## R1. How a tenant is created today

`services/platform/src/getaudits_platform/provision.py` (013) creates the tenant, calls `platform.seed_tenant_defaults`, makes the Owner's user row with a Full licence at the root node, the Owner role and the first company coded `<code>-CO-00001` with its activity log row, all in one transaction, and sends the Cognito invite last so a failed invite keeps nothing. It runs as the owner connection in the migrate function, because the API's `platform_app` role cannot insert into `platform.tenants` and `seed_tenant_defaults` has no grant to it (`migrations/versions/0004_triggers_and_seed.py`, `0010_get_started.py`).

## R2. Routes without a token

`routes/sign_in.py` already answers without a token (`GET /sign-in/{tenantCode}`, `POST /sign-in/password`): the token check is per route in the app (`getaudits_shared/auth.py`), and the HTTP API sends every `/api/platform/*` path to the function with no gateway authorizer (`deploy/terraform/modules/service/main.tf`). Migration `0017_sign_in.py` gives a narrow `SECURITY DEFINER` function for what those routes must read across tenants. So a sign-up route needs no infrastructure change: a definer function can create the tenant, and the rest runs as `platform_app` under row-level security once `app.tenant_id` is set.

## R3. Plans and the read only state

`platform.tenant_plans` holds one row per tenant: `plan_code`, `cycle`, `expires_at`, `source` (`provider` or `support`), `payment_state` (`0016_billing.py`). `billing.read_only` makes a tenant read only seven days after `expires_at` (A20), and `renewal_notice` writes the header notice the host shows (`HostShell.tsx`). Licence limits are rows in `platform.licence_seats` (`billing.set_seats`). Billing's page shows `planName` from the service, so a trial's name comes from the service with no remote change.

## R4. Email ownership

The Cognito invite (`identity.invite`) emails a temporary password; signing in with it, then setting a new one, is the existing first sign-in (013 T9). So a sign-up with someone else's email gives the signer nothing.

## R5. The address a request comes from

The API runs under uvicorn behind the Lambda Web Adapter (`services/platform/Dockerfile`), so `request.client.host` is the adapter, not the visitor. In dev, `/api/<service>/*` reaches the HTTP API through CloudFront with the managed `AllViewerExceptHostHeader` origin request policy (`deploy/terraform/dev/web.tf`). CloudFront can pass the visitor's address as `CloudFront-Viewer-Address`; whether this policy forwards it is not confirmed from the code, so plan A3 reads that header first, then the first `X-Forwarded-For` entry, and falls back to one shared bucket. The per-address limit is a soft guard; the daily cap and one trial per email hold whatever the header says. Only a keyed hash of the address is stored, keyed like the mobile codes (`mobile_codes._hash`).
