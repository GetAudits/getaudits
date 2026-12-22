"""Merge a green pull request automatically (task T31).

No approval is needed (product owner, 19-12-2026: approval gates removed to deliver by
25-12-2026). Run by the gate job, the last node of ci.yml. It merges when every rule
holds:

- the branch type is one of the repository's types (feature, fix, chore, docs, spike, spec,
  research, plan);
- the pull request is not a draft and has no ``no-automerge`` label;
- the review bot did not return ``changes`` (a missing or skipped review does not block);
- no reviewer's standing review requests changes (CodeAnt AI or a person; CodeAnt AI was
  installed by the product owner, 20-12-2026);
- every other check on the reviewed commit finished green (success, skipped or neutral).

It waits for the other checks, then squash merges with ``--match-head-commit`` so a commit
pushed after the review is never merged unreviewed. The squash message keeps the commit
headlines (with their board references) and drops attribution lines.

After the merge it closes the issues the pull request names with ``Closes #N``. GitHub
does not do this for a merge made with the workflow token (19-12-2026: 67 done tasks were
left open that way), so the tool closes them itself.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time

MERGEABLE = ("feature/", "fix/", "chore/", "docs/", "spike/", "spec/", "research/", "plan/")
OWN_JOBS = {"gate"}  # the ci.yml job running this tool, never waited on
GREEN = {"success", "skipped", "neutral"}
_ATTRIBUTION = re.compile(r"^\s*co-authored-by\s*:|generated with \[?claude", re.IGNORECASE)


def changes_requested(reviews: list[dict[str, object]]) -> list[str]:
    """Reviewers whose standing review asks for changes, in first-seen order.

    As on GitHub, a plain comment does not clear a request for changes; a later approval,
    dismissal or new request replaces it.
    """
    standing: dict[str, str] = {}
    for review in reviews:
        author = review.get("author") or {}
        login = str(author.get("login", "")) if isinstance(author, dict) else ""
        state = str(review.get("state", ""))
        if login and state in {"APPROVED", "CHANGES_REQUESTED", "DISMISSED"}:
            standing[login] = state
    return [login for login, state in standing.items() if state == "CHANGES_REQUESTED"]


def decide(
    branch: str,
    labels: list[str],
    draft: bool,
    verdict: str,
    checks: list[dict[str, object]],
    changes_requested: list[str] | None = None,
) -> tuple[bool, str]:
    if not branch.startswith(MERGEABLE):
        return False, f"branch '{branch}' is not a type the bot merges"
    if draft:
        return False, "draft pull request"
    if "no-automerge" in labels:
        return False, "labelled no-automerge"
    if verdict == "changes":
        return False, "the review bot asked for changes"
    if changes_requested:
        return False, "changes requested by " + ", ".join(changes_requested)
    others = [c for c in checks if c.get("name") not in OWN_JOBS]
    if not others:
        return False, "no checks ran on this commit"
    pending = [str(c["name"]) for c in others if c.get("status") != "completed"]
    if pending:
        return False, "checks still running: " + ", ".join(sorted(pending))
    failed = [str(c["name"]) for c in others if c.get("conclusion") not in GREEN]
    if failed:
        return False, "checks not green: " + ", ".join(sorted(failed))
    return True, "ready"


def keep_waiting(
    branch: str,
    labels: list[str],
    draft: bool,
    verdict: str,
    checks: list[dict[str, object]],
) -> bool:
    """True while other checks are still running and nothing but those checks or a standing
    request for changes holds the merge: a reviewer may still approve or be dismissed before the
    checks finish, so the gate re-reads the reviews instead of stopping at once."""
    _, reason = decide(branch, labels, draft, verdict, checks, None)
    return reason.startswith("checks still running")


def merge_body(messages: list[str]) -> str:
    lines = []
    for message in messages:
        if message.startswith("Merge "):
            continue
        headline = message.splitlines()[0].strip() if message.strip() else ""
        if headline and not _ATTRIBUTION.search(headline):
            lines.append(f"- {headline}")
    return "\n".join(lines)


def to_close(references: list[dict[str, object]]) -> list[int]:
    """Issue numbers from the pull request's closing references, in order, once each."""
    numbers: list[int] = []
    for ref in references:
        number = ref.get("number")
        if isinstance(number, int) and number not in numbers:
            numbers.append(number)
    return numbers


