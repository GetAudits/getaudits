"""Task T26 (FR-001-17, 19, 20): the CI and CD pipeline, one workflow run as a DAG (ci.yml).

Checked as text and by job block (no YAML parser is approved yet, plan A25): one change
detection job drives every other job; checks run on pull requests and spend no minutes on
drafts or on main until deploys exist (free plan, product owner 19-12-2026); the merge is the
last node, so nothing waits and polls; deploy jobs run only on main, behind a GitHub
environment, and are the only jobs that may ask for an AWS token.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

WORKFLOWS = Path(__file__).resolve().parents[2] / ".github" / "workflows"
CI = (WORKFLOWS / "ci.yml").read_text(encoding="utf-8")

CHECK_JOBS = [
    "repo",
    "platform",
    "forms",
    "schedules",
    "audits",
    "actions",
    "reports",
    "notifications",
    "analytics",
    "workflows",
    "media",
    "copilot",
    "joining",
    "web",
    "infra",
    "templates",
    "e2e",
]
DEPLOY_JOBS = {
    "deploy-platform": "platform",
    "deploy-host": "host",
    "deploy-configuration": "configuration",
    "deploy-forms": "forms",
    "deploy-forms-remote": "forms_remote",
    "deploy-schedules": "schedules",
    "deploy-schedules-remote": "schedules_remote",
    "deploy-audits": "audits",
    "deploy-audits-remote": "audits_remote",
    # 006 T28: the actions, reports and notifications services and remotes.
    "deploy-actions": "actions",
    "deploy-actions-remote": "actions_remote",
    "deploy-reports": "reports",
    "deploy-reports-remote": "reports_remote",
    "deploy-notifications": "notifications",
    "deploy-notifications-remote": "notifications_remote",
    # 007 T23: the analytics service and remote.
    "deploy-analytics": "analytics",
    "deploy-analytics-remote": "analytics_remote",
    # 009 T6: the workflows service and remote.
    "deploy-workflows": "workflows",
    "deploy-workflows-remote": "workflows_remote",
    # 009 T10: the media service and remote.
    "deploy-media": "media",
    "deploy-media-remote": "media_remote",
    # 010 T9, T10: the copilot remote and service.
    "deploy-copilot-remote": "copilot_remote",
    "deploy-copilot": "copilot",
    # 033 T3: the joining service.
    "deploy-joining": "joining",
    # 027: Help and the staff pages, served by the platform service.
    "deploy-support-remote": "support_remote",
    "deploy-joining-remote": "joining_remote",
}

# job -> commands that must appear in it
COMMANDS: dict[str, list[str]] = {
    "changes": [
        "python3 tools/ci_changes.py",
        "python3 tools/check_commit_links.py",
        "python3 tools/module_versions.py --check",
    ],
    "repo": [
        "uv run python tools/guardrails_scan.py",
        "uv run pytest tools",
        "--deselect tools/tests/test_templates.py::test_copied_templates_install_test_and_build",
    ],
    "platform": [
        "postgres:16",
        "GETAUDITS_TEST_DATABASE_URL",
        "uv run ruff check",
        "uv run ruff format --check",
        "uv run pytest services/shared services/platform",
        "export_openapi --check",
        "export_openapi --against",
        "docker build",
    ],
    "forms": [
        "postgres:16",
        "GETAUDITS_TEST_DATABASE_URL",
        "uv run ruff check services/forms",
        "uv run ruff format --check services/forms",
        "uv run pytest services/forms",
        "getaudits_forms.export_openapi --check",
        "services/forms/openapi.json",
        "docker build -f services/forms/Dockerfile",
    ],
    # 004 T4: the schedules service is checked the same way.
    "schedules": [
        "postgres:16",
        "GETAUDITS_TEST_DATABASE_URL",
        "uv run ruff check services/schedules",
        "uv run ruff format --check services/schedules",
        "uv run pytest services/schedules",
        "getaudits_schedules.export_openapi --check",
        "services/schedules/openapi.json",
        "docker build -f services/schedules/Dockerfile",
    ],
    # 005 T5: the audits service is checked the same way.
    "audits": [
        "postgres:16",
        "GETAUDITS_TEST_DATABASE_URL",
        "uv run ruff check services/audits",
        "uv run ruff format --check services/audits",
        "uv run pytest services/audits",
        "getaudits_audits.export_openapi --check",
        "services/audits/openapi.json",
        "docker build -f services/audits/Dockerfile",
    ],
    # 006 T5: the actions service is checked the same way; T28 adds its deploy.
    "actions": [
        "postgres:16",
        "GETAUDITS_TEST_DATABASE_URL",
        "uv run ruff check services/actions",
        "uv run ruff format --check services/actions",
        "uv run pytest services/actions",
        "getaudits_actions.export_openapi --check",
        "services/actions/openapi.json",
        "docker build -f services/actions/Dockerfile",
    ],
    # 009 T2: the workflows service, the same way; T6 adds its image and deploy.
    "workflows": [
        "postgres:16",
        "GETAUDITS_TEST_DATABASE_URL",
        "uv run ruff check services/workflows",
        "uv run ruff format --check services/workflows",
        "uv run pytest services/workflows",
        "getaudits_workflows.export_openapi --check",
        "services/workflows/openapi.json",
        "docker build -f services/workflows/Dockerfile",  # 009 T6
    ],
    # 009 T8: the media service, the same way; T10 adds its image and deploy.
    "media": [
        "postgres:16",
        "GETAUDITS_TEST_DATABASE_URL",
        "uv run ruff check services/media",
        "uv run ruff format --check services/media",
        "uv run pytest services/media",
        "getaudits_media.export_openapi --check",
        "services/media/openapi.json",
        "docker build -f services/media/Dockerfile",  # 009 T10
    ],
    # 010 T1: the copilot service, the same way; T10 adds its image and deploy.
    "copilot": [
        "postgres:16",
        "GETAUDITS_TEST_DATABASE_URL",
        "uv run ruff check services/copilot",
        "uv run ruff format --check services/copilot",
        "uv run pytest services/copilot",
        "getaudits_copilot.export_openapi --check",
        "services/copilot/openapi.json",
    ],
    # 033 T3: the joining service, the same way.
    "joining": [
        "postgres:16",
        "GETAUDITS_TEST_DATABASE_URL",
        "uv run ruff check services/joining",
        "uv run ruff format --check services/joining",
        "uv run pytest services/joining",
        "getaudits_joining.export_openapi --check",
        "services/joining/openapi.json",
        "docker build -f services/joining/Dockerfile",
    ],
    # 007 T7: the analytics service, the same way; T23 adds its deploy.
    "analytics": [
        "postgres:16",
        "GETAUDITS_TEST_DATABASE_URL",
        "uv run ruff check services/analytics",
        "uv run ruff format --check services/analytics",
        "uv run pytest services/analytics",
        "getaudits_analytics.export_openapi --check",
        "services/analytics/openapi.json",
        "docker build -f services/analytics/Dockerfile",
    ],
    # 006 T18: the reports service, the same way; T28 adds its deploy.
    "reports": [
        "postgres:16",
        "GETAUDITS_TEST_DATABASE_URL",
        "uv run ruff check services/reports",
        "uv run ruff format --check services/reports",
        "uv run pytest services/reports",
        "getaudits_reports.export_openapi --check",
        "services/reports/openapi.json",
        "docker build -f services/reports/Dockerfile",
    ],
    # 006 T23: the notifications service, the same way; T28 adds its deploy.
    "notifications": [
        "postgres:16",
        "GETAUDITS_TEST_DATABASE_URL",
        "uv run ruff check services/notifications",
        "uv run ruff format --check services/notifications",
        "uv run pytest services/notifications",
        "getaudits_notifications.export_openapi --check",
        "services/notifications/openapi.json",
        "docker build -f services/notifications/Dockerfile",
    ],
    "web": [
        "pnpm install --frozen-lockfile",
        "--filter=...[$BASE]",
        "run lint",
        "run test",
        "generate:api",
        "git diff --exit-code",
        "remote-forms generate:api",
        "web/remotes/forms/src/api/generated",
        "remote-schedules generate:api",
        "web/remotes/schedules/src/api/generated",
        "remote-workflows generate:api",
        "web/remotes/workflows/src/api/generated",
        "run build",
        "pnpm check:first-load",
        "upload-artifact",
    ],
    "infra": [
        "uv run pytest deploy",
        "terraform fmt -check -recursive deploy/terraform",
        "init -backend=false",
        "terraform -chdir=deploy/terraform/dev validate",
    ],
    "templates": ["uv run python tools/check_templates.py"],
    "e2e": ["postgres:16", "playwright install", "PW_CHANNEL: chromium", "pnpm e2e"],
    "gate": ["python3 tools/automerge.py"],
    "deploy-platform": [
        "bash cd/service-image.sh platform",
        "aws lambda invoke",
        "PLATFORM_INTERNAL_FUNCTION",
    ],
    "deploy-host": [
        "download-artifact",
        "bash cd/web-package.sh host host-dist",
        "aws s3 sync",
        "aws cloudfront create-invalidation",
    ],
    "deploy-configuration": [
        "bash cd/web-package.sh configuration",
        "remotes/configuration/",
        "manifest.mjs add-remote web/remotes/configuration/remote.json",
        "manifest.mjs verify",
        "manifest.mjs set-version configuration",
        "/remotes.json",
    ],
    # 003 T16: the forms service and its remote deploy the same way.
    "deploy-forms": [
        "bash cd/service-image.sh forms",
        "FORMS_MIGRATE_FUNCTION",
        "aws lambda invoke",
        '"status":"ok"',
        "FORMS_API_FUNCTION",
        "FORMS_RELAY_FUNCTION",  # 005 T17
        "FORMS_INTERNAL_FUNCTION",  # 009 T12
    ],
    # 005 T17: the event functions run the service image, so each deploy moves them too.
    "deploy-schedules": ["SCHEDULES_RELAY_FUNCTION", "SCHEDULES_CONSUMER_FUNCTION"],
    "deploy-audits": [
        "bash cd/service-image.sh audits",
        "AUDITS_MIGRATE_FUNCTION",
        "aws lambda invoke",
        '"status":"ok"',
        "AUDITS_API_FUNCTION",
        "AUDITS_RELAY_FUNCTION",
        "AUDITS_CONSUMER_FUNCTION",
        "AUDITS_INTERNAL_FUNCTION",  # 006 T28
    ],
    # 007 T23: analytics has a consumer and no relay; its remote is listed first (the home).
    "deploy-analytics": [
        "bash cd/service-image.sh analytics",
        "ANALYTICS_MIGRATE_FUNCTION",
        "aws lambda invoke",
        '"status":"ok"',
        "ANALYTICS_API_FUNCTION",
        "ANALYTICS_CONSUMER_FUNCTION",
        "ANALYTICS_RELAY_FUNCTION",  # 009 T16
        "ANALYTICS_INTERNAL_FUNCTION",  # 010 T10
    ],
    "deploy-analytics-remote": [
        "bash cd/web-package.sh analytics",
        "remotes/analytics/",
        "manifest.mjs add-remote web/remotes/analytics/remote.json",
        "--first",
        "manifest.mjs verify",
        "manifest.mjs set-version analytics",
        "/remotes.json",
    ],
    # 009 T6: workflows has a relay, a consumer and a sweeper.
    "deploy-workflows": [
        "bash cd/service-image.sh workflows",
        "WORKFLOWS_MIGRATE_FUNCTION",
        "aws lambda invoke",
        '"status":"ok"',
        "WORKFLOWS_API_FUNCTION",
        "WORKFLOWS_RELAY_FUNCTION",
        "WORKFLOWS_CONSUMER_FUNCTION",
        "WORKFLOWS_SWEEPER_FUNCTION",
    ],
    # 009 T10: media has a relay and a consumer.
    "deploy-media": [
        "bash cd/service-image.sh media",
        "MEDIA_MIGRATE_FUNCTION",
        "aws lambda invoke",
        '"status":"ok"',
        "MEDIA_API_FUNCTION",
        "MEDIA_RELAY_FUNCTION",
        "MEDIA_CONSUMER_FUNCTION",
    ],
    # 010 T10: copilot has a relay and a daily sweeper, no consumer.
    "deploy-copilot": [
        "bash cd/service-image.sh copilot",
        "COPILOT_MIGRATE_FUNCTION",
        "aws lambda invoke",
        '"status":"ok"',
        "COPILOT_API_FUNCTION",
        "COPILOT_RELAY_FUNCTION",
        "COPILOT_SWEEPER_FUNCTION",
    ],
    "deploy-joining": [
        "bash cd/service-image.sh joining",
        "JOINING_MIGRATE_FUNCTION",
        '"status":"ok"',
        "JOINING_API_FUNCTION",
        "JOINING_RELAY_FUNCTION",
        "JOINING_SWEEPER_FUNCTION",
    ],
    "deploy-copilot-remote": [
        "bash cd/web-package.sh copilot",
        "remotes/copilot/",
        "manifest.mjs add-remote web/remotes/copilot/remote.json",
        "manifest.mjs verify",
        "manifest.mjs set-version copilot",
        "/remotes.json",
    ],
    "deploy-support-remote": [
        "bash cd/web-package.sh support",
        "remotes/support/",
        "manifest.mjs add-remote web/remotes/support/remote.json",
        "manifest.mjs verify",
        "manifest.mjs set-version support",
        "/remotes.json",
    ],
    "deploy-joining-remote": [
        "bash cd/web-package.sh joining",
        "remotes/joining/",
        "manifest.mjs add-remote web/remotes/joining/remote.json",
        "manifest.mjs verify",
        "manifest.mjs set-version joining",
        "/remotes.json",
    ],
    "deploy-media-remote": [
        "bash cd/web-package.sh media",
        "remotes/media/",
        "manifest.mjs add-remote web/remotes/media/remote.json",
        "manifest.mjs verify",
        "manifest.mjs set-version media",
        "/remotes.json",
    ],
    "deploy-workflows-remote": [
        "bash cd/web-package.sh workflows",
        "remotes/workflows/",
        "manifest.mjs add-remote web/remotes/workflows/remote.json",
        "manifest.mjs verify",
        "manifest.mjs set-version workflows",
        "/remotes.json",
    ],
    "deploy-audits-remote": [
        "bash cd/web-package.sh audits",
        "remotes/audits/",
        "manifest.mjs add-remote web/remotes/audits/remote.json",
        "manifest.mjs verify",
        "manifest.mjs set-version audits",
        "/remotes.json",
    ],
    "deploy-forms-remote": [
        "bash cd/web-package.sh forms",
        "remotes/forms/",
        "manifest.mjs add-remote web/remotes/forms/remote.json",
        "manifest.mjs verify",
        "manifest.mjs set-version forms",
        "/remotes.json",
    ],
    "deploy-actions": [
        "bash cd/service-image.sh actions",
        "ACTIONS_MIGRATE_FUNCTION",
        "aws lambda invoke",
        '"status":"ok"',
        "ACTIONS_API_FUNCTION",
        "ACTIONS_RELAY_FUNCTION",
        "ACTIONS_CONSUMER_FUNCTION",
        "ACTIONS_REMINDERS_FUNCTION",
        "ACTIONS_INTERNAL_FUNCTION",
        "ACTIONS_SCHEDULES_FUNCTION",
    ],
    "deploy-actions-remote": [
        "bash cd/web-package.sh actions",
        "remotes/actions/",
        "manifest.mjs add-remote web/remotes/actions/remote.json",
        "manifest.mjs verify",
        "manifest.mjs set-version actions",
        "/remotes.json",
    ],
    "deploy-reports": [
        "bash cd/service-image.sh reports",
        "REPORTS_MIGRATE_FUNCTION",
        "aws lambda invoke",
        '"status":"ok"',
        "REPORTS_API_FUNCTION",
        "REPORTS_RELAY_FUNCTION",
        "REPORTS_CONSUMER_FUNCTION",
    ],
    "deploy-reports-remote": [
        "bash cd/web-package.sh reports",
        "remotes/reports/",
        "manifest.mjs add-remote web/remotes/reports/remote.json",
        "manifest.mjs verify",
        "manifest.mjs set-version reports",
        "/remotes.json",
    ],
    "deploy-notifications": [
        "bash cd/service-image.sh notifications",
        "NOTIFICATIONS_MIGRATE_FUNCTION",
        "aws lambda invoke",
        '"status":"ok"',
        "NOTIFICATIONS_API_FUNCTION",
        "NOTIFICATIONS_CONSUMER_FUNCTION",
        "NOTIFICATIONS_SWEEPER_FUNCTION",
        "NOTIFICATIONS_SES_FUNCTION",
        "NOTIFICATIONS_RELAY_FUNCTION",
        "NOTIFICATIONS_WEBHOOKS_FUNCTION",
    ],
    "deploy-notifications-remote": [
        "bash cd/web-package.sh notifications",
        "remotes/notifications/",
        "manifest.mjs add-remote web/remotes/notifications/remote.json",
        "manifest.mjs verify",
        "manifest.mjs set-version notifications",
        "/remotes.json",
    ],
}


def jobs(text: str) -> dict[str, str]:
    """Job name to its block, from the two-space keys under `jobs:`."""
    body = text.split("\njobs:\n", 1)[1]
    parts = re.split(r"^  ([a-z0-9-]+):\s*$", body, flags=re.MULTILINE)
    return {parts[i]: parts[i + 1] for i in range(1, len(parts), 2)}


JOBS = jobs(CI)


def condition(block: str) -> str:
    """A job's `if:`, folded to one line (single line or `>-` block)."""
    found = re.search(r"^    if: (?:>-\n((?:      .*\n)+)|(.*)$)", block, flags=re.MULTILINE)
    assert found, "job has no condition"
    return " ".join((found.group(1) or found.group(2)).split())


