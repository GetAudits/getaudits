"""Task T23: the guardrail scan fails on a planted problem and passes on the clean tree."""

from __future__ import annotations

import importlib.util
import shutil
import subprocess
from pathlib import Path

import pytest

SCAN = Path(__file__).resolve().parents[1] / "guardrails_scan.py"
_spec = importlib.util.spec_from_file_location("guardrails_scan", SCAN)
assert _spec is not None and _spec.loader is not None
scan_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(scan_mod)

GIT = shutil.which("git")
pytestmark = pytest.mark.skipif(GIT is None, reason="git is needed to list files")

# Built from parts so this test file itself stays clean.
EM_DASH = chr(0x2014)
OTHER_NAME = "g" + "o" + "audits"


def make_repo(tmp_path: Path, files: dict[str, str | bytes]) -> Path:
    assert GIT is not None
    subprocess.run([GIT, "init", "-q", str(tmp_path)], check=True)  # noqa: S603 (test helper)
    for name, content in files.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            path.write_bytes(content)
        else:
            path.write_text(content, encoding="utf-8")
    return tmp_path


def run_scan(root: Path) -> list[str]:
    return scan_mod.scan(root, scan_mod.list_files(root), scan_mod.load_rules())


def test_clean_files_pass(tmp_path: Path) -> None:
    root = make_repo(tmp_path, {"README.md": "Plain text, with commas.\n", "web/a.ts": "x = 1;\n"})
    assert run_scan(root) == []


def test_planted_em_dash_fails(tmp_path: Path) -> None:
    root = make_repo(tmp_path, {"docs/note.md": f"one {EM_DASH} two\n"})
    assert run_scan(root) == [
        "docs/note.md: em dash (U+2014) is not allowed; use a comma, period or parentheses."
    ]


def test_other_rules_fail(tmp_path: Path) -> None:
    root = make_repo(
        tmp_path,
        {
            f"specs/{OTHER_NAME}.md": "ok\n",
            "web/b.ts": f"// {OTHER_NAME.upper()} mention\n",
            ".env": "X=1\n",
            "infra/keys.txt": "AKIA" + "ABCDEFGHIJKLMNOP\n",
            "services/x/src/db.py": "cur.execute('select set_config(1)')\n",
            "services/x/migrations/r.sql": "ALTER ROLE app BYPASSRLS;\n",
        },
    )
    problems = "\n".join(run_scan(root))
    assert f"specs/{OTHER_NAME}.md: another product's name" in problems
    assert "web/b.ts: another product's name" in problems
    assert ".env: env files may hold secrets" in problems
    assert "infra/keys.txt: looks like a credential" in problems
    assert "services/x/src/db.py: use BEGIN + SET LOCAL" in problems
    assert "services/x/migrations/r.sql: no role may have BYPASSRLS" in problems


def test_tests_and_nobypassrls_are_allowed(tmp_path: Path) -> None:
    root = make_repo(
        tmp_path,
        {
            "services/x/tests/test_db.py": "assert 'set_config(' not in sql\n",
            "services/x/migrations/r.sql": "CREATE ROLE app NOBYPASSRLS;\n",
            "services/x/src/roles.py": "IF r.rolbypassrls THEN ALTER ROLE app NOBYPASSRLS;\n",
        },
    )
    assert run_scan(root) == []


def test_granting_bypassrls_next_to_the_catalog_column_is_still_caught(tmp_path: Path) -> None:
    root = make_repo(
        tmp_path,
        {"services/x/src/roles.py": "IF NOT r.rolbypassrls THEN ALTER ROLE app BYPASSRLS;\n"},
    )
    assert any("no role may have BYPASSRLS" in p for p in run_scan(root))


def test_ignored_and_binary_files(tmp_path: Path) -> None:
    root = make_repo(
        tmp_path,
        {
            ".gitignore": "dist/\n",
            "dist/out.js": f"// {EM_DASH}\n",
            "img/logo.png": b"\x89PNG\0\0" + EM_DASH.encode("utf-8"),
        },
    )
    assert run_scan(root) == []


def test_main_exit_codes(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    root = make_repo(tmp_path, {"a.md": "fine\n"})
    assert scan_mod.main(["scan", str(root)]) == 0
    (root / "b.md").write_text(f"bad {EM_DASH}\n", encoding="utf-8")
    assert scan_mod.main(["scan", str(root)]) == 1
    assert "b.md: em dash" in capsys.readouterr().out


def test_this_repository_is_clean() -> None:
    root = SCAN.parents[1]
    assert run_scan(root) == []
