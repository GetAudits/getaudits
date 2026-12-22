"""The guard hook's shell rules (product owner, 21-12-2026, #440): Claude may deploy the dev stage
with CDK from the product owner's local AWS profile; destroying, other stages and other deploy
tools stay blocked."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

HOOK = Path(__file__).resolve().parents[2] / ".claude" / "hooks" / "getaudits_guard.py"
_spec = importlib.util.spec_from_file_location("getaudits_guard", HOOK)
assert _spec is not None and _spec.loader is not None
guard = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(guard)

SYNTH = "npx --yes aws-cdk@2.1151.0"


@pytest.mark.parametrize(
    "cmd",
    [
        f"{SYNTH} synth -c stage=prod",
        "aws lambda invoke --function-name getaudits-dev-platform-migrate out.json",
        "aws s3 cp out.json s3://bucket/key",
        "aws cloudfront create-invalidation --distribution-id X --paths /remotes.json",
        "aws ecr get-login-password",
        "aws sts get-caller-identity",
        "aws --profile x s3 sync ./out s3://bucket",
        "aws lambda invoke --function-name getaudits-dev-forms-migrate --payload '{}' out.json",
        # Terraform (#456): read and plan directly, changes only through the dev wrapper.
        "terraform -chdir=deploy/terraform/dev init",
        "terraform -chdir=deploy/terraform/dev validate",
        "terraform -chdir=deploy/terraform/dev plan",
        "GETAUDITS_DEV_ACCOUNT=x bash cd/tf-dev.sh apply",
    ],
)
def test_allowed(cmd: str) -> None:
    guard.check_shell(cmd)


@pytest.mark.parametrize(
    "cmd",
    [
        # The CDK app is removed (013 T8): no CDK deploy or bootstrap, the dev stage included.
        f"{SYNTH} deploy getaudits-dev-base -c stage=dev -c region=eu-west-1",
        f"{SYNTH} bootstrap -c stage=dev",
        f"{SYNTH} synth -c stage=prod && {SYNTH} deploy getaudits-dev-base -c stage=dev",
        f"{SYNTH} deploy getaudits-prod-base -c stage=prod",
        f"{SYNTH} deploy getaudits-dev-base",
        f"{SYNTH} deploy -c stage=dev -c stage=prod",
        f"{SYNTH} destroy getaudits-dev-base -c stage=dev",
        "terraform apply",
        "sam deploy",
        "aws s3 rm s3://bucket/key",
        "aws s3 rb s3://bucket",
        "aws lambda delete-function --function-name x",
        "aws cloudformation delete-stack --stack-name x",
        "git commit --no-verify -m x",
        # CodeAnt on #441: options before the subcommand, delete flags and chained commands.
        "terraform -chdir=infra apply",
        "pulumi --cwd infra up",
        "aws --profile x s3 rm s3://bucket/key",
        "aws --region eu-west-1 lambda delete-function --function-name x",
        "aws s3 sync ./out s3://bucket --delete",
        f"{SYNTH} synth -c stage=dev && {SYNTH} deploy",
        f"{SYNTH} deploy -c stage=dev; {SYNTH} deploy -c stage=prod",
        f"{SYNTH} --profile x destroy -c stage=dev",
        f"{SYNTH} --profile x deploy",
        "terraform destroy",
        "terraform -chdir=deploy/terraform/dev apply tfplan",
        "terraform.exe apply -auto-approve",
        "terraform state rm aws_db_instance.main",
        "terraform import aws_s3_bucket.web x",
        "pulumi up",
    ],
)
def test_blocked(cmd: str) -> None:
    with pytest.raises(SystemExit) as exit_info:
        guard.check_shell(cmd)
    assert exit_info.value.code == 2


@pytest.mark.parametrize("word", ["Gr" + "anite", "GR" + "ANITE", "gr" + "anite-app"])
def test_other_product_names_are_refused_in_content_and_paths(word: str) -> None:
    assert guard.content_problems("README.md", f"see {word} here")
    assert guard.content_problems(f"docs/{word}.md", "text")
    assert not guard.content_problems("README.md", "GetAudits only")
