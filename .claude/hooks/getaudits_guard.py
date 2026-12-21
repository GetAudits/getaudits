"""Claude Code guardrails for the GetAudits build (CLAUDE.md).

Usage (from .claude/settings.json hooks):
  python getaudits_guard.py pre    # PreToolUse: Bash, PowerShell, Write, Edit
  python getaudits_guard.py post   # PostToolUse: Write, Edit (ruff on .py)

Exit 2 with a message on stderr blocks the tool call (pre) or reports the
problem back to Claude (post). Exit 0 lets it through.
"""

from __future__ import annotations

import importlib.util
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GA = ROOT  # this repository is the GetAudits build
EM_DASH = "\u2014"
# Another product's name must not appear anywhere in the repository (product owner, 18-12-2026).
# Written with a character class so this file does not contain the word itself.
BANNED_NAME = re.compile(r"g[o]audit", re.IGNORECASE)

# Shell commands that publish, deploy or destroy.
BLOCKED_SHELL = [
    (r"\bgit\s+push\b", "git push is not allowed: the user pushes (CLAUDE.md, Safety)."),
    (r"\bgit\s+commit\b[^\n]*--no-verify", "Committing with --no-verify skips checks."),
    (
        r"\b(git\s+commit|gh\s+pr|gh\s+api)\b[\s\S]*(co-authored-by\s*:|generated with \[?claude)",
        "No Co-authored-by trailers or tool attribution in commits or pull requests "
        "(product owner rule).",
    ),
    # Product owner, 21-12-2026 (#440): Claude may deploy the dev stage with CDK, from the product
    # owner's local AWS profile. Destroying, other stages and other deploy tools stay blocked.
    (r"\bcdk(@\S+)?\s+destroy\b", "cdk destroy is for the product owner."),
    (
        r"\b(sam|terraform|pulumi)\s+(deploy|apply|destroy|up)\b",
        "The infrastructure is CDK; other deploy tools are not used (ADR, plan).",
    ),
    (
        r"\baws\s+\S+\s+(delete|remove|terminate|deregister|purge|rb\b|rm\b)",
        "Deleting AWS resources or data is for the product owner.",
    ),
    (r"\baws\s+cloudformation\s+delete-stack\b", "Deleting stacks is for the product owner."),
]

# cdk deploy and bootstrap: the dev stage only (#440).
CDK_DEPLOY = re.compile(r"\bcdk(@\S+)?\s+(deploy|bootstrap)\b", re.IGNORECASE)
DEV_STAGE = re.compile(r"(-c|--context)\s+stage=dev\b")
OTHER_STAGE = re.compile(r"\bstage=(?!dev\b)\w+")

CODE_DIRS = ("web/", "services/", "infra/")
CODE_EXT = (".py", ".sql", ".ts", ".tsx", ".js", ".mjs", ".jsx")


def block(msg: str) -> None:
    sys.stderr.write(f"GetAudits guardrail: {msg}\n")
    sys.exit(2)


def rel_to_ga(path_str: str) -> str | None:
    """Path relative to the repository root with forward slashes, or None if outside it."""
    if not path_str:
        return None
    p = Path(path_str)
    if not p.is_absolute():
        p = ROOT / p
    try:
        rel = p.resolve().relative_to(GA.resolve())
    except ValueError:
        return None
    return rel.as_posix()


def plan_approved() -> bool:
    """True if at least one feature spec records an approved plan."""
    for spec in (GA / "specs" / "features").glob("*/spec.md"):
        for line in spec.read_text(encoding="utf-8").splitlines():
            if line.startswith("| Status |") and "plan approved" in line.lower():
                return True
    return False


def check_shell(cmd: str) -> None:
    for pattern, msg in BLOCKED_SHELL:
        if re.search(pattern, cmd, re.IGNORECASE):
            block(msg)
    if CDK_DEPLOY.search(cmd) and (not DEV_STAGE.search(cmd) or OTHER_STAGE.search(cmd)):
        block("cdk deploy and bootstrap are allowed for the dev stage only: pass -c stage=dev.")


