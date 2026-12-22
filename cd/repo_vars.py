"""Repository variables for the deploy pipeline, from the dev Terraform outputs (#458).

usage: terraform -chdir=deploy/terraform/dev output -json | python cd/repo_vars.py > vars.env
       gh variable set -f vars.env

Prints one NAME=value line per variable that `ci.yml` and the rollback workflow read (runbook
section 2): the site, bucket and distribution, the deploy role, each service's ECR repository and
one <SERVICE>_<ROLE>_FUNCTION per function Terraform made. The values hold no secrets; the file
is still kept out of the repository because the role ARN names the account.
"""

from __future__ import annotations

import json
import sys


def variables(outputs: dict, region: str) -> dict[str, str]:
    """Map Terraform outputs (the `output -json` shape) to repository variables."""

    def value(name: str):
        return outputs[name]["value"]

    found = {
        "AWS_REGION": region,
        "AWS_DEPLOY_ROLE_ARN": value("github_deploy_role_arn"),
        "SITE_URL": value("site_url").rstrip("/"),
        "WEB_BUCKET": value("web_bucket"),
        "CLOUDFRONT_DISTRIBUTION_ID": value("distribution_id"),
        # Built into the host bundle (web/host/src/config.ts); none of them is a secret.
        "COGNITO_AUTHORITY": value("cognito_authority"),
        "COGNITO_CLIENT_ID": value("user_pool_client_id"),
        "COGNITO_LOGOUT_URL": value("cognito_logout_url"),
    }
    for service, repository in value("image_repositories").items():
        found[f"{service.upper()}_ECR_REPOSITORY"] = repository.rsplit("/", 1)[-1]
    for service, functions in value("functions").items():
        for role, name in functions.items():
            found[f"{service.upper()}_{role.upper()}_FUNCTION"] = name
    return dict(sorted(found.items()))


def main() -> int:
    region = sys.argv[1] if len(sys.argv) > 1 else "ap-southeast-2"
    for name, val in variables(json.load(sys.stdin), region).items():
        print(f"{name}={val}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
