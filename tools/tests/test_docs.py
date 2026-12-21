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
        "## Forms module",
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
        # 003 T18: the forms service, its remote and access grants.
        "uv run python tools/local-stack.py forms",
        "uv run python -m getaudits_forms.export_openapi",
        "pnpm --filter @getaudits/remote-forms generate:api",
        "manifest.mjs add-remote",
        "X-Access-Grant",
        "GETAUDITS_ACCESS_JWKS_URL",
        "-c forms_image_tag=",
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
        "getaudits-<stage>-forms",
        "forms_api_domain",
        "AccessGrantKeyId",
        "getaudits-dev-forms-migrate",
        "Access grants (feature 003)",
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


# Feature 002, task T18 (FR-002-02, plan A4, A11, A12): configuration docs.

MIGRATION = ROOT / "docs" / "migration" / "action-names.md"


@pytest.mark.parametrize(
    "text",
    [
        "## Configuration module",
        "GETAUDITS_IDENTITY",
        "GETAUDITS_FAKE_IDENTITY_LOG",
        "python -m getaudits_platform.support seats",
        "python -m getaudits_platform.support transfer-owner",
        "python -m getaudits_platform.export_openapi",
        "remote-configuration generate:api",
        "docs/migration/action-names.md",
    ],
)
def test_readme_has_the_configuration_section(text: str) -> None:
    assert text in README


def test_action_names_map_every_catalogue_row() -> None:
    from getaudits_platform.features import CATALOGUE, LEVEL_VERBS

    text = MIGRATION.read_text(encoding="utf-8")
    for row in CATALOGUE:
        assert f"`{row.feature}`" in text, f"no row for {row.feature}"
        for verb in LEVEL_VERBS["full"]:
            assert f"`{row.entity}:portal:{verb}`" in text, f"{row.entity} misses {verb}"
    for recorded in ("read", "write", "create", "archive", "delete"):
        assert f"`{recorded}`" in text, f"recorded verb {recorded} not mapped"


@pytest.mark.parametrize(
    "item",
    [
        "GETAUDITS_USER_POOL_ID",
        "AdminCreateUser",
        "AdminDisableUser",
        "AdminEnableUser",
        "custom:tenant_id",
        "invite email",
        "support seats",
        "transfer-owner",
    ],
)
def test_runbook_has_the_cognito_invite_steps(item: str) -> None:
    assert item in RUNBOOK


# Feature 005, task T19: the audits docs.


@pytest.mark.parametrize(
    "text",
    [
        "## Audits module",
        "GETAUDITS_AUDIT_FILES_BUCKET",
        "GETAUDITS_LOCAL_BLOBS_DIR",
        "tools/local-stack.py audits",
        "tools/local-stack.py consumer audits",
        "tools/local-stack.py consumer schedules",
        "tools/local-stack.py relay",
        "python -m getaudits_audits.export_openapi",
        "remote-audits generate:api",
    ],
)
def test_readme_has_the_audits_section(text: str) -> None:
    assert text in README


def test_screen_coverage_marks_the_audits_screens_built() -> None:
    coverage = (ROOT / "specs" / "screen-coverage.md").read_text(encoding="utf-8")
    for screen in ("Start a new audit", "Run and submit an audit", "Manage reports list"):
        row = next(line for line in coverage.splitlines() if line.startswith(f"| {screen}"))
        assert "| Built" in row, row


@pytest.mark.parametrize(
    "text",
    [
        "## Analytics module",
        "tools/local-stack.py consumer analytics",
        "python -m getaudits_analytics.export_openapi",
        "remote-analytics generate:api",
        "Checklist kind to Incident",
        "feature 010 (see Copilot and AI below)",
    ],
)
def test_readme_has_the_analytics_section(text: str) -> None:
    assert text in README


@pytest.mark.parametrize(
    "text",
    [
        "## Copilot and AI (010)",
        "AI draft. Check it before you rely on it.",
        "GETAUDITS_AI_BACKEND=scripted",
        "web/e2e/stack/copilotScript.mjs",
        "web/e2e/tests/copilot.spec.ts",
        "python -m getaudits_copilot.export_openapi",
        "`ai_model`, `ai_region` and `ai_monthly_tokens`",
    ],
)
def test_readme_has_the_copilot_section(text: str) -> None:
    """010 T13."""
    assert text in README