def test_one_pipeline_replaces_the_per_area_workflows() -> None:
    names = sorted(p.name for p in WORKFLOWS.glob("*.yml"))
    # rollback.yml (#446) and base-images.yml (#458) are run by hand only; every automatic run
    # is ci.yml.
    assert names == ["base-images.yml", "ci.yml", "review-bot.yml", "rollback.yml"]


def test_base_images_is_manual_on_main_and_may_only_write_packages() -> None:
    text = (WORKFLOWS / "base-images.yml").read_text(encoding="utf-8")
    top = text.split("\njobs:\n", 1)[0]
    assert re.search(r"^on:\n  workflow_dispatch:\n", top, flags=re.MULTILINE)
    assert "push:" not in top and "pull_request" not in top
    assert "if: github.ref == 'refs/heads/main'" in text
    assert "packages: write" in text
    assert "id-token" not in text and "aws-actions" not in text


def test_triggers_and_no_untrusted_code_with_secrets() -> None:
    top = CI.split("\njobs:\n", 1)[0]
    assert "types: [opened, synchronize, reopened, ready_for_review]" in top
    assert re.search(r"^  push:\n    branches: \[main\]", top, flags=re.MULTILINE)
    assert "pull_request_target" not in CI
    assert "paths:" not in top, "path decisions live in tools/ci_changes.py"


