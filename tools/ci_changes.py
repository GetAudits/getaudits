"""Which parts of the CI DAG (.github/workflows/ci.yml) a change set needs.

The `changes` job runs this once; every later job reads its outputs instead of each workflow
carrying its own path filter. A path ending in "/" matches everything under it; any other path
matches that file only. A change to the pipeline itself, or an unknown base (a new branch, a
force push), runs everything.

    python3 tools/ci_changes.py --base <sha> --head <sha> >> "$GITHUB_OUTPUT"
"""

from __future__ import annotations

import argparse
import subprocess
import sys

_WEB_ROOT = [
    "package.json",
    "pnpm-lock.yaml",
    "pnpm-workspace.yaml",
    "tsconfig.base.json",
    "eslint.config.js",
    "web/budgets.json",
    "web/tools/checks/",
]
_PYTHON_ROOT = ["pyproject.toml", "uv.lock", ".python-version"]

AREAS: dict[str, list[str]] = {
    # ruff, pytest against Postgres, OpenAPI checks and the image of the platform service
    "platform": [
        "services/platform/",
        "services/shared/",
        "web/packages/checklist/tests/answerCases.json",  # read by services/shared tests
        *_PYTHON_ROOT,
    ],
    # the container image: only when how it is built or what it installs changes (code changes
    # are covered by the tests; the deploy builds the image every time)
    "image": [
        "services/platform/Dockerfile",
        "services/platform/pyproject.toml",
        "services/shared/pyproject.toml",
        *_PYTHON_ROOT,
    ],
    # the forms service (feature 003): ruff, pytest against Postgres, and its image
    "forms": [
        "services/forms/",
        "services/shared/",
        "web/remotes/forms/tests/fieldTypes.json",  # checked against the service
        "web/packages/checklist/tests/scoreCases.json",  # shared with the web package
        *_PYTHON_ROOT,
    ],
    "forms_image": [
        "services/forms/Dockerfile",
        "services/forms/pyproject.toml",
        "services/shared/pyproject.toml",
        *_PYTHON_ROOT,
    ],
    # the schedules service (feature 004): ruff, pytest against Postgres, and its image
    "schedules": ["services/schedules/", "services/shared/", *_PYTHON_ROOT],
    "schedules_image": [
        "services/schedules/Dockerfile",
        "services/schedules/pyproject.toml",
        "services/shared/pyproject.toml",
        *_PYTHON_ROOT,
    ],
    # the audits service (feature 005): ruff, pytest against Postgres, and its image
    "audits": [
        "services/audits/",
        "services/shared/",
        "web/packages/checklist/tests/scoreCases.json",  # shared with the web package
        "web/packages/checklist/tests/submitCases.json",
        "web/packages/checklist/tests/marksCases.json",
        "web/packages/checklist/tests/answerCases.json",
        *_PYTHON_ROOT,
    ],
    "audits_image": [
        "services/audits/Dockerfile",
        "services/audits/pyproject.toml",
        "services/shared/pyproject.toml",
        *_PYTHON_ROOT,
    ],
    # the actions service (feature 006): ruff, pytest against Postgres, and its image
    "actions": ["services/actions/", "services/shared/", *_PYTHON_ROOT],
    "actions_image": [
        "services/actions/Dockerfile",
        "services/actions/pyproject.toml",
        "services/shared/pyproject.toml",
        *_PYTHON_ROOT,
    ],
    # the reports service (feature 006 T18): ruff, pytest against Postgres, and its image
    "reports": ["services/reports/", "services/shared/", *_PYTHON_ROOT],
    "reports_image": [
        "services/reports/Dockerfile",
        "services/reports/pyproject.toml",
        "services/shared/pyproject.toml",
        *_PYTHON_ROOT,
    ],
    # 006 T23: the notifications service; its deploys come with T28, its e2e with T29
    "notifications": ["services/notifications/", "services/shared/", *_PYTHON_ROOT],
    "notifications_image": [
        "services/notifications/Dockerfile",
        "services/notifications/pyproject.toml",
        "services/shared/pyproject.toml",
        *_PYTHON_ROOT,
    ],
    # 007 T7: the analytics service; its deploys come with T23, its e2e with T24
    "analytics": ["services/analytics/", "services/shared/", *_PYTHON_ROOT],
    "analytics_image": [
        "services/analytics/Dockerfile",
        "services/analytics/pyproject.toml",
        "services/shared/pyproject.toml",
        *_PYTHON_ROOT,
    ],
    # 009 T2: the workflows service; its image, deploys and e2e came with T6
    "workflows": ["services/workflows/", "services/shared/", *_PYTHON_ROOT],
    "workflows_image": [
        "services/workflows/Dockerfile",
        "services/workflows/pyproject.toml",
        "services/shared/pyproject.toml",
        *_PYTHON_ROOT,
    ],
    # 009 T8: the media service; T10 added its image, deploys and e2e
    "media": ["services/media/", "services/shared/", *_PYTHON_ROOT],
    # 010 T1: the copilot service; T10 added its image and deploy job, T13 its e2e
    "copilot": ["services/copilot/", "services/shared/", *_PYTHON_ROOT],
    "copilot_image": [
        "services/copilot/Dockerfile",
        "services/copilot/pyproject.toml",
        "services/shared/pyproject.toml",
        *_PYTHON_ROOT,
    ],
    # 033 T3: the joining service: invitations by email and the people who accept them
    "joining": ["services/joining/", "services/shared/", *_PYTHON_ROOT],
    "joining_image": [
        "services/joining/Dockerfile",
        "services/joining/pyproject.toml",
        "services/shared/pyproject.toml",
        *_PYTHON_ROOT,
    ],
    "media_image": [
        "services/media/Dockerfile",
        "services/media/pyproject.toml",
        "services/shared/pyproject.toml",
        *_PYTHON_ROOT,
    ],
    # one pnpm install; lint, test and build of the affected workspace packages
    "web": [
        "web/",
        *_WEB_ROOT,
        "services/platform/openapi.json",
        "services/forms/openapi.json",
        "services/schedules/openapi.json",
        "services/audits/openapi.json",
        "services/actions/openapi.json",
        "services/reports/openapi.json",
        "services/notifications/openapi.json",
        "services/analytics/openapi.json",
        "services/workflows/openapi.json",
        "services/media/openapi.json",
        "services/copilot/openapi.json",
        "services/joining/openapi.json",
        "docs/public-api/openapi.json",  # the configuration remote's reference page tests
    ],
    # a root setting every web package reads: run every package, not only the affected ones
    "web_all": _WEB_ROOT,
    # deploy targets
    "host": ["web/host/", "web/packages/", *_WEB_ROOT],
    "configuration": [
        "web/remotes/configuration/",
        "web/packages/",
        "web/tools/manifest/",
        "services/platform/openapi.json",
        "docs/public-api/openapi.json",
        *_WEB_ROOT,
    ],
    "forms_remote": [
        "web/remotes/forms/",
        "web/packages/",
        "web/tools/manifest/",
        "services/forms/openapi.json",
        "services/platform/openapi.json",
        # 010 T11: Create with AI and Convert document
        "services/copilot/openapi.json",
        *_WEB_ROOT,
    ],
    # the schedules remote (feature 004); deployed by deploy-schedules-remote
    "schedules_remote": [
        "web/remotes/schedules/",
        "web/packages/",
        "web/tools/manifest/",
        "services/schedules/openapi.json",
        "services/platform/openapi.json",
        "services/forms/openapi.json",
        *_WEB_ROOT,
    ],
    # the audits remote (feature 005); deployed by deploy-audits-remote (T17)
    "audits_remote": [
        "web/remotes/audits/",
        "web/packages/",
        "web/tools/manifest/",
        "services/audits/openapi.json",
        "services/platform/openapi.json",
        "services/actions/openapi.json",
        *_WEB_ROOT,
    ],
    # the actions remote (feature 006); its deploy job comes with T28, its e2e with T29
    "actions_remote": [
        "web/remotes/actions/",
        "web/packages/",
        "web/tools/manifest/",
        "services/actions/openapi.json",
        "services/platform/openapi.json",
        "services/forms/openapi.json",
        *_WEB_ROOT,
    ],
    # the reports remote (feature 006 T22); its deploy job comes with T28, its e2e with T29
    "reports_remote": [
        "web/remotes/reports/",
        "web/packages/",
        "web/tools/manifest/",
        "services/reports/openapi.json",
        "services/platform/openapi.json",
        "services/forms/openapi.json",
        *_WEB_ROOT,
    ],
    # the notifications remote (feature 006 T26); its deploy job comes with T28, its e2e with T29
    "notifications_remote": [
        "web/remotes/notifications/",
        "web/packages/",
        "web/tools/manifest/",
        "services/notifications/openapi.json",
        "services/platform/openapi.json",
        "services/forms/openapi.json",
        *_WEB_ROOT,
    ],
    # the analytics remote (feature 007 T17); its deploy job comes with T23, its e2e with T25
    "analytics_remote": [
        "web/remotes/analytics/",
        "web/packages/",
        "web/tools/manifest/",
        "services/analytics/openapi.json",
        # 010 T12: the AI insights tab
        "services/copilot/openapi.json",
        *_WEB_ROOT,
    ],
    # the workflows remote (feature 009 T5); its deploy job and e2e came with T6
    "workflows_remote": [
        "web/remotes/workflows/",
        "web/packages/",
        "web/tools/manifest/",
        "services/workflows/openapi.json",
        "services/platform/openapi.json",
        "services/forms/openapi.json",
        *_WEB_ROOT,
    ],
    # the media remote (feature 009 T10): gallery and media reports
    "media_remote": [
        "web/remotes/media/",
        "web/packages/",
        "web/tools/manifest/",
        "services/media/openapi.json",
        "services/platform/openapi.json",
        *_WEB_ROOT,
    ],
    # the copilot remote (feature 010 T9): Copilot page and AI settings
    "copilot_remote": [
        "web/remotes/copilot/",
        "web/packages/",
        "web/tools/manifest/",
        "services/copilot/openapi.json",
        *_WEB_ROOT,
    ],
    # the support remote (feature 027): Help and the staff pages
    "support_remote": [
        "web/remotes/support/",
        "web/packages/",
        "web/tools/manifest/",
        "services/platform/openapi.json",
        *_WEB_ROOT,
    ],
    # 033 T4: the joining remote: the page behind an invitation, and the pages that send them
    "joining_remote": [
        "web/remotes/joining/",
        "web/packages/",
        "web/tools/manifest/",
        "services/joining/openapi.json",
        "services/platform/openapi.json",
        *_WEB_ROOT,
    ],
    "infra": [
        "deploy/",
        # the SNS subscriptions' filter policies are built from ROUTES (005 T17)
        "services/shared/src/getaudits_shared/events.py",
        *_PYTHON_ROOT,
    ],
    "templates": [
        "services/_template/",
        "web/remotes/_template/",
        "services/shared/",
        "web/packages/",
        "web/tools/checks/",
        "tools/check_templates.py",
        "tools/tests/test_templates.py",
    ],
    "e2e": [
        "web/e2e/",
        "web/host/",
        "web/remotes/configuration/",
        "web/remotes/forms/",
        "web/remotes/schedules/",
        "web/remotes/audits/",
        "web/remotes/workflows/",
        "web/remotes/media/",
        # 010 T13: Copilot on the local stack with the scripted model.
        "web/remotes/copilot/",
        "web/remotes/support/",
        "web/remotes/joining/",
        "web/packages/",
        "web/tools/manifest/",
        "services/platform/",
        "services/forms/",
        "services/schedules/",
        "services/audits/",
        "services/actions/",
        "services/reports/",
        "services/notifications/",
        "services/workflows/",
        "services/media/",
        "services/copilot/",
        "services/joining/",
        "services/shared/",
        "tools/local-stack.py",
        "pnpm-lock.yaml",
        "uv.lock",
    ],
}

