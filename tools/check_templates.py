"""Check that the templates start a working module (task T25, AC-001-10).

    uv run python tools/check_templates.py [--name sample] [--keep] [--workdir DIR]

Exports the repository (tracked and new, not ignored, files) to a temporary folder, copies
`services/_template` to `services/<name>` and `web/remotes/_template` to `web/remotes/<name>`,
renames them, and runs the same commands a developer runs (README, Start a new module). Exit 0
when every command passes, 1 when one fails.

Renaming replaces `template` with the module name and `Template` with its capitalised form, in
folder names, file names and file contents, and adds the remote to the federation allowlist
(plan R2: every remote bundles its own copy of the federation runtime).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
NAME = re.compile(r"[a-z][a-z0-9]*")
RESERVED = {"template", "shared"}
ALLOWLIST = Path("web/tools/checks/federation-allowlist.json")

# The commands a developer runs after copying the templates. `{name}` is the module name.
# `--no-frozen-lockfile`: the new remote is not in the lockfile yet, and pnpm freezes it in CI.
STEPS: list[tuple[str, list[str]]] = [
    ("install Python packages", ["uv", "sync", "--all-packages"]),
    # Import order depends on the new name, so the copy is fixed and formatted first, as in the
    # quality flow in CLAUDE.md.
    ("ruff fix", ["uv", "run", "ruff", "check", "--fix", "services/{name}"]),
    ("ruff format write", ["uv", "run", "ruff", "format", "services/{name}"]),
    ("ruff check", ["uv", "run", "ruff", "check", "services/{name}"]),
    ("ruff format", ["uv", "run", "ruff", "format", "--check", "services/{name}"]),
    ("service tests", ["uv", "run", "pytest", "services/{name}"]),
    ("install web packages", ["pnpm", "install", "--prefer-offline", "--no-frozen-lockfile"]),
    ("remote lint", ["pnpm", "--filter", "@getaudits/remote-{name}", "lint"]),
    ("remote tests", ["pnpm", "--filter", "@getaudits/remote-{name}", "test"]),
    ("remote build", ["pnpm", "--filter", "@getaudits/remote-{name}", "build"]),
]


@dataclass
class Step:
    label: str
    command: list[str]
    code: int
    seconds: float
    output: str


@dataclass
class Result:
    root: Path
    steps: list[Step] = field(default_factory=list)

    @property
    def failed(self) -> Step | None:
        return next((s for s in self.steps if s.code != 0), None)

    def report(self) -> str:
        lines = [f"{'ok' if s.code == 0 else 'FAILED'}  {s.label} ({s.seconds:.0f}s)" for s in self]
        bad = self.failed
        if bad:
            lines += [f"\n$ {' '.join(bad.command)}", bad.output[-4000:]]
        return "\n".join(lines)

    def __iter__(self):
        return iter(self.steps)


def check_name(root: Path, name: str) -> None:
    if not NAME.fullmatch(name) or name in RESERVED:
        raise ValueError(f"module name {name!r}: use lowercase letters and digits, start a letter")
    for folder in (root / "services" / name, root / "web" / "remotes" / name):
        if folder.exists():
            raise ValueError(f"{folder} already exists")


def _rename_text(text: str, name: str) -> str:
    return text.replace("template", name).replace("Template", name.capitalize())


def _copy_renamed(src: Path, dest: Path, name: str) -> None:
    for path in sorted(src.rglob("*")):
        parts = path.relative_to(src).parts
        if any(p in ("node_modules", "dist", "__pycache__", ".pytest_cache") for p in parts):
            continue
        target = dest.joinpath(*(_rename_text(p, name) for p in parts))
        if path.is_dir():
            target.mkdir(parents=True, exist_ok=True)
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            shutil.copyfile(path, target)
            continue
        target.write_text(_rename_text(text, name), encoding="utf-8", newline="")


def copy_templates(root: Path, name: str) -> None:
    """Copy and rename both templates inside `root`, and allowlist the new remote."""
    check_name(root, name)
    _copy_renamed(root / "services" / "_template", root / "services" / name, name)
    _copy_renamed(root / "web" / "remotes" / "_template", root / "web" / "remotes" / name, name)
    allowlist_file = root / ALLOWLIST
    allowlist = json.loads(allowlist_file.read_text(encoding="utf-8"))
    allowlist["remotes"][name] = dict(allowlist["remotes"]["template"])
    allowlist_file.write_text(json.dumps(allowlist, indent=2) + "\n", encoding="utf-8")


def export_repo(dest: Path) -> None:
    """Copy tracked and new files, leaving out what git ignores (node_modules, .venv, builds)."""
    listed = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],  # noqa: S607 (git on PATH)
        cwd=REPO,
        capture_output=True,
        check=True,
    ).stdout.decode("utf-8")
    for rel in filter(None, listed.split("\0")):
        src = REPO / rel
        if src.is_file():
            target = dest / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, target)


def _environment() -> dict[str, str]:
    env = dict(os.environ)
    # The copy gets its own virtual environment, not the one this script runs in.
    for key in ("VIRTUAL_ENV", "UV_PROJECT_ENVIRONMENT"):
        env.pop(key, None)
    return env


def run(workdir: Path, name: str) -> Result:
    workdir.mkdir(parents=True, exist_ok=True)
    root = workdir / "repo"
    export_repo(root)
    copy_templates(root, name)
    result = Result(root)
    env = _environment()
    for label, template in STEPS:
        command = [part.format(name=name) for part in template]
        executable = shutil.which(command[0]) or command[0]
        started = time.monotonic()
        done = subprocess.run(  # noqa: S603 (fixed commands from STEPS)
            [executable, *command[1:]],
            cwd=root,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        seconds = time.monotonic() - started
        output = done.stdout + done.stderr
        result.steps.append(Step(label, command, done.returncode, seconds, output))
        if done.returncode != 0:
            break
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--name", default="sample", help="module name for the copy")
    parser.add_argument("--workdir", type=Path, help="folder to work in (default: a temp folder)")
    parser.add_argument("--keep", action="store_true", help="keep the temp folder")
    args = parser.parse_args(argv)
    workdir = args.workdir or Path(tempfile.mkdtemp(prefix="getaudits-templates-"))
    try:
        result = run(workdir, args.name)
        print(result.report())
        print(f"\nworked in {workdir}" if args.keep or args.workdir else "")
        return 1 if result.failed else 0
    finally:
        if not args.keep and not args.workdir:
            shutil.rmtree(workdir, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