def test_superseded_pull_request_runs_are_cancelled() -> None:
    assert "group: ${{ github.workflow }}-${{ github.ref }}" in CI
    assert "cancel-in-progress: ${{ github.event_name == 'pull_request' }}" in CI


def test_drafts_and_main_spend_no_minutes_until_deploys_exist() -> None:
    cond = condition(JOBS["changes"])
    assert "github.event.pull_request.draft != true" in cond
    assert "github.event_name == 'pull_request' || vars.AWS_DEPLOY_ROLE_ARN != ''" in cond
    assert "github.event_name == 'pull_request'" in condition(JOBS["repo"])


@pytest.mark.parametrize(
    "job",
    ["platform", "forms", "schedules", "audits", "actions", "reports", "web", "infra", "templates"],
)
def test_each_area_job_runs_only_when_its_area_changed(job: str) -> None:
    block = JOBS[job]
    assert "needs: changes" in block
    assert f"needs.changes.outputs.{job} == 'true'" in condition(block)


def test_image_builds_only_when_its_recipe_changed() -> None:
    assert "if: needs.changes.outputs.image == 'true'" in JOBS["platform"]
    assert "if: needs.changes.outputs.forms_image == 'true'" in JOBS["forms"]
    assert "if: needs.changes.outputs.schedules_image == 'true'" in JOBS["schedules"]
    assert "if: needs.changes.outputs.audits_image == 'true'" in JOBS["audits"]
    assert "if: needs.changes.outputs.actions_image == 'true'" in JOBS["actions"]
    assert "if: needs.changes.outputs.reports_image == 'true'" in JOBS["reports"]
    assert "if: needs.changes.outputs.notifications_image == 'true'" in JOBS["notifications"]


