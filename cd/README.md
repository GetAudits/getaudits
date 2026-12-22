# Continuous deployment helpers

Deploys run in `.github/workflows/ci.yml` on every merge to `main` (one job per changed module, after e2e). These scripts add what happens around them.

| Script | Used by | What it does |
|---|---|---|
| `smoke.sh <site url>` | the `smoke` job in `ci.yml`, after the deploy jobs; the Rollback workflow | The site, `remotes.json` and each service's `/api/<service>/health` answer 200 through CloudFront, with retries. |
| `tf-dev.sh plan\|apply [plan options]` | the product owner's machine (and Claude, CLAUDE.md Safety) | Terraform for `deploy/terraform/dev`: proves the profile's credentials are the dev account (`GETAUDITS_DEV_ACCOUNT`), plans into a saved file, and applies it only when it deletes and replaces nothing. |
| `push-images.sh [tag] [service ...]` | the first deploy, from the product owner's machine | Proves the dev account the same way, builds each service image (all eleven by default, tagged with the checked-out commit) and pushes it to its ECR repository. Uses a temporary Docker config with a direct ECR sign-in, so no credential helper is needed; `DOCKER` names the docker binary. |
| `rollback.sh <ecr repository> [tag]` | `.github/workflows/rollback.yml` (run by hand) | Moves every Lambda function of the stage that runs that repository's image back to the previous image, or to the given tag. Migrations are not reverted. |

Rolling back: Actions, Rollback service, Run workflow, pick the service and leave the tag empty for the previous image. A web remote is rolled back by reverting its commit on `main`; the next deploy moves it.

Both run only when the repository variables are set (`AWS_DEPLOY_ROLE_ARN`, `AWS_REGION`, `SITE_URL` and each `<SERVICE>_ECR_REPOSITORY`, see `docs/runbook.md` section 2).
