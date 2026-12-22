"""Task T31: green pull requests merge automatically (no approval gate; product owner,
19-12-2026). Only an explicit "changes" verdict from the review bot, a draft, the opt-out label
or a check that is not green holds a pull request back."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

TOOL = Path(__file__).resolve().parents[1] / "automerge.py"
_spec = importlib.util.spec_from_file_location("automerge", TOOL)
assert _spec is not None and _spec.loader is not None
am = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(am)

GREEN = [
    {"name": "checks", "status": "completed", "conclusion": "success"},
    {"name": "board-links", "status": "completed", "conclusion": "success"},
    {"name": "deploy", "status": "completed", "conclusion": "skipped"},
    {"name": "gate", "status": "in_progress", "conclusion": None},  # the job running this, ignored
]


def decide(**overrides: object) -> tuple[bool, str]:
    pr = {"branch": "feature/001-x", "labels": [], "draft": False, "verdict": "pass"}
    pr.update(overrides)
    return am.decide(
        branch=str(pr["branch"]),
        labels=list(pr["labels"]),  # type: ignore[arg-type]
        draft=bool(pr["draft"]),
        verdict=str(pr["verdict"]),
        checks=list(pr.get("checks", GREEN)),  # type: ignore[arg-type]
        changes_requested=list(pr.get("changes_requested", [])),  # type: ignore[arg-type]
    )


@pytest.mark.parametrize(
    "branch",
    [
        "feature/001-x",
        "fix/x",
        "chore/x",
        "docs/x",
        "spike/x",
        "spec/003-x",
        "research/003-x",
        "plan/003-x",
    ],
)
def test_clean_green_pull_request_merges(branch: str) -> None:
    assert decide(branch=branch) == (True, "ready")


def test_other_branch_names_never_merge() -> None:
    ok, reason = decide(branch="main")
    assert not ok and "branch" in reason


@pytest.mark.parametrize("verdict", ["pass", "", "skipped"])
def test_no_approval_needed_when_the_bot_did_not_object(verdict: str) -> None:
    assert decide(verdict=verdict) == (True, "ready")


def test_bot_findings_hold_the_merge() -> None:
    ok, reason = decide(verdict="changes")
    assert not ok and "review" in reason


def test_a_failed_review_check_holds_the_merge() -> None:
    checks = [*GREEN, {"name": "review", "status": "completed", "conclusion": "failure"}]
    ok, reason = decide(checks=checks)
    assert not ok and "review" in reason


def test_draft_and_opt_out_label_never_merge() -> None:
    assert decide(draft=True)[0] is False
    ok, reason = decide(labels=["no-automerge"])
    assert not ok and "no-automerge" in reason


def test_failed_check_blocks() -> None:
    checks = [*GREEN, {"name": "test", "status": "completed", "conclusion": "failure"}]
    ok, reason = decide(checks=checks)
    assert not ok and "test" in reason


def test_pending_check_blocks() -> None:
    checks = [*GREEN, {"name": "build", "status": "queued", "conclusion": None}]
    ok, reason = decide(checks=checks)
    assert not ok and "build" in reason


def test_no_other_checks_blocks() -> None:
    ok, reason = decide(checks=[GREEN[-1]])
    assert not ok and "no checks" in reason


def test_merge_body_drops_attribution_lines() -> None:
    messages = [
        "001 T7: RLS tests (#13)\n\nCo-authored-by: Someone <a@b.c>",
        "Merge branch 'main' into feature/x",
        "001 T8: me endpoint (#14)\n\nGenerated with [Claude Code](https://x)",
    ]
    body = am.merge_body(messages)
    assert "001 T7: RLS tests (#13)" in body
    assert "001 T8: me endpoint (#14)" in body
    assert "co-authored-by" not in body.lower()
    assert "generated with" not in body.lower()
    assert "Merge branch" not in body


def test_to_close_keeps_each_issue_once_in_order() -> None:
    refs = [{"number": 141}, {"number": 13}, {"number": 141}, {"url": "no number"}]
    assert am.to_close(refs) == [141, 13]


def test_close_issues_closes_only_open_ones(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[str, ...]] = []
    states = {"141": "OPEN", "13": "CLOSED"}

    def fake_gh(*args: str) -> str:
        calls.append(args)
        return states[args[2]] + "\n" if args[1] == "view" else ""

    monkeypatch.setattr(am, "gh", fake_gh)
    am.close_issues("GetAudits/getaudits", 154, [141, 13])
    closed = [c[2] for c in calls if c[1] == "close"]
    assert closed == ["141"]
    close = next(c for c in calls if c[1] == "close")
    assert "completed" in close and "Closed by #154, merged automatically." in close


def test_start_deploy_runs_ci_on_main_from_the_commit_before_the_merge(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[tuple[str, ...]] = []

    def fake_gh(*args: str) -> str:
        calls.append(args)
        if args[0] == "pr":
            return "abc123\n"
        if args[0] == "api":
            return "base456\n"
        return ""

    monkeypatch.setattr(am, "gh", fake_gh)
    am.start_deploy("GetAudits/getaudits", 7)
    run = calls[-1]
    assert run[:3] == ("workflow", "run", "ci.yml")
    assert "--ref" in run and run[run.index("--ref") + 1] == "main"
    assert "base=base456" in run
    assert calls[1] == ("api", "repos/GetAudits/getaudits/commits/abc123", "-q", ".parents[0].sha")


def test_start_deploy_failure_does_not_fail_the_merge(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_gh(*args: str) -> str:
        raise am.subprocess.CalledProcessError(1, "gh")

    monkeypatch.setattr(am, "gh", fake_gh)
    am.start_deploy("GetAudits/getaudits", 7)


def test_gate_job_may_start_the_deploy_run() -> None:
    ci = (Path(__file__).resolve().parents[2] / ".github/workflows/ci.yml").read_text(
        encoding="utf-8"
    )
    gate = ci[ci.index("tools/automerge.py") - 2500 : ci.index("tools/automerge.py")]
    assert "actions: write" in gate
    assert "INPUT_BASE: ${{ inputs.base }}" in ci


def test_gate_job_may_close_issues() -> None:
    ci = (Path(__file__).resolve().parents[2] / ".github/workflows/ci.yml").read_text(
        encoding="utf-8"
    )
    gate = ci[ci.index("tools/automerge.py") - 2500 : ci.index("tools/automerge.py")]
    assert "issues: write" in gate
    assert "closingIssuesReferences" in TOOL.read_text(encoding="utf-8")


def test_a_reviewer_asking_for_changes_holds_the_merge() -> None:
    ok, reason = decide(changes_requested=["codeant-ai[bot]"])
    assert ok is False
    assert reason == "changes requested by codeant-ai[bot]"


def test_requested_changes_counts_only_each_reviewers_latest_review() -> None:
    reviews = [
        {"author": {"login": "codeant-ai[bot]"}, "state": "CHANGES_REQUESTED"},
        {"author": {"login": "someone"}, "state": "COMMENTED"},
        {"author": {"login": "codeant-ai[bot]"}, "state": "APPROVED"},
        {"author": {"login": "person"}, "state": "CHANGES_REQUESTED"},
        {"author": {"login": "person"}, "state": "COMMENTED"},
    ]
    assert am.changes_requested(reviews) == ["person"]


def test_dismissed_review_no_longer_holds_the_merge() -> None:
    reviews = [
        {"author": {"login": "codeant-ai[bot]"}, "state": "CHANGES_REQUESTED"},
        {"author": {"login": "codeant-ai[bot]"}, "state": "DISMISSED"},
    ]
    assert am.changes_requested(reviews) == []


def test_keeps_waiting_while_changes_are_requested_and_checks_still_run() -> None:
    running = [{"name": "e2e", "status": "in_progress", "conclusion": None}]
    assert am.keep_waiting("feature/001-x", [], False, "", running) is True


def test_stops_waiting_when_changes_are_requested_and_checks_are_done() -> None:
    assert am.keep_waiting("feature/001-x", [], False, "", GREEN) is False


def test_keeps_waiting_only_for_running_checks_otherwise() -> None:
    running = [{"name": "e2e", "status": "in_progress", "conclusion": None}]
    assert am.keep_waiting("feature/001-x", [], False, "", running) is True
    assert am.keep_waiting("feature/001-x", ["no-automerge"], False, "", running) is False
