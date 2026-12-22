# 013. Research

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1) |
| Spec | [spec.md](spec.md) |

| # | Question | Finding | Source |
|---|---|---|---|
| R1 | Why not CDK in the dev account? | The account is on the AWS free plan, which refused the Aurora cluster the CDK base stack creates; Terraform uses a single small RDS PostgreSQL instance. | CloudFormation event on the failed base stack, 21-12-2026; ADR-006 |
| R2 | Can a workflow token's merge start the deploy? | No: pushes made with `GITHUB_TOKEN` start no workflow, but `workflow_dispatch` may be started with it, so the automerge starts CI on `main` after each merge. | GitHub Actions docs, "Triggering a workflow from a workflow" |
| R3 | Which OIDC subject does GitHub send? | This organization uses immutable subjects (`repo:<owner>@<id>/<repo>@<id>:environment:dev`); the role trusts both forms. | AssumeRoleWithWebIdentity failure and its claims, 21-12-2026 |
| R4 | Can Lambda run images from GitHub Packages? | No: Lambda container images must come from Amazon ECR in the same account and region, and single-platform manifests only (builds use `--provenance=false --sbom=false`). | AWS Lambda docs, "Container image requirements"; deploy failure 22-12-2026 |
| R5 | Can the master user alter role attributes on RDS? | Not SUPERUSER or the row-security bypass attribute, even to remove them; `harden_role` changes only attributes a role holds. | PostgreSQL docs, ALTER ROLE; migration failure 21-12-2026 |
| R6 | How is the first Owner created? | `AdminCreateUser` with `custom:tenant_id` sends an invite with a temporary password (the same call the Users page uses). | `services/platform/src/getaudits_platform/identity.py`; Cognito API reference |
