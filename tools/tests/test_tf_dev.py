"""The dev Terraform keeps its state in S3 and its routes in the state (013 T7, plan A2)."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WRAPPER = (ROOT / "cd" / "tf-dev.sh").read_text(encoding="utf-8")
VERSIONS = (ROOT / "deploy" / "terraform" / "dev" / "versions.tf").read_text(encoding="utf-8")


def test_the_backend_is_s3_with_a_lock_file() -> None:
    assert 'backend "s3" {}' in VERSIONS
    assert 'required_version = ">= 1.10"' in VERSIONS
    for setting in ("key=dev/terraform.tfstate", "encrypt=true", "use_lockfile=true"):
        assert setting in WRAPPER, setting


def test_the_state_bucket_is_private_versioned_and_encrypted() -> None:
    assert 'bucket="getaudits-dev-tfstate-$account-$region"' in WRAPPER
    assert "BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true" in WRAPPER
    assert "--versioning-configuration Status=Enabled" in WRAPPER
    assert '"SSEAlgorithm":"AES256"' in WRAPPER


def test_a_local_state_is_moved_once_and_kept() -> None:
    assert "-migrate-state -force-copy" in WRAPPER
    assert 'mv "$dir/terraform.tfstate" "$dir/terraform.tfstate.migrated"' in WRAPPER


def test_routes_come_from_the_state_not_a_local_file() -> None:
    assert "output -json api_domains" in WRAPPER
    assert 'routes="$work/routes.tfvars.json"' in WRAPPER
    assert '-var-file="$routes_file"' in WRAPPER


def test_the_account_is_still_proven_before_the_backend() -> None:
    assert WRAPPER.index('[ "$account" = "$GETAUDITS_DEV_ACCOUNT" ]') < WRAPPER.index("head-bucket")


def _summary(changes: list[tuple[str, str, list[str]]], tmp: Path) -> str:
    """Runs the wrapper's own plan summary on a plan with these (address, type, actions)."""
    import json
    import subprocess
    import sys

    code = WRAPPER.split("<<'PY'\n", 1)[1].split("\nPY\n", 1)[0]
    plan = tmp / "plan.json"
    plan.write_text(
        json.dumps(
            {
                "resource_changes": [
                    {"address": a, "type": t, "change": {"actions": acts}} for a, t, acts in changes
                ]
            }
        ),
        encoding="utf-8",
    )
    return subprocess.run(  # noqa: S603 (this interpreter, the wrapper's own code)
        [sys.executable, "-c", code, str(plan)], check=True, capture_output=True, text=True
    ).stdout


DEPLOYMENT = "aws_api_gateway_deployment.public"


def test_an_api_deployment_replaced_new_first_is_allowed(tmp_path: Path) -> None:
    out = _summary(
        [
            (
                "aws_api_gateway_deployment.public",
                "aws_api_gateway_deployment",
                ["create", "delete"],
            ),
            ("aws_api_gateway_stage.public", "aws_api_gateway_stage", ["update"]),
        ],
        tmp_path,
    )
    assert out.splitlines()[0] == "create 1, change 1, delete 0"
    assert "replaces aws_api_gateway_deployment.public (new one first; allowed)" in out


def test_every_other_delete_or_replace_still_stops_the_apply(tmp_path: Path) -> None:
    out = _summary(
        [
            (
                "aws_api_gateway_deployment.public",
                "aws_api_gateway_deployment",
                ["delete", "create"],
            ),
            ("aws_api_gateway_deployment.old", "aws_api_gateway_deployment", ["delete"]),
            ("aws_db_instance.main", "aws_db_instance", ["create", "delete"]),
            ("aws_s3_bucket.web", "aws_s3_bucket", ["delete"]),
        ],
        tmp_path,
    )
    assert out.splitlines()[0] == "create 2, change 0, delete 4"
    assert "allowed" not in out
    assert 'grep -q ", delete 0$"' in WRAPPER