PIPELINE = [".github/workflows/ci.yml", "tools/ci_changes.py"]


def _matches(path: str, pattern: str) -> bool:
    return path.startswith(pattern) if pattern.endswith("/") else path == pattern


def areas(paths: list[str] | None) -> dict[str, bool]:
    """Area name to whether the change set needs it; None (unknown) needs everything."""
    if paths is None or any(p in PIPELINE for p in paths):
        return dict.fromkeys(AREAS, True)
    return {
        name: any(_matches(p, pattern) for p in paths for pattern in patterns)
        for name, patterns in AREAS.items()
    }


def changed_files(base: str, head: str) -> list[str] | None:
    """Files changed between base and head, or None when the base is unknown."""
    if not base or set(base) == {"0"}:
        return None
    try:
        out = subprocess.run(  # noqa: S603 (fixed git command, shas from the CI event)
            ["git", "diff", "--name-only", f"{base}...{head}"],  # noqa: S607 (git on PATH)
            check=True,
            capture_output=True,
            text=True,
        ).stdout
    except subprocess.CalledProcessError:
        return None
    return [line for line in out.splitlines() if line]


def output_lines(result: dict[str, bool]) -> list[str]:
    return [f"{name}={'true' if needed else 'false'}" for name, needed in result.items()]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--base", default="")
    parser.add_argument("--head", default="HEAD")
    args = parser.parse_args(argv)
    result = areas(changed_files(args.base, args.head))
    print("\n".join(output_lines(result)))
    needed = ", ".join(n for n, v in result.items() if v) or "none"
    print(f"CI areas needed: {needed}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