@pytest.mark.parametrize(
    "text",
    [
        "**Copilot on Amazon Bedrock (feature 010).**",
        "`ai_region`",
        "`ai_model`",
        "ai_monthly_tokens=<tokens>",
        "`bedrock-mantle:CallWithBearerToken`",
        "`inference_geo`",
    ],
)
def test_runbook_checks_copilot_on_a_real_account(text: str) -> None:
    """010 T13: model access, region and allowance."""
    runbook = (ROOT / "docs" / "runbook.md").read_text(encoding="utf-8")
    assert text in runbook.split("## 4. Checks that need a real account", 1)[1]


def test_screen_coverage_marks_the_analytics_screens_built() -> None:
    coverage = (ROOT / "specs" / "screen-coverage.md").read_text(encoding="utf-8")
    rows = coverage.split("## Analytics (007)", 1)[1].split("\n## ", 1)[0]
    table = [line for line in rows.splitlines() if line.startswith("| ") and "---" not in line]
    screens = table[1:]
    assert len(screens) >= 5
    for row in screens:
        assert "| Built" in row, row


def test_runbook_first_deploy_covers_every_service_stack() -> None:
    """CodeAnt on #371 and #372: in section 3 every service stack has its own deploy step, its
    image tag in the first base deploy, a named migration function and its CloudFront route."""
    stacks = sorted(
        p.name
        for p in (ROOT / "services").iterdir()
        if (p / "Dockerfile").exists() and not p.name.startswith("_")
    )
    first = RUNBOOK.split("## 3. First deploy", 1)[1].split("## 4.", 1)[0]
    for name in stacks:
        assert f"{name}_image_tag=first" in first, name
        assert f"**`getaudits-<stage>-{name}`**" in first, name
        assert f"getaudits-dev-{name}-migrate" in first or name == "platform", name
        assert f"{name}_api_domain=<{name} ApiDomain>" in first, name


@pytest.mark.parametrize(
    "text",
    [
        "### Get started and the template library",
        "GETAUDITS_TEMPLATE_REQUESTS_BUCKET",
        "GETAUDITS_SUPPORT_EMAIL",
        "python -m getaudits_forms.support",
        "services/forms/src/getaudits_forms/library",
    ],
)
def test_readme_has_the_get_started_section(text: str) -> None:
    assert text in README


def test_screen_coverage_marks_the_copilot_screens_built() -> None:
    """010 T14."""
    coverage = (ROOT / "specs" / "screen-coverage.md").read_text(encoding="utf-8")
    rows = coverage.split("## Copilot and AI (010)", 1)[1].split("\n## ", 1)[0]
    table = [line for line in rows.splitlines() if line.startswith("| ") and "---" not in line]
    screens = table[1:]
    names = [row.split("|")[1].strip() for row in screens]
    for name in ("Copilot (AI assistant)", "Create with AI", "Convert document"):
        assert name in names
    assert any(n.startswith("AI insights") for n in names)
    for row in screens:
        assert "| Built" in row, row


def test_screen_coverage_marks_the_get_started_screens_built() -> None:
    coverage = (ROOT / "specs" / "screen-coverage.md").read_text(encoding="utf-8")
    rows = coverage.split("## Get started and templates (008)", 1)[1].split("\n## ", 1)[0]
    table = [line for line in rows.splitlines() if line.startswith("| ") and "---" not in line]
    screens = table[1:]
    assert len(screens) >= 2
    for row in screens:
        assert "| Built" in row, row


@pytest.mark.parametrize(
    "text",
    [
        "## Public API",
        "docs/public-api/openapi.json",
        "/v1/openapi.json",
        "Authorization: Bearer <key>",
        "Retry-After",
        "best-effort",
        "24 hours",
        "Idempotency-Key",
        "uv run python tools/public_openapi.py",
        "tools/local-stack.py public",
    ],
)
def test_readme_has_the_public_api_section(text: str) -> None:
    """011 T13 (FR-011-06): keys, limits, rotation and the reference."""
    assert text in README


@pytest.mark.parametrize(
    "text",
    [
        "**`getaudits-<stage>-public-api`**",
        "`ApiUrl`",
        "**Public API keys (feature 011).**",
        "`gateway_unavailable`",
        "`key_revoked`",
        "429 with `Retry-After`",
    ],
)
def test_runbook_has_the_public_api_steps(text: str) -> None:
    assert text in RUNBOOK