def test_e2e_runs_beside_the_unit_jobs_and_the_gate_waits_for_all() -> None:
    # #571: e2e builds the whole stack itself, so it starts with the unit jobs instead of after
    # them; a unit failure still blocks the merge because the gate needs every job.
    block = JOBS["e2e"]
    assert "needs: [changes]" in block
    cond = condition(block)
    assert "needs.changes.outputs.e2e == 'true'" in cond
    # Not again after a merge whose files already passed it on the pull request (#477).
    assert "needs.changes.outputs.tested != 'true'" in cond
    assert "needs.changes.result == 'success'" in cond
    gate = JOBS["gate"]
    for job in ("platform", "forms", "web", "e2e"):
        assert job in gate.split("needs:", 1)[1].split("\n", 1)[0]


def test_a_failed_check_stops_the_rest_of_the_run() -> None:
    # #740: the browser tests kept running after a unit job had failed. The first failed check
    # cancels its pull request run; the gate counts a cancelled job as a failure. Never on main,
    # where a cancel could cut a deploy short.
    for job in CHECK_JOBS:
        last = JOBS[job].split("\n      - ")[-1]
        assert last.startswith("name: Stop the run at the first failure"), job
        assert "if: failure() && github.event_name == 'pull_request'" in last, job
        assert 'gh run cancel "$GITHUB_RUN_ID"' in last, job
        granted = re.search(r"^    permissions:\n((?:      .*\n)+)", JOBS[job], flags=re.MULTILINE)
        assert granted, job
        assert set(granted.group(1).split("\n")) == {
            "      contents: read",
            "      packages: read",
            "      actions: write",
            "",
        }, job
        # GitHub ignores a cancel for a job or step whose condition holds `always()`.
        assert "always()" not in JOBS[job], job
    assert '*" cancelled "*' in JOBS["gate"]


