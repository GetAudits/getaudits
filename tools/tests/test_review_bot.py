"""Task T31: the review bot reviews pull requests, and merges only through tools/automerge.py."""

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
    review, merge = TEXT.split("\n  merge:\n", 1)
    assert "pull-requests: write" in review
    assert "contents: write" not in review, "the review job can only read and comment"
    assert "contents: write" in merge, "the merge job merges with the workflow token if needed"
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


def test_merge_runs_without_approval_unless_the_bot_objects() -> None:
    merge = TEXT.split("\n  merge:\n", 1)[1]
    assert "needs: review" in merge
    assert "needs.review.result == 'success'" in merge
    assert "needs.review.outputs.verdict != 'changes'" in merge
    assert "github.event.pull_request.draft == false" in merge
    assert "secrets.AUTOMERGE_TOKEN || github.token" in merge
    assert "python3 tools/automerge.py" in merge
    assert '--sha "${{ github.event.pull_request.head.sha }}"' in merge


def test_review_returns_a_verdict() -> None:
    assert "--json-schema" in TEXT
    assert '"enum":["pass","changes"]' in TEXT
    assert "fromJSON(steps.review.outputs.structured_output).verdict" in TEXT


def test_merge_never_overtakes_the_reviewed_commit() -> None:
    tool = (WORKFLOW.parents[2] / "tools" / "automerge.py").read_text(encoding="utf-8")
    assert '"--match-head-commit"' in tool
