"""Task T31: the review bot runs on pull requests, reviews only, and skips without a key."""

from __future__ import annotations

import re
from pathlib import Path

WORKFLOW = Path(__file__).resolve().parents[2] / ".github" / "workflows" / "review-bot.yml"
TEXT = WORKFLOW.read_text(encoding="utf-8")


def test_runs_on_pull_requests_only() -> None:
    triggers = TEXT.split("\njobs:\n", 1)[0]
    assert "pull_request:" in triggers
    assert "push:" not in triggers
    assert "pull_request_target" not in TEXT, "never run untrusted code with secrets"


def test_skips_drafts_and_superseded_runs() -> None:
    assert "github.event.pull_request.draft == false" in TEXT
    assert "cancel-in-progress: true" in TEXT


def test_least_privilege() -> None:
    top = TEXT.split("\njobs:\n", 1)[0]
    assert re.search(r"^permissions:\n  contents: read$", top, flags=re.MULTILINE)
    assert "pull-requests: write" in TEXT
    assert "contents: write" not in TEXT
    assert "id-token: write" not in TEXT


def test_skips_quietly_until_a_key_is_set() -> None:
    assert "secrets.ANTHROPIC_API_KEY" in TEXT
    assert "secrets.CLAUDE_CODE_OAUTH_TOKEN" in TEXT
    assert "if: steps.key.outputs.present == 'true'" in TEXT


def test_reviews_only_with_read_tools() -> None:
    tools = re.search(r'--allowedTools "([^"]+)"', TEXT)
    assert tools is not None
    allowed = tools.group(1).split(",")
    assert all(
        t.startswith(("mcp__github_inline_comment__", "Bash(gh pr ", "Read", "Grep", "Glob"))
        for t in allowed
    ), allowed
    assert not any("git push" in t or "gh pr merge" in t or "Edit" in t for t in allowed)


def test_reviews_against_the_project_rules() -> None:
    for source in ("CLAUDE.md", "specs/constitution.md", "tasks.md"):
        assert source in TEXT