def test_installs_and_browsers_are_cached() -> None:
    for job, block in JOBS.items():
        if "astral-sh/setup-uv" in block:
            assert "enable-cache: true" in block, job
        if "pnpm/action-setup" in block:
            assert "cache: pnpm" in block, job
    assert "ms-playwright" in JOBS["e2e"]


@pytest.mark.parametrize("job", sorted(COMMANDS))
def test_required_commands_are_present(job: str) -> None:
    missing = [c for c in COMMANDS[job] if c not in JOBS[job]]
    assert not missing, f"{job} misses {missing}"


def test_board_links_run_on_pull_requests_with_issue_read() -> None:
    block = JOBS["changes"]
    assert "issues: read" in block
    assert "HEAD_BRANCH: ${{ github.head_ref }}" in block
    assert '--branch "$HEAD_BRANCH"' in block


def test_gate_is_the_last_node_and_merges_without_polling() -> None:
    block = JOBS["gate"]
    needs = re.search(r"needs: \[([^\]]+)\]", block)
    assert needs is not None
    assert set(needs.group(1).replace(" ", "").split(",")) == {"changes", *CHECK_JOBS}
    cond = condition(block)
    assert "always()" in cond
    assert "github.event_name == 'pull_request'" in cond
    assert "secrets.AUTOMERGE_TOKEN || github.token" in block
    assert "--wait-minutes" in block


