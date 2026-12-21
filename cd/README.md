# Continuous deployment helpers

Deploys run in `.github/workflows/ci.yml` on every merge to `main` (one job per changed module, after e2e). These scripts add what happens around them.

| Script | Used by | What it does |
|---|---|---|
| `smoke.sh <site url>` | the `smoke` job in `ci.yml`, after the deploy jobs; the Rollback workflow | The site, `remotes.json` and each service's `/api/<service>/health` answer 200 through CloudFront, with retries. |
| `rollback.sh <ecr repository> [tag]` | `.github/workflows/rollback.yml` (run by hand) | Moves every Lambda function of the stage that runs that repository's image back to the previous image, or to the given tag. Migrations are not reverted. |

Rolling back: Actions, Rollback service, Run workflow, pick the service and leave the tag empty for the previous image. A web remote is rolled back by reverting its commit on `main`; the next deploy moves it.

Both run only when the repository variables are set (`AWS_DEPLOY_ROLE_ARN`, `AWS_REGION`, `SITE_URL` and each `<SERVICE>_ECR_REPOSITORY`, see `docs/runbook.md` section 2).