def close_issues(repo: str, pr: int, numbers: list[int]) -> None:
    for number in numbers:
        state = gh("issue", "view", str(number), "-R", repo, "--json", "state", "-q", ".state")
        if state.strip() != "OPEN":
            continue
        gh(
            "issue",
            "close",
            str(number),
            "-R",
            repo,
            "--reason",
            "completed",
            "--comment",
            f"Closed by #{pr}, merged automatically.",
        )
        print(f"Closed #{number}.")


def gh(*args: str) -> str:
    return subprocess.run(  # noqa: S603 (fixed gh command in CI)
        ["gh", *args],  # noqa: S607 (gh is on the runner PATH)
        check=True,
        capture_output=True,
        text=True,
    ).stdout


def start_deploy(repo: str, pr: int) -> None:
    """Start CI on main for the merge. GitHub starts no workflow for a push made with the
    workflow token, but it does for a workflow_dispatch; the base is the commit main was on
    before the merge, so only the modules the merge changed are deployed."""
    try:
        merge = gh(
            "pr", "view", str(pr), "-R", repo, "--json", "mergeCommit", "-q", ".mergeCommit.oid"
        )
        base = gh("api", f"repos/{repo}/commits/{merge.strip()}", "-q", ".parents[0].sha")
        gh("workflow", "run", "ci.yml", "-R", repo, "--ref", "main", "-f", f"base={base.strip()}")
        print(f"Started the deploy run on main (base {base.strip()[:12]}).")
    except subprocess.CalledProcessError as error:
        print(f"::warning::Merged, but the deploy run did not start ({error}); run CI by hand.")


def check_runs(repo: str, sha: str) -> list[dict[str, object]]:
    data = json.loads(gh("api", f"repos/{repo}/commits/{sha}/check-runs?per_page=100"))
    return [
        {"name": r["name"], "status": r["status"], "conclusion": r["conclusion"]}
        for r in data["check_runs"]
    ]


def reviews(repo: str, pr: int) -> list[dict[str, object]]:
    """Every review on the pull request, oldest first (re-read on each wait, so a review
    posted while checks run still counts)."""
    data = json.loads(gh("pr", "view", str(pr), "-R", repo, "--json", "reviews"))
    return list(data.get("reviews") or [])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--repo", required=True)
    parser.add_argument("--pr", required=True, type=int)
    parser.add_argument("--sha", required=True, help="the commit the bot reviewed")
    parser.add_argument("--verdict", default="")
    parser.add_argument("--wait-minutes", type=int, default=30)
    args = parser.parse_args(argv)

    pr = json.loads(
        gh(
            "pr",
            "view",
            str(args.pr),
            "-R",
            args.repo,
            "--json",
            "headRefName,labels,isDraft,title,commits,closingIssuesReferences",
        )
    )
    branch, draft = pr["headRefName"], pr["isDraft"]
    labels = [label["name"] for label in pr["labels"]]

    deadline = time.monotonic() + args.wait_minutes * 60
    while True:
        checks = check_runs(args.repo, args.sha)
        requested = changes_requested(reviews(args.repo, args.pr))
        ok, reason = decide(branch, labels, draft, args.verdict, checks, requested)
        waiting = keep_waiting(branch, labels, draft, args.verdict, checks)
        if ok or not waiting or time.monotonic() > deadline:
            break
        time.sleep(30)

    if not ok:
        print(f"::notice::Not merged: {reason}.")
        return 0

    messages = [f"{c['messageHeadline']}\n\n{c.get('messageBody', '')}" for c in pr["commits"]]
    gh(
        "pr",
        "merge",
        str(args.pr),
        "-R",
        args.repo,
        "--squash",
        "--delete-branch",
        "--match-head-commit",
        args.sha,
        "--subject",
        f"{pr['title']} (#{args.pr})",
        "--body",
        merge_body(messages),
    )
    print(f"Merged #{args.pr}: every check is green.")
    close_issues(args.repo, args.pr, to_close(pr.get("closingIssuesReferences") or []))
    start_deploy(args.repo, args.pr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