def test_ci_runs_only_on_pull_requests_pushes_to_main_and_by_hand() -> None:
    """Deploys run when the event is not a pull request, so no other trigger may be added."""
    top = CI.split("\njobs:\n", 1)[0]
    on = top.split("\non:\n", 1)[1].split("\n\n", 1)[0]
    triggers = re.findall(r"^  ([a-z_]+):", on, flags=re.MULTILINE)
    assert triggers == ["pull_request", "push", "workflow_dispatch"]
    assert "branches: [main]" in on


def test_only_deploy_jobs_on_main_get_aws_tokens() -> None:
    top = CI.split("\njobs:\n", 1)[0]
    assert re.search(r"^permissions:\n  contents: read$", top, flags=re.MULTILINE)
    assert set(DEPLOY_JOBS) <= set(JOBS)
    for job, block in JOBS.items():
        if job in DEPLOY_JOBS:
            assert "environment:" in block, "deploy needs a GitHub environment (approval)"
            # The whole condition, so nothing like `always() ||` can widen it. `!cancelled()` and
            # the two results replace the implicit success(), which also counts jobs skipped
            # further up (an unchanged module's tests) and so skipped every partial deploy.
            tests = block.split("\n", 2)[1].split("[", 1)[1].split(",")[1].strip()
            assert re.search(
                r"^    if: \$\{\{ !cancelled\(\) && \(needs\.e2e\.result == 'success'"
                r" \|\| needs\.changes\.outputs\.tested == 'true'\)"
                rf" && needs\.{tests}\.result == 'success'"
                r" && github\.event_name != 'pull_request' && github\.ref == 'refs/heads/main'"
                r" && vars\.AWS_DEPLOY_ROLE_ARN != '' && needs\.changes\.outputs\."
                rf"{DEPLOY_JOBS[job]} == 'true' \}}\}}$",
                block,
                flags=re.MULTILINE,
            ), job
            assert "id-token: write" in block
            assert "e2e" in block.split("\n", 2)[1], f"{job} must wait for e2e"
        else:
            assert "id-token: write" not in block, f"{job} must not get an AWS token"
            assert "aws-actions/configure-aws-credentials" not in block


def test_service_deploys_migrate_before_the_api_moves() -> None:
    for job in (
        "deploy-platform",
        "deploy-forms",
        "deploy-schedules",
        "deploy-audits",
        "deploy-actions",
        "deploy-reports",
        "deploy-notifications",
        "deploy-analytics",
        "deploy-workflows",
        "deploy-media",
        "deploy-copilot",
        "deploy-joining",
    ):
        block = JOBS[job]
        assert block.index("aws lambda invoke") < block.rindex("update-function-code"), job


def test_remote_deploys_never_create_remotes_json_by_hand() -> None:
    """The manifest tool adds a remote's first entry (conditional write), not inline scripts."""
    for job in (
        "deploy-configuration",
        "deploy-forms-remote",
        "deploy-schedules-remote",
        "deploy-audits-remote",
        "deploy-actions-remote",
        "deploy-reports-remote",
        "deploy-notifications-remote",
        "deploy-analytics-remote",
        "deploy-workflows-remote",
        "deploy-media-remote",
        "deploy-copilot-remote",
        "deploy-support-remote",
        "deploy-joining-remote",
    ):
        assert "writeFileSync" not in JOBS[job], job


ROLLBACK = (WORKFLOWS / "rollback.yml").read_text(encoding="utf-8")
CD = WORKFLOWS.parents[1] / "cd"


def test_smoke_runs_after_every_deploy_without_an_aws_token() -> None:
    block = JOBS["smoke"]
    needs = re.search(r"needs: \[([^\]]+)\]", block)
    assert needs is not None
    assert set(needs.group(1).replace(" ", "").split(",")) == set(DEPLOY_JOBS)
    cond = condition(block)
    assert "github.event_name != 'pull_request' && github.ref == 'refs/heads/main'" in cond
    assert "contains(needs.*.result, 'success')" in cond
    assert "!contains(needs.*.result, 'failure')" in cond
    assert "id-token" not in block
    assert "bash cd/smoke.sh" in block


