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
