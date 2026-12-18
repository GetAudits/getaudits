"""Task T25 (AC-001-10): copying the template remote and template service gives a module whose
install, lint, test and build commands pass.

The full check exports the repository to a temporary folder, copies both templates under a new
name, and runs the documented commands there. It needs uv and pnpm, and takes a few minutes.
"""

from __future__ import annotations

import importlib.util
import json
import shutil
import sys
from pathlib import Path

import pytest

CHECK = Path(__file__).resolve().parents[1] / "check_templates.py"
_spec = importlib.util.spec_from_file_location("check_templates", CHECK)
assert _spec is not None and _spec.loader is not None
check = importlib.util.module_from_spec(_spec)
sys.modules["check_templates"] = check  # dataclasses look the module up by name
_spec.loader.exec_module(check)


def _make_templates(root: Path) -> None:
    service = root / "services" / "_template" / "src" / "getaudits_template"
    service.mkdir(parents=True)
    (service / "app.py").write_text('API_PREFIX = "/api/template"\n', encoding="utf-8")
    (root / "services" / "_template" / "pyproject.toml").write_text(
        'name = "getaudits-template"\n', encoding="utf-8"
    )
    remote = root / "web" / "remotes" / "_template" / "src"
    remote.mkdir(parents=True)
    (remote / "App.tsx").write_text('title="Template module"\n', encoding="utf-8")
    checks = root / "web" / "tools" / "checks"
    checks.mkdir(parents=True)
    (checks / "federation-allowlist.json").write_text(
        json.dumps({"remotes": {"template": {"federationRuntimeCopy": "plan R2"}}}),
        encoding="utf-8",
    )


def test_copy_renames_folders_files_and_text(tmp_path: Path) -> None:
    _make_templates(tmp_path)
    check.copy_templates(tmp_path, "inspections")

    app = tmp_path / "services" / "inspections" / "src" / "getaudits_inspections" / "app.py"
    assert app.read_text(encoding="utf-8") == 'API_PREFIX = "/api/inspections"\n'
    pyproject = tmp_path / "services" / "inspections" / "pyproject.toml"
    assert pyproject.read_text(encoding="utf-8") == 'name = "getaudits-inspections"\n'
    remote_app = tmp_path / "web" / "remotes" / "inspections" / "src" / "App.tsx"
    assert remote_app.read_text(encoding="utf-8") == 'title="Inspections module"\n'
    # The templates themselves stay as they were.
    assert (tmp_path / "services" / "_template" / "src" / "getaudits_template").is_dir()


def test_copy_adds_the_remote_to_the_federation_allowlist(tmp_path: Path) -> None:
    _make_templates(tmp_path)
    check.copy_templates(tmp_path, "inspections")
    allowlist = json.loads(
        (tmp_path / "web/tools/checks/federation-allowlist.json").read_text(encoding="utf-8")
    )
    assert "inspections" in allowlist["remotes"]
    assert "template" in allowlist["remotes"]


@pytest.mark.parametrize("name", ["", "Inspections", "1st", "my-module", "template", "platform"])
def test_bad_module_names_are_refused(tmp_path: Path, name: str) -> None:
    _make_templates(tmp_path)
    (tmp_path / "services" / "platform").mkdir()
    with pytest.raises(ValueError):
        check.copy_templates(tmp_path, name)


@pytest.mark.skipif(
    shutil.which("uv") is None or shutil.which("pnpm") is None, reason="needs uv and pnpm"
)
def test_copied_templates_install_test_and_build(tmp_path: Path) -> None:
    result = check.run(tmp_path / "work", "sample")
    assert result.failed is None, result.report()
    assert [step.label for step in result.steps] == [label for label, _ in check.STEPS]
