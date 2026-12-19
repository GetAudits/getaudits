"""Task T30: every commit message references its board item, and the reference is a real one."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

TOOL = Path(__file__).resolve().parents[1] / "check_commit_links.py"
_spec = importlib.util.spec_from_file_location("check_commit_links", TOOL)
assert _spec is not None and _spec.loader is not None
links = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(links)

# Board as the lookup sees it: number -> issue type, "PR" for a pull request, missing for none.
BOARD = {1: "Feature", 2: "User Story", 13: "Task", 44: "Epic", 50: "Sub-task", 39: "PR", 60: None}


def lookup(number: int) -> str | None:
    if number not in BOARD:
        raise KeyError(number)
    return BOARD[number]


@pytest.mark.parametrize(
    "message,expected",
    [
        ("001 T7: RLS tests (#13)", {13}),
        ("001 T7: RLS tests\n\nRefs #13, closes #2", {13, 2}),
        ("Part of GetAudits/getaudits#44", {44}),
        ("see https://github.com/GetAudits/getaudits/issues/13", {13}),
        ("colour #fff and anchor a#5 are not references", set()),
        ("no reference at all", set()),
    ],
)
def test_references_are_found(message: str, expected: set[int]) -> None:
    assert links.references(message) == expected


@pytest.mark.parametrize(
    "message", ["Merge branch 'main' into feature/x", "Merge origin/main into feature/x"]
)
def test_merge_commits_are_exempt(message: str) -> None:
    assert links.check_message(message, "feature/001-x", lookup, exempt=True) == []


def test_one_parent_commit_named_merge_is_not_exempt() -> None:
    errors = links.check_message("Merge in my changes", "feature/001-x", lookup)
    assert errors and "no board item" in errors[0]


def test_commits_exempts_merges_and_empty_commits(tmp_path: Path) -> None:
    import shutil
    import subprocess

    git = shutil.which("git")
    if git is None:
        pytest.skip("git is needed")

    def run(*args: str) -> str:
        return subprocess.run(  # noqa: S603 (test helper, fixed git commands)
            [git, "-C", str(tmp_path), "-c", "user.name=t", "-c", "user.email=t@t", *args],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()

    run("init", "-q", "-b", "main")
    run("commit", "-q", "--allow-empty", "-m", "base (#1)")
    run("switch", "-q", "-c", "side")
    (tmp_path / "side.txt").write_text("side", encoding="utf-8")
    run("add", "side.txt")
    run("commit", "-q", "-m", "Merge in my changes")
    run("switch", "-q", "main")
    (tmp_path / "main.txt").write_text("main", encoding="utf-8")
    run("add", "main.txt")
    run("commit", "-q", "-m", "main work (#2)")
    run("commit", "-q", "--allow-empty", "-m", "Initial plan")
    run("merge", "-q", "--no-ff", "side", "-m", "Merge branch 'side'")
    base = run("rev-list", "--max-parents=0", "HEAD")
    import os

    cwd = os.getcwd()
    os.chdir(tmp_path)
    try:
        found = dict(links.commits(f"{base}..HEAD"))
    finally:
        os.chdir(cwd)
    assert found["Merge branch 'side'"] is True
    assert found["Merge in my changes"] is False
    assert found["main work (#2)"] is False
    # An empty commit (such as the Copilot agent's first "Initial plan") changes no file.
    assert found["Initial plan"] is True


def test_message_without_reference_fails() -> None:
    errors = links.check_message("001 T7: RLS tests", "feature/001-x", lookup)
    assert errors and "no board item" in errors[0]


@pytest.mark.parametrize("number", [13, 2, 50])
def test_feature_branch_accepts_task_story_and_sub_task(number: int) -> None:
    assert links.check_message(f"work (#{number})", "feature/001-x", lookup) == []


@pytest.mark.parametrize("number", [1, 44])
def test_feature_branch_refuses_feature_or_epic_alone(number: int) -> None:
    errors = links.check_message(f"work (#{number})", "feature/001-x", lookup)
    assert errors and "Task, User Story or Sub-task" in errors[0]


@pytest.mark.parametrize("branch", ["spec/002-x", "docs/x", "chore/x", "fix/x"])
@pytest.mark.parametrize("number", [1, 44, 13])
def test_other_branches_accept_any_typed_board_issue(branch: str, number: int) -> None:
    assert links.check_message(f"work (#{number})", branch, lookup) == []


@pytest.mark.parametrize(
    "number,reason", [(39, "pull request"), (60, "no issue type"), (99, "not found")]
)
def test_bad_references_fail(number: int, reason: str) -> None:
    errors = links.check_message(f"work (#{number})", "docs/x", lookup)
    assert errors and reason in errors[0]


def test_one_good_reference_is_enough() -> None:
    assert links.check_message("work (#39) refs #13", "feature/001-x", lookup) == []


def test_hook_mode_only_needs_a_reference() -> None:
    assert links.has_reference("001 T30: guardrail (#58)")
    assert not links.has_reference("001 T30: guardrail")
    assert not links.has_reference("Merge in my changes")


ROOT = TOOL.parents[1]


def test_ci_runs_the_check_on_pull_requests() -> None:
    # Part of the changes job, the first node of ci.yml (one job instead of a workflow).
    text = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    assert "Each commit names a board issue" in text
    assert "issues: read" in text
    assert "python3 tools/check_commit_links.py" in text
    assert "--branch" in text


def test_local_hook_requires_a_reference() -> None:
    text = (ROOT / ".githooks/commit-msg").read_text(encoding="utf-8")
    assert "Blocked: reference the board item" in text
    # Only a real merge is exempt, never a subject that starts with "Merge".
    assert "MERGE_HEAD" in text
    assert "^Merge " not in text


def test_ci_passes_the_branch_name_through_the_environment() -> None:
    text = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    assert "HEAD_BRANCH: ${{ github.head_ref }}" in text
    assert '--branch "$HEAD_BRANCH"' in text
    assert '--branch "${{ github.head_ref }}"' not in text