def content_problems(rel: str, text: str) -> list[str]:
    """Rules for a file's path and content, shared with tools/guardrails_scan.py (CI)."""
    problems: list[str] = []
    if EM_DASH in text:
        problems.append(
            f"{rel}: em dash (U+2014) is not allowed; use a comma, period or parentheses."
        )
    if BANNED_NAME.search(text) or BANNED_NAME.search(rel):
        problems.append(
            f"{rel}: another product's name is not allowed in this repository; use GetAudits."
        )
    if Path(rel).name.startswith(".env") and not rel.endswith(".env.example"):
        problems.append(f"{rel}: env files may hold secrets; only .env.example is allowed.")
    if re.search(r"AKIA[0-9A-Z]{16}|-----BEGIN [A-Z ]*PRIVATE KEY-----", text):
        problems.append(f"{rel}: looks like a credential. Never put real credentials in the repo.")

    is_code = rel.endswith(CODE_EXT)
    in_tests = "/tests/" in f"/{rel}" or Path(rel).name.startswith("test_")
    if is_code and rel.startswith(CODE_DIRS) and not in_tests:
        if re.search(r"\bset_config\s*\(", text):
            problems.append(
                f"{rel}: use BEGIN + SET LOCAL app.tenant_id, never set_config (it pins RDS Proxy)."
            )
        if re.search(r"(?<!NO)BYPASSRLS", text, re.IGNORECASE):
            problems.append(
                f"{rel}: no role may have BYPASSRLS (ADR-002 rule 4). NOBYPASSRLS is fine."
            )
    return problems


def check_write(path_str: str, text: str) -> None:
    rel = rel_to_ga(path_str)
    if rel is None:
        return
    problems = content_problems(rel, text)
    if problems:
        block(problems[0])
    if rel.endswith(CODE_EXT) and rel.startswith(CODE_DIRS) and not plan_approved():
        block(
            "no feature has an approved plan yet; "
            "code waits for the plan gate (constitution Article 1)."
        )


def ruff_file(path_str: str) -> None:
    rel = rel_to_ga(path_str)
    if rel is None or not rel.endswith(".py"):
        return
    if not (GA / "pyproject.toml").exists():
        return  # tooling not set up yet (task T1); nothing to run
    found = shutil.which("uv")
    if found:
        uv = [found]
    elif importlib.util.find_spec("uv") is not None:
        uv = [sys.executable, "-m", "uv"]  # installed with pip --user, not on PATH yet
    else:
        return
    target = str(GA / rel)
    run = {"cwd": GA, "capture_output": True, "text": True, "timeout": 60}
    subprocess.run([*uv, "run", "ruff", "check", "--fix", "--quiet", target], **run, check=False)
    subprocess.run([*uv, "run", "ruff", "format", "--quiet", target], **run, check=False)
    res = subprocess.run([*uv, "run", "ruff", "check", target], **run, check=False)
    if res.returncode != 0:
        sys.stderr.write(
            f"ruff found problems it could not fix in {rel}:\n{res.stdout}{res.stderr}"
        )
        sys.exit(2)


def main() -> None:
    mode = sys.argv[1] if len(sys.argv) > 1 else "pre"
    try:
        # Read bytes and decode as UTF-8: on Windows sys.stdin defaults to cp1252, which turns a
        # raw UTF-8 em dash into other characters so the rule never fires (found in task T23).
        data = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError):
        return
    tool = data.get("tool_name", "")
    ti = data.get("tool_input") or {}

    if mode == "pre":
        if tool in ("Bash", "PowerShell"):
            check_shell(ti.get("command", ""))
        elif tool == "Write":
            check_write(ti.get("file_path", ""), ti.get("content", ""))
        elif tool == "Edit":
            check_write(ti.get("file_path", ""), ti.get("new_string", ""))
    elif mode == "post" and tool in ("Write", "Edit"):
        ruff_file(ti.get("file_path", ""))


if __name__ == "__main__":
    main()
