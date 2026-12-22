"""The main run skips e2e only for code that already passed CI as it is (#477)."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import ci_tested

MERGED = "a" * 40
HEAD = "b" * 40


def api_for(pulls: object, runs: object):
    def get(path: str) -> object:
        if path == f"commits/{MERGED}/pulls":
            return pulls
        if path.startswith(f"actions/runs?head_sha={HEAD}&event=pull_request&status=success"):
            return runs
        raise AssertionError(f"unexpected call {path}")

    return get


PULL = [{"merged_at": "2026-12-22T11:00:00Z", "merge_commit_sha": MERGED, "head": {"sha": HEAD}}]
PASSED = {"workflow_runs": [{"path": ci_tested.CI_PATH, "conclusion": "success"}]}


def same_tree(sha: str) -> str:
    return "t1"


def test_a_merge_of_a_passed_head_with_the_same_files_is_tested() -> None:
    assert ci_tested.is_tested(MERGED, api_for(PULL, PASSED), same_tree)


def test_main_moved_so_the_files_differ_and_everything_runs() -> None:
    trees = {MERGED: "t1", HEAD: "t2"}
    assert not ci_tested.is_tested(MERGED, api_for(PULL, PASSED), trees.get)


def test_no_passing_ci_run_on_the_head_means_everything_runs() -> None:
    other = {
        "workflow_runs": [{"path": ".github/workflows/review-bot.yml", "conclusion": "success"}]
    }
    assert not ci_tested.is_tested(MERGED, api_for(PULL, other), same_tree)
    assert not ci_tested.is_tested(MERGED, api_for(PULL, {"workflow_runs": []}), same_tree)


def test_a_commit_that_is_not_a_merged_pull_request_runs_everything() -> None:
    assert not ci_tested.is_tested(MERGED, api_for([], PASSED), same_tree)
    open_pull = [{"merged_at": None, "merge_commit_sha": MERGED, "head": {"sha": HEAD}}]
    assert not ci_tested.is_tested(MERGED, api_for(open_pull, PASSED), same_tree)
    other_merge = [{"merged_at": "x", "merge_commit_sha": "c" * 40, "head": {"sha": HEAD}}]
    assert not ci_tested.is_tested(MERGED, api_for(other_merge, PASSED), same_tree)


def test_a_lookup_error_or_an_unreadable_tree_runs_everything() -> None:
    def broken(path: str) -> object:
        raise OSError("api down")

    assert not ci_tested.is_tested(MERGED, broken, same_tree)
    assert not ci_tested.is_tested(MERGED, api_for(PULL, PASSED), lambda sha: None)


def test_without_a_token_it_answers_false(capsys, monkeypatch) -> None:
    monkeypatch.delenv("GH_TOKEN", raising=False)
    assert ci_tested.main(["--repo", "o/r", "--sha", MERGED]) == 0
    assert capsys.readouterr().out.strip() == "tested=false"
