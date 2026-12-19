"""Every commit message references its board item (task T30).

Two modes:

- ``--hook <message file>`` (local ``commit-msg`` hook): the message must contain a ``#N``
  reference. No network.
- ``--range <base>..<head> --branch <name>`` (CI, pull requests): every commit in the range
  must reference at least one real board issue. On ``feature/*`` branches that issue must be a
  Task, User Story or Sub-task; on other branches any issue with an issue type counts. A pull
  request number is not a board item. Merge commits (more than one parent) and empty commits
  (no file changed, such as the Copilot agent's first "Initial plan") are exempt; a subject that
  only starts with "Merge" is not.

The board rules are in the handbook page ways-of-working/board.md.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path

REPO = "GetAudits/getaudits"
WORK_TYPES = {"Task", "User Story", "Sub-task"}

_PATTERNS = [
    re.compile(r"(?<![\w/#])#(\d+)\b"),
    re.compile(r"\bGetAudits/getaudits#(\d+)\b", re.IGNORECASE),
    re.compile(r"github\.com/GetAudits/getaudits/issues/(\d+)\b", re.IGNORECASE),
]

# Returns the issue type name, "PR" for a pull request, None for an issue without a type.
# Raises KeyError when the number does not exist.
Lookup = Callable[[int], "str | None"]


def references(message: str) -> set[int]:
    found: set[int] = set()
    for pattern in _PATTERNS:
        found |= {int(n) for n in pattern.findall(message)}
    return found


def has_reference(message: str) -> bool:
    return bool(references(message))


def check_message(message: str, branch: str, lookup: Lookup, *, exempt: bool = False) -> list[str]:
    if exempt:
        return []
    headline = message.splitlines()[0] if message else ""
    refs = references(message)
    if not refs:
        return [f"'{headline}': no board item referenced (add #N for its task or story)"]
    wanted = WORK_TYPES if branch.startswith("feature/") else None
    problems: list[str] = []
    for number in sorted(refs):
        try:
            kind = lookup(number)
        except KeyError:
            problems.append(f"#{number} not found")
            continue
        if kind == "PR":
            problems.append(f"#{number} is a pull request, not a board item")
        elif kind is None:
            problems.append(f"#{number} has no issue type")
        elif wanted is not None and kind not in wanted:
            problems.append(f"#{number} is a {kind}")
        else:
            return []
    need = "a Task, User Story or Sub-task" if wanted else "a board issue"
    return [f"'{headline}': needs {need} ({'; '.join(problems)})"]


def github_lookup(token: str) -> Lookup:
    cache: dict[int, str | None] = {}

    def lookup(number: int) -> str | None:
        if number not in cache:
            request = urllib.request.Request(
                f"https://api.github.com/repos/{REPO}/issues/{number}",
                headers={
                    "Authorization": f"Bearer {token}",
                    "Accept": "application/vnd.github+json",
                },
            )
            try:
                with urllib.request.urlopen(request, timeout=20) as response:  # noqa: S310 (as above)
                    data = json.load(response)
            except urllib.error.HTTPError as error:
                if error.code in (404, 410):
                    raise KeyError(number) from error
                raise
            if "pull_request" in data:
                cache[number] = "PR"
            else:
                cache[number] = (data.get("type") or {}).get("name")
        return cache[number]

    return lookup


def _git(*args: str) -> str:
    return subprocess.run(  # noqa: S603 (fixed git command, range from CI)
        ["git", *args],  # noqa: S607 (git on PATH in CI)
        check=True,
        capture_output=True,
        text=True,
    ).stdout


def commits(revision_range: str) -> list[tuple[str, bool]]:
    """Each commit's message, and whether it is exempt: a merge (more than one parent) or an
    empty commit (no file changed)."""
    found = []
    for record in _git("log", "--format=%H%x1f%P%x1f%B%x00", revision_range).split("\x00"):
        if not record.strip():
            continue
        sha, parents, message = record.strip("\n").split("\x1f", 2)
        merge = len(parents.split()) > 1
        empty = (
            not merge
            and not _git("diff-tree", "--no-commit-id", "--name-only", "-r", "--root", sha).strip()
        )
        found.append((message.strip(), merge or empty))
    return found


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--hook", type=Path, help="commit message file (commit-msg hook)")
    parser.add_argument("--range", dest="revision_range", help="base..head (CI)")
    parser.add_argument("--branch", default="", help="head branch of the pull request (CI)")
    args = parser.parse_args(argv)

    if args.hook:
        message = args.hook.read_text(encoding="utf-8")
        message = "\n".join(line for line in message.splitlines() if not line.startswith("#"))
        if has_reference(message):
            return 0
        print(
            "Blocked: reference the board item in the commit message, for example", file=sys.stderr
        )
        print("  001 T7: RLS tests (#13)", file=sys.stderr)
        return 1

    if not args.revision_range:
        parser.error("give --hook or --range")
    token = os.environ.get("GH_TOKEN", "")
    lookup = github_lookup(token)
    errors = [
        e
        for message, exempt in commits(args.revision_range)
        for e in check_message(message, args.branch, lookup, exempt=exempt)
    ]
    for error in errors:
        print(f"::error::{error}")
    if errors:
        print("Every commit must reference its board item (handbook: ways-of-working/board.md).")
        return 1
    print("Every commit references a board item.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
