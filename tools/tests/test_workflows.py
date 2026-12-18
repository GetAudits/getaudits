"""Task T26 (FR-001-17, 19, 20): the GitHub Actions workflows.

Checks each workflow as text and by job block (no YAML parser is approved yet, plan A25):
path filters, cancelling superseded pull request runs, caching, the required commands, and
deploy jobs that run only on main, behind a GitHub environment (approval), and are the only jobs
that may ask for an AWS token.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

WORKFLOWS = Path(__file__).resolve().parents[2] / ".github" / "workflows"

# name -> (paths that must trigger it, commands that must appear, has a deploy job)
EXPECTED: dict[str, tuple[list[str], list[str], bool]] = {
    "web-host.yml": (
        ["web/host/**", "web/packages/**", "web/tools/checks/**", "pnpm-lock.yaml"],
        [
            "pnpm install --frozen-lockfile",
            "pnpm --filter @getaudits/host lint",
            "pnpm --filter @getaudits/host test",
            "pnpm --filter @getaudits/host build",
            "pnpm check:first-load",
            "aws s3 sync",
            "aws cloudfront create-invalidation",
        ],
        True,
    ),
    "web-remote-configuration.yml": (
        ["web/remotes/configuration/**", "web/packages/**", "services/platform/openapi.json"],
        [
            "pnpm --filter @getaudits/remote-configuration lint",
            "pnpm --filter @getaudits/remote-configuration test",
            "pnpm --filter @getaudits/remote-configuration generate:api",
            "git diff --exit-code",
            "pnpm --filter @getaudits/remote-configuration build",
            "pnpm check:first-load",
            "REMOTE_BASE_URL",
            "remotes/configuration/",
            "manifest.mjs verify",
            "manifest.mjs set-version configuration",
            "/remotes.json",
        ],
        True,
    ),
    "service-platform.yml": (
        ["services/platform/**", "services/shared/**", "uv.lock"],
        [
            "postgres:16",
            "GETAUDITS_TEST_DATABASE_URL",
            "uv run ruff check",
            "uv run ruff format --check",
            "uv run pytest services/shared services/platform",
            "export_openapi --check",
            "export_openapi --against",
            "docker build",
            "aws lambda invoke",
        ],
        True,
    ),
    "infra.yml": (
        ["infra/**"],
        ["uv run pytest infra", "synth"],
        False,
    ),
    "templates.yml": (
        ["services/_template/**", "web/remotes/_template/**", "tools/check_templates.py"],
        ["uv run python tools/check_templates.py"],
        False,
    ),
    "e2e.yml": (
        ["web/e2e/**", "web/host/**", "services/platform/**", "tools/local-stack.py"],
        ["postgres:16", "playwright install", "PW_CHANNEL: chromium", "pnpm e2e"],
        False,
    ),
}


def read(name: str) -> str:
    return (WORKFLOWS / name).read_text(encoding="utf-8")


def jobs(text: str) -> dict[str, str]:
    """Job name to its block, from the two-space keys under `jobs:`."""
    body = text.split("\njobs:\n", 1)[1]
    parts = re.split(r"^  ([a-z0-9-]+):\s*$", body, flags=re.MULTILINE)
    return {parts[i]: parts[i + 1] for i in range(1, len(parts), 2)}


def trigger_paths(text: str, event: str) -> list[str]:
    block = re.search(rf"^  {event}:\n((?:    .*\n|\s*\n)*)", text, flags=re.MULTILINE)
    assert block, f"no {event} trigger"
    return re.findall(r'^\s+- "?([^"\n]+)"?$', block.group(1), flags=re.MULTILINE)


@pytest.mark.parametrize("name", sorted(EXPECTED))
def test_workflow_exists_and_runs_only_for_its_paths(name: str) -> None:
    text = read(name)
    expected_paths, _, _ = EXPECTED[name]
    for event in ("pull_request", "push"):
        paths = trigger_paths(text, event)
        missing = [p for p in [*expected_paths, f".github/workflows/{name}"] if p not in paths]
        assert not missing, f"{name} {event} paths miss {missing}"
    assert re.search(r"^  push:\n    branches: \[main\]", text, flags=re.MULTILINE)
    assert "pull_request_target" not in text


@pytest.mark.parametrize("name", sorted(EXPECTED))
def test_superseded_pull_request_runs_are_cancelled(name: str) -> None:
    text = read(name)
    assert "group: ${{ github.workflow }}-${{ github.ref }}" in text
    # Cancel only pull request runs: a deploy on main is never cut off halfway.
    assert "cancel-in-progress: ${{ github.event_name == 'pull_request' }}" in text


@pytest.mark.parametrize("name", sorted(EXPECTED))
def test_installs_are_cached(name: str) -> None:
    text = read(name)
    if "astral-sh/setup-uv" in text:
        assert "enable-cache: true" in text
    if "pnpm/action-setup" in text:
        assert "cache: pnpm" in text


@pytest.mark.parametrize("name", sorted(EXPECTED))
def test_required_commands_are_present(name: str) -> None:
    text = read(name)
    _, commands, _ = EXPECTED[name]
    missing = [c for c in commands if c not in text]
    assert not missing, f"{name} misses {missing}"


@pytest.mark.parametrize("name", sorted(EXPECTED))
def test_only_approved_deploy_jobs_on_main_get_aws_tokens(name: str) -> None:
    text = read(name)
    top = text.split("\njobs:\n", 1)[0]
    assert re.search(r"^permissions:\n  contents: read$", top, flags=re.MULTILINE)
    found = jobs(text)
    _, _, has_deploy = EXPECTED[name]
    assert ("deploy" in found) == has_deploy
    for job, block in found.items():
        if job == "deploy":
            assert "environment:" in block, "deploy needs a GitHub environment (approval)"
            # The whole condition, so nothing like `always() ||` can widen it. A deploy also
            # waits until the product owner has set up AWS (the deploy role variable).
            assert re.search(
                r"^    if: github\.event_name == 'push' && github\.ref == 'refs/heads/main'"
                r" && vars\.AWS_DEPLOY_ROLE_ARN != ''$",
                block,
                flags=re.MULTILINE,
            )
            assert "id-token: write" in block
            assert "needs:" in block
        else:
            assert "id-token: write" not in block, f"{name}: {job} must not get an AWS token"
            assert "aws-actions/configure-aws-credentials" not in block


def test_repository_checks_run_on_every_pull_request() -> None:
    text = read("repo-checks.yml")
    assert "paths:" not in text
    assert "uv run python tools/guardrails_scan.py" in text
    assert "uv run pytest tools" in text
    # The full template run belongs to templates.yml, path filtered.
    full_run = "tools/tests/test_templates.py::test_copied_templates_install_test_and_build"
    assert f"--deselect {full_run}" in text
