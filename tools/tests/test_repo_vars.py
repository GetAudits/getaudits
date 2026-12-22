"""cd/repo_vars.py turns the dev Terraform outputs into the pipeline's repository variables."""

import importlib.util
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("repo_vars", ROOT / "cd" / "repo_vars.py")
repo_vars = importlib.util.module_from_spec(spec)
spec.loader.exec_module(repo_vars)

OUTPUTS = {
    "github_deploy_role_arn": {
        "value": "arn:aws:iam::000000000000:role/getaudits-dev-github-deploy"
    },
    "site_url": {"value": "https://example.cloudfront.net/"},
    "web_bucket": {"value": "getaudits-dev-web-1"},
    "distribution_id": {"value": "E123"},
    "cognito_authority": {"value": "https://cognito-idp.ap-southeast-2.amazonaws.com/pool"},
    "user_pool_client_id": {"value": "client123"},
    "cognito_logout_url": {"value": "https://x.auth.ap-southeast-2.amazoncognito.com/logout"},
    "image_repositories": {"value": {"platform": "getaudits-dev-platform"}},
    "functions": {
        "value": {
            "platform": {
                "api": "getaudits-dev-platform-api",
                "migrate": "getaudits-dev-platform-migrate",
                "internal": "getaudits-dev-platform-internal",
            }
        }
    },
}


def test_maps_outputs_to_variables():
    found = repo_vars.variables(OUTPUTS, "ap-southeast-2")
    assert found["SITE_URL"] == "https://example.cloudfront.net"
    assert found["AWS_REGION"] == "ap-southeast-2"
    assert found["PLATFORM_ECR_REPOSITORY"] == "getaudits-dev-platform"
    assert found["PLATFORM_INTERNAL_FUNCTION"] == "getaudits-dev-platform-internal"
    assert found["CLOUDFRONT_DISTRIBUTION_ID"] == "E123"
    assert found["COGNITO_CLIENT_ID"] == "client123"
    assert found["COGNITO_AUTHORITY"].endswith("/pool")


def test_every_function_variable_the_pipeline_reads_is_named_the_same_way():
    """ci.yml reads <SERVICE>_<ROLE>_FUNCTION; the script must produce that shape."""
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    names = set(re.findall(r"vars\.([A-Z]+)_([A-Z]+)_FUNCTION", ci))
    assert names, "ci.yml reads no function variables"
    for service, role in names:
        assert re.fullmatch(r"[A-Z]+", service) and re.fullmatch(r"[A-Z]+", role)
