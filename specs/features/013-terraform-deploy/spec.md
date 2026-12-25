# 013. Deploy on Terraform: the dev stage, CI/CD over OIDC, and tenant provisioning

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1); open questions take the recommended option and are listed in Decisions for the product owner's later review |
| Phase | 7 |
| Depends on | 001 (CI and CD pipeline), ADR-006 (Terraform) |
| Business spec | Product owner, 21-12-2026: "now i want this product deployable", "use terraform", "use github package and oicd". 22-12-2026: the live sign-in page failed with no Cognito settings; "instead of Cognito login, build our own login page and integrate". |
| Rules used | none |
| Remote / service | `deploy/terraform/dev`, `cd/`, `.github/workflows/ci.yml`, `web/host` (build settings), `services/platform` (provisioning) |

## Why

The product must run in a real AWS account, be deployed by the pipeline on every merge, and be usable from its first minute. The CDK stacks could not deploy to a free plan account, so ADR-006 moved the infrastructure to Terraform. A fresh stage also has no tenant and no user, and its database is reachable only from inside the stage's network, so an operator needs a safe way to create the first tenant and its Owner.

## Users and goals

| Persona | Goal |
|---|---|
| Product owner | A working dev site at its CloudFront address, deployed from `main` without stored AWS keys |
| Operator | Create a tenant and its first Owner in a fresh stage with one command |
| Owner | Receive an invite, sign in at the site and invite everyone else |

## Functional requirements

- **FR-013-01** The dev stage is described in Terraform under `deploy/terraform/dev`: network, database, Cognito, CloudFront and the web bucket, ECR, the event bus, and every service. Applying it from a machine goes through `cd/tf-dev.sh`, which proves the account and applies only a saved plan that deletes or replaces nothing.
- **FR-013-02** GitHub Actions deploys from `main` by assuming a deploy role over OIDC; no AWS key is stored in GitHub. The role trusts only this repository's `dev` environment, which allows deployments from `main` only.
- **FR-013-03** The deployed host is built with the stage's Cognito authority, web client id and logout address, taken from Terraform outputs through repository variables.
- **FR-013-04** An operator creates a tenant and its first Owner by invoking the platform migration function with a `provision-tenant` event (tenant name, code, Owner email and names). The tenant, its defaults (system roles and policies, hierarchy root), its first company (named after the tenant, code `<tenant>-CO-00001`, because the host admits nobody without a company in scope), the Owner's user row (Owner role, full licence, `is_owner`) and the Owner's Cognito invite are one unit: a failed invite keeps nothing.
- **FR-013-06** People sign in with email and password on GetAudits' own page, not the Cognito hosted UI. The platform checks the password with Cognito's admin password flow (`POST /sign-in/password`, no token needed) and returns the tokens, which the host keeps like a mobile code sign-in's. A wrong email and a wrong password answer the same; the pre-authentication trigger's refusal (organisation rules, lockout, expiry) is shown in its own words.
- **FR-013-07** An invited person whose password is temporary is asked for their own password on the same page (`POST /sign-in/password/new` with the session the first answer gave), then signed in.
- **FR-013-07a** (product owner, 25-12-2026) A page refresh or a new tab stays signed in: each sign-in keeps its refresh token in a cookie page scripts cannot read, and `POST /sign-in/refresh` answers new tokens for it. Signing out (`POST /sign-in/end`) revokes it, in every tab.
- **FR-013-07b** (product owner, 25-12-2026) A person is signed out after 15 minutes without activity in any tab, with a warning a minute before. The Owner changes the limit in Governance, Sign-in: 5, 15 or 30 minutes, 1, 4 or 8 hours. The host applies it in the browser.
- **FR-013-05** A tenant code that already exists is refused (`tenant_exists`) without inviting anyone. Invalid input is refused (`invalid`); an unknown action is refused; an event without an action still migrates, as before.

## Acceptance criteria

- **AC-013-01** Given the dev stage, when a change merges to `main`, then CI deploys the changed modules over OIDC and the smoke test passes.
- **AC-013-02** Given the deployed host, when a person opens the site, then the sign-in page sends them to the Cognito hosted UI (no "No authority" error).
- **AC-013-03** Given a fresh stage, when the operator sends `provision-tenant` with a new code, then the tenant exists with its defaults, the Owner user row holds the Cognito subject and the Owner role, and Cognito has the Owner with the tenant's id.
- **AC-013-05** Given the dev site, when a person enters a right email and password, then they are signed in without leaving GetAudits; a wrong one shows "The email or password is wrong" and they stay signed out.
- **AC-013-06** Given an invited person with a temporary password, when they sign in, then they choose their own password and are signed in.
- **AC-013-04** Given a taken code, or an invite the sign-in service refuses, then the answer is an error and no tenant, user or invite is added.

## Decisions (recommended options taken)

| # | Question | Decision |
|---|---|---|
| Q1 | Where does provisioning run? | In the platform migration function: it already holds the owner connection inside the network, and the platform role may create Cognito users. No new function or route is exposed. |
| Q2 | Does the Owner get a password from us? | No. Cognito emails a temporary password; the Owner sets their own at first sign-in. |
| Q4 | Own sign-in page or the hosted UI? | Own page (product owner, 22-12-2026). The browser still gets no Cognito password flow of its own (009 T28): only the platform, with AWS credentials, may use `ADMIN_USER_PASSWORD_AUTH`. The hosted UI stays configured but unused. |
| Q3 | Self sign-up? | Not in this feature; the user pool keeps admin-created users only. |