def test_rollback_is_manual_on_main_behind_the_dev_environment() -> None:
    top = ROLLBACK.split("\njobs:\n", 1)[0]
    assert re.search(r"^on:\n  workflow_dispatch:", top, flags=re.MULTILINE)
    assert "push:" not in top and "pull_request" not in top
    assert re.search(r"^permissions:\n  contents: read$", top, flags=re.MULTILINE)
    assert "cancel-in-progress: false" in top
    assert "github.ref == 'refs/heads/main' && vars.AWS_DEPLOY_ROLE_ARN != ''" in ROLLBACK
    assert "environment: dev" in ROLLBACK
    assert "bash cd/rollback-version.sh service" in ROLLBACK
    assert "bash cd/rollback-version.sh remote" in ROLLBACK
    assert "bash cd/smoke.sh" in ROLLBACK
    for target in [
        "platform-service",
        "forms-service",
        "copilot-service",
        "joining-service",
        "forms-remote",
    ]:
        assert f"- {target}\n" in ROLLBACK


def test_rollback_never_deletes_or_touches_migrations() -> None:
    script = (CD / "rollback.sh").read_text(encoding="utf-8")
    assert "*-migrate) continue" in script
    assert not re.search(r"\b(delete|remove|batch-delete|put-image)\b", script)
    calls = set(re.findall(r"aws (\w+ [\w-]+)", script))
    assert calls == {
        "lambda list-functions",
        "lambda get-function",
        "lambda update-function-code",
        "lambda wait",
        "ecr describe-images",
    }


def test_smoke_checks_every_service_health() -> None:
    script = (CD / "smoke.sh").read_text(encoding="utf-8")
    services = re.search(r'services="([^"]+)"', script)
    assert services is not None
    assert set(services.group(1).split()) == {
        "platform",
        "forms",
        "schedules",
        "audits",
        "actions",
        "reports",
        "notifications",
        "analytics",
        "workflows",
        "media",
        "copilot",
        "joining",
    }
    assert "/api/$s/health" in script


FAKE_AWS = """#!/usr/bin/env bash
echo "$*" >> "$CALLS"
case "$1 $2" in
  "lambda list-functions")
    echo "getaudits-dev-forms-api getaudits-dev-forms-migrate"
    echo "getaudits-dev-public-forms getaudits-dev-platform-api" ;;
  "lambda get-function")
    case "$4" in
      *platform*) echo "111.dkr.ecr.r.amazonaws.com/getaudits-dev-platform:aaa" ;;
      *) echo "111.dkr.ecr.r.amazonaws.com/getaudits-dev-forms:ccc" ;;
    esac ;;
  "ecr describe-images") echo "aaa bbb ccc ddd" ;;
esac
"""


@pytest.mark.skipif(shutil.which("bash") is None, reason="needs bash")
def test_rollback_moves_the_service_functions_to_the_previous_image(tmp_path: Path) -> None:
    fake = tmp_path / "aws"
    fake.write_text(FAKE_AWS, encoding="utf-8", newline="\n")
    fake.chmod(0o755)
    calls = tmp_path / "calls.txt"
    env = {
        **os.environ,
        "PATH": f"{tmp_path}{os.pathsep}{os.environ['PATH']}",
        "CALLS": str(calls),
    }
    script = (CD / "rollback.sh").as_posix()
    bash = shutil.which("bash")
    assert bash is not None
    subprocess.run(  # noqa: S603 - fixed arguments: the repository script and a stand-in aws
        [bash, script, "getaudits-dev-forms"],
        env=env,
        check=True,
        capture_output=True,
    )
    updates = [c for c in calls.read_text().splitlines() if "update-function-code" in c]
    assert sorted(updates) == sorted(
        f"lambda update-function-code --function-name {fn} "
        "--image-uri 111.dkr.ecr.r.amazonaws.com/getaudits-dev-forms:bbb"
        for fn in ["getaudits-dev-forms-api", "getaudits-dev-public-forms"]
    )


def test_images_take_the_adapter_from_github_packages() -> None:
    """A full run builds 22 images; anonymous pulls from a public registry hit its data limit."""
    root = WORKFLOWS.parents[1]
    for dockerfile in sorted(root.glob("services/*/Dockerfile")):
        text = dockerfile.read_text(encoding="utf-8")
        assert "ARG ADAPTER_IMAGE=ghcr.io/getaudits/aws-lambda-adapter:" in text, dockerfile
        assert "COPY --from=adapter /lambda-adapter" in text, dockerfile
        assert "public.ecr.aws" not in text, dockerfile
    steps = CI.split("\n      - ")
    for i, step in enumerate(steps):
        if "docker build -f services/" in step:
            assert "registry: ghcr.io" in steps[i - 1], step.splitlines()[0]
    assert re.search(r"^permissions:\n  contents: read\n  packages: read$", CI, flags=re.MULTILINE)


