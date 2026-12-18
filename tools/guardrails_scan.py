"""Scan every file in the repository with the guard hook's content rules (CI, task T23).

The hook (.claude/hooks/getaudits_guard.py) checks each write Claude makes; this scan checks
what a hook cannot see: files written by people, other tools or a merge. Same rules, one
source: `content_problems` in the hook.

Usage: uv run python tools/guardrails_scan.py [repository root]
Exit 0 when clean, 1 with one line per problem otherwise.
"""

from __future__ import annotations

import importlib.util
import shutil
import subprocess
import sys
from collections.abc import Callable, Iterable
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOOK = ROOT / ".claude" / "hooks" / "getaudits_guard.py"


def load_rules() -> Callable[[str, str], list[str]]:
    spec = importlib.util.spec_from_file_location("getaudits_guard", HOOK)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {HOOK}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.content_problems


def list_files(root: Path) -> list[str]:
    """Tracked files plus new files git does not ignore, as posix paths relative to root."""
    git = shutil.which("git")
    if git is None:
        raise RuntimeError("git is needed to list the repository's files")
    out = subprocess.run(  # noqa: S603 (fixed arguments, git from PATH)
        [git, "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=root,
        capture_output=True,
        check=True,
    ).stdout
    names = {name for name in out.decode("utf-8").split("\0") if name}
    return sorted(name for name in names if (root / name).is_file())


def read_text(path: Path) -> str | None:
    """File content as text, or None for binary files (they cannot hold these problems)."""
    data = path.read_bytes()
    if b"\0" in data[:8192]:
        return None
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return None


def scan(root: Path, names: Iterable[str], rules: Callable[[str, str], list[str]]) -> list[str]:
    problems: list[str] = []
    for name in names:
        text = read_text(root / name)
        # A binary file is still checked by name (for example an env file).
        problems.extend(rules(name, text if text is not None else ""))
    return problems


def main(argv: list[str]) -> int:
    root = Path(argv[1]).resolve() if len(argv) > 1 else ROOT
    names = list_files(root)
    problems = scan(root, names, load_rules())
    for problem in problems:
        print(problem)
    if problems:
        print(f"guardrails scan: {len(problems)} problem(s) in {len(names)} files")
        return 1
    print(f"guardrails scan: {len(names)} files clean")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
