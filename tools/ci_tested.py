"""Was this merged commit already tested as it is? (#477)

After an automatic merge, CI on main deploys what changed. The e2e suite has already passed on
the pull request, so running it again only repeats work, unless the merged code differs from
what was tested. This prints ``tested=true`` only when all of these hold:

- the commit is the squash merge of a pull request;
- a CI run on that pull request's head commit, triggered by the pull request, succeeded;
- the merged commit has exactly the files of that head commit (same git tree), so main had not
  moved in between in a way the head did not already contain.

Anything else, a lookup or git error included, prints ``tested=false`` and the full run goes on.
The output line is meant for ``$GITHUB_OUTPUT``.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import urllib.request
from collections.abc import Callable

CI_PATH = ".github/workflows/ci.yml"

# GET a GitHub API path (relative to the repository), return the decoded JSON.
Api = Callable[[str], object]
# The git tree id of a commit, or None when it cannot be read.
Tree = Callable[[str], "str | None"]


def tested_head(sha: str, api: Api) -> str | None:
    """The head commit of the pull request merged as ``sha``, when CI passed on it."""
    pulls = api(f"commits/{sha}/pulls")
    head = None
    for pull in pulls if isinstance(pulls, list) else []:
        if pull.get("merged_at") and pull.get("merge_commit_sha") == sha:
            head = pull["head"]["sha"]
            break
    if head is None:
        return None
    runs = api(f"actions/runs?head_sha={head}&event=pull_request&status=success&per_page=100")
    for run in runs.get("workflow_runs", []) if isinstance(runs, dict) else []:
        if run.get("path") == CI_PATH and run.get("conclusion") == "success":
            return head
    return None


def is_tested(sha: str, api: Api, tree: Tree) -> bool:
    try:
        head = tested_head(sha, api)
        if head is None:
            return False
        merged, tested = tree(sha), tree(head)
    except Exception as error:  # any doubt means a full run
        print(f"lookup failed, running everything: {error}", file=sys.stderr)
        return False
    return merged is not None and merged == tested


def github_api(repo: str, token: str) -> Api:
    def get(path: str) -> object:
        request = urllib.request.Request(
            f"https://api.github.com/repos/{repo}/{path}",
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json",
            },
        )
        with urllib.request.urlopen(request, timeout=30) as response:  # noqa: S310 (same)
            return json.load(response)

    return get


def git_tree(sha: str) -> str | None:
    # The head commit may only exist on the pull request ref; fetch it by id first.
    subprocess.run(  # noqa: S603 (fixed git arguments)
        ["git", "fetch", "--quiet", "--depth=1", "origin", sha],  # noqa: S607
        check=False,
        capture_output=True,
    )
    found = subprocess.run(  # noqa: S603 (fixed git arguments)
        ["git", "rev-parse", f"{sha}^{{tree}}"],  # noqa: S607
        check=False,
        capture_output=True,
        text=True,
    )
    return found.stdout.strip() or None if found.returncode == 0 else None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True)
    parser.add_argument("--sha", required=True)
    args = parser.parse_args(argv)
    token = os.environ.get("GH_TOKEN", "")
    tested = bool(token) and is_tested(args.sha, github_api(args.repo, token), git_tree)
    print(f"tested={'true' if tested else 'false'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