def test_deploy_images_are_single_manifests_lambda_accepts() -> None:
    """Lambda refuses an image index; buildx adds one for provenance and SBOM attestations."""
    # 012: the deploy jobs build through cd/service-image.sh, which publishes the version.
    script = (WORKFLOWS.parents[1] / "cd" / "service-image.sh").read_text(encoding="utf-8")
    assert "--provenance=false --sbom=false" in script
    assert len(re.findall(r"run: bash cd/service-image\.sh [a-z]+\n", CI)) == 12


def test_the_deployed_host_is_built_with_its_sign_in_settings() -> None:
    """Empty settings build a host whose sign-in page says no authority is configured."""
    for name in ("AUTHORITY", "CLIENT_ID", "LOGOUT_URL"):
        assert f"VITE_COGNITO_{name}: ${{{{ vars.COGNITO_{name} }}}}" in CI


def test_tested_is_only_asked_after_an_automatic_merge() -> None:
    block = JOBS["changes"]
    assert "tested: ${{ steps.tested.outputs.tested }}" in block
    step = block.split("- id: tested", 1)[1].split("- id: areas", 1)[0]
    assert "if: github.event_name == 'workflow_dispatch' && inputs.base != ''" in step
    assert "python3 tools/ci_tested.py" in step
    assert "actions: read" in block
    assert "pull-requests: read" in block


FAKE_DOCKER = """#!/usr/bin/env bash
echo "docker $*" >> "$CALLS"
"""

FAKE_AWS_VERSIONS = """#!/usr/bin/env bash
echo "$*" >> "$CALLS"
case "$1 $2" in
  "lambda list-functions") echo "getaudits-dev-forms-api getaudits-dev-forms-migrate" ;;
  "lambda get-function") echo "111.dkr.ecr.r.amazonaws.com/getaudits-dev-forms:0.2.0" ;;
  "ecr describe-images") [ "$HAS" = yes ] || grep -q "docker push" "$CALLS" || exit 254 ;;
esac
"""


@pytest.mark.skipif(shutil.which("bash") is None, reason="needs bash")
@pytest.mark.parametrize("in_ecr", [True, False])
def test_ac_012_06_rolling_back_forms_to_a_version_moves_its_functions(
    tmp_path: Path, in_ecr: bool
) -> None:
    """The version is copied from GitHub Packages when ECR lacks it; migrations stay."""
    for name, text in (("aws", FAKE_AWS_VERSIONS), ("docker", FAKE_DOCKER)):
        fake = tmp_path / name
        fake.write_text(text, encoding="utf-8", newline="\n")
        fake.chmod(0o755)
    calls = tmp_path / "calls.txt"
    env = {
        **os.environ,
        "PATH": f"{tmp_path}{os.pathsep}{os.environ['PATH']}",
        "CALLS": str(calls),
        "HAS": "yes" if in_ecr else "no",
        "REPOSITORY": "getaudits-dev-forms",
        "REGISTRY": "111.dkr.ecr.r.amazonaws.com",
        "GITHUB_REPOSITORY": "GetAudits/getaudits",
    }
    bash = shutil.which("bash")
    assert bash is not None
    result = subprocess.run(  # noqa: S603 - fixed arguments: the repository script and stand-ins
        [bash, (CD / "rollback-version.sh").as_posix(), "service", "forms", "0.1.0"],
        env=env,
        capture_output=True,
        text=True,
    )
    lines = calls.read_text().splitlines()
    copied = [c for c in lines if c.startswith("docker ")]
    if in_ecr:
        assert copied == []
    else:
        assert copied == [
            "docker pull -q ghcr.io/getaudits/forms-service:0.1.0",
            "docker tag ghcr.io/getaudits/forms-service:0.1.0 "
            "111.dkr.ecr.r.amazonaws.com/getaudits-dev-forms:0.1.0",
            "docker push -q 111.dkr.ecr.r.amazonaws.com/getaudits-dev-forms:0.1.0",
        ]
    updates = [c for c in lines if "update-function-code" in c]
    assert updates == [
        "lambda update-function-code --function-name getaudits-dev-forms-api "
        "--image-uri 111.dkr.ecr.r.amazonaws.com/getaudits-dev-forms:0.1.0"
    ], result.stderr
    assert not any("forms-migrate" in c for c in updates)


def test_rollback_by_version_never_deletes_or_republishes() -> None:
    script = (CD / "rollback-version.sh").read_text(encoding="utf-8")
    assert not re.search(r"\b(delete|remove|rm|rb|publish|put-image)\b", script)
    assert "manifest.mjs" in script and "rollback" in script
