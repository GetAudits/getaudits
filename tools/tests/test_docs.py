"""Task T29 (AC-001-10, FR-001-16 to 20): the README and the runbook stay in step with the code.

The README must carry the commands `tools/check_templates.py` runs (that check proves they work
on a fresh copy), and the runbook must document every repository variable the workflows read
and every step that needs AWS.
"""

from __future__ import annotations

import importlib.util
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
README = (ROOT / "README.md").read_text(encoding="utf-8")
RUNBOOK = (ROOT / "docs" / "runbook.md").read_text(encoding="utf-8")

_spec = importlib.util.spec_from_file_location("check_templates", ROOT / "tools/check_templates.py")
assert _spec is not None and _spec.loader is not None
check = importlib.util.module_from_spec(_spec)
sys.modules["check_templates"] = check
_spec.loader.exec_module(check)


@pytest.mark.parametrize(
    "heading",
    [
        "## Local development",
        "## Start a new module",
        "## Infrastructure: cdk synth",
        "## Release and rollback of a remote",
        "## Deploying",
    ],
)
def test_readme_has_the_runbook_sections(heading: str) -> None:
    assert heading in README


@pytest.mark.parametrize("label,command", check.STEPS)
def test_readme_lists_every_template_command(label: str, command: list[str]) -> None:
    text = " ".join(command).replace("{name}", "<module>")
    assert text in README, f"README misses the {label} command: {text}"


@pytest.mark.parametrize(
    "text",
    [
        "pnpm e2e",
        "uv run python tools/check_templates.py",
        "cp -r services/_template services/<module>",
        "cp -r web/remotes/_template web/remotes/<module>",
        "federation-allowlist.json",
        "-c platform_image_tag=",
        "manifest.mjs rollback configuration",
        "manifest.mjs set-version configuration",
        "docs/runbook.md",
    ],
)
def test_readme_has_the_key_commands(text: str) -> None:
    assert text in README


def workflow_variables() -> set[str]:
    found: set[str] = set()
    for path in (ROOT / ".github" / "workflows").glob("*.yml"):
        found |= set(re.findall(r"vars\.([A-Z0-9_]+)", path.read_text(encoding="utf-8")))
    return found


def test_runbook_documents_every_repository_variable() -> None:
    variables = workflow_variables()
    assert variables, "expected the workflows to read repository variables"
    missing = sorted(v for v in variables if f"`{v}`" not in RUNBOOK)
    assert not missing, f"runbook misses {missing}"


@pytest.mark.parametrize(
    "item",
    [
        "region",
        "domain",
        "OIDC",
        "environment `dev`",
        "required reviewers",
        "cdk bootstrap",
        "getaudits-<stage>-base",
        "getaudits-<stage>-platform",
        "platform_api_domain",
        "first image",
        "Cognito",
        "tenant_id",
        "hosted UI domain",
        "DatabaseConnectionsCurrentlySessionPinned",
        "real phone",
        "A25",
        "A28",
    ],
)
def test_runbook_checklist_covers_every_aws_only_item(item: str) -> None:
    assert item in RUNBOOK


def test_runbook_marks_itself_as_not_run() -> None:
    # Nothing in the runbook has been run against AWS by the implementer (CLAUDE.md, Safety).
    assert "not been run against AWS" in RUNBOOK
