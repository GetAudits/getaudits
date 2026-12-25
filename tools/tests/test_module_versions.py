"""Module versions and the version bump check (012 T2, AC-012-01 and AC-012-07)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import module_versions as mv

ALL = mv.modules()
FORMS = "services/forms/pyproject.toml"


def toml(version: str) -> str:
    return f'[project]\nname = "getaudits-forms"\nversion = "{version}"\n'


def texts(**changes: str) -> dict[str, str]:
    """Every manifest as it is in the repository, with some replaced."""
    found = {m.manifest: (mv.ROOT / m.manifest).read_text(encoding="utf-8") for m in ALL}
    return {**found, **changes}


def test_every_module_is_found_with_its_kind() -> None:
    kinds = {(m.name, m.kind) for m in ALL}
    assert ("forms", "service") in kinds and ("forms", "remote") in kinds
    assert ("host", "host") in kinds
    assert sum(m.kind == "service" for m in ALL) == 11
    assert sum(m.kind == "remote" for m in ALL) == 12
    assert not any(m.name.startswith("_") for m in ALL)


def test_packages_and_tags_name_the_kind() -> None:
    by_key = {(m.name, m.kind): m for m in ALL}
    assert by_key["forms", "service"].package == "forms-service"
    assert by_key["forms", "remote"].package == "remote-forms"
    assert by_key["host", "host"].package == "host"
    assert by_key["forms", "service"].tag_prefix == "forms-service"
    assert by_key["forms", "remote"].tag_prefix == "forms-remote"


def test_every_version_is_semver() -> None:
    for m in ALL:
        mv.parse(mv.version_of(m.manifest, (mv.ROOT / m.manifest).read_text(encoding="utf-8")))


def test_ac_012_01_a_changed_service_without_a_higher_version_fails_naming_it() -> None:
    base = texts(**{FORMS: toml("0.1.0")})
    head = texts(**{FORMS: toml("0.1.0")})
    problems = mv.check(ALL, ["services/forms/src/x.py"], base, head, False)
    assert len(problems) == 1
    assert problems[0].startswith("forms service changed")


def test_ac_012_01_raising_the_version_passes() -> None:
    base = texts(**{FORMS: toml("0.1.0")})
    head = texts(**{FORMS: toml("0.2.0")})
    assert mv.check(ALL, ["services/forms/src/x.py", FORMS], base, head, False) == []


def test_a_lower_version_fails() -> None:
    base = texts(**{FORMS: toml("0.3.0")})
    assert mv.check(ALL, [FORMS], base, texts(**{FORMS: toml("0.2.9")}), False)


def test_shared_code_needs_every_service_raised() -> None:
    names = {m.name for m in mv.changed_modules(ALL, ["services/shared/src/a.py"], False)}
    services = {m.name for m in ALL if m.kind == "service"}
    assert services <= names
    assert "host" not in names


def test_a_web_package_needs_every_remote_and_the_host_raised() -> None:
    changed = mv.changed_modules(ALL, ["web/packages/ui-kit/src/a.ts"], False)
    assert {m.kind for m in changed} == {"remote", "host"}
    assert len(changed) == 13


def test_pipeline_and_docs_changes_need_no_version() -> None:
    paths = [".github/workflows/ci.yml", "tools/ci_changes.py", "docs/runbook.md", "specs/x.md"]
    assert mv.changed_modules(ALL, paths, False) == []


def test_a_new_module_passes_at_any_version() -> None:
    base = texts(**{FORMS: None})  # type: ignore[arg-type]
    head = texts(**{FORMS: toml("0.1.0")})
    assert mv.check(ALL, ["services/forms/x.py"], base, head, False) == []


def test_a_bad_version_fails() -> None:
    base = texts(**{FORMS: toml("0.1.0")})
    problems = mv.check(ALL, [FORMS], base, texts(**{FORMS: toml("0.2")}), False)
    assert problems and "MAJOR.MINOR.PATCH" in problems[0]


LOCK = """version = 1

[[package]]
name = "getaudits-forms"
version = "{forms}"
source = {{ editable = "services/forms" }}

[[package]]
name = "httpx"
version = "{httpx}"
"""


def test_raising_a_member_version_in_uv_lock_is_not_a_dependency_change() -> None:
    before = LOCK.format(forms="0.1.0", httpx="0.28.1")
    assert not mv.lock_changed(before, LOCK.format(forms="0.2.0", httpx="0.28.1"))
    assert mv.lock_changed(before, LOCK.format(forms="0.1.0", httpx="0.28.2"))


def test_uv_lock_counts_only_when_dependencies_changed() -> None:
    assert mv.changed_modules(ALL, ["uv.lock"], False) == []
    assert len(mv.changed_modules(ALL, ["uv.lock"], True)) == 11


def test_ac_012_07_the_table_has_version_published_and_live_columns(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("GH_TOKEN", raising=False)
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    assert mv.main([]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[0].split() == ["module", "kind", "version", "published", "live"]
    assert len(lines) == 1 + len(ALL)
    assert any(line.split()[:2] == ["forms", "service"] for line in lines)


def test_json_lists_package_and_tag(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("GH_TOKEN", raising=False)
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    assert mv.main(["--json"]) == 0
    entries = json.loads(capsys.readouterr().out)
    forms = next(e for e in entries if e["name"] == "forms" and e["kind"] == "service")
    assert forms["package"] == "forms-service"
    assert forms["tag"] == f"forms-service/v{forms['version']}"
    assert forms["published"] is None  # no token: unknown, not "no"


def test_published_reads_npm_and_container_versions(monkeypatch: pytest.MonkeyPatch) -> None:
    answers = {
        "remote-forms": [{"name": "1.0.0"}],
        "forms-service": [{"name": "sha256:x", "metadata": {"container": {"tags": ["0.1.0"]}}}],
    }

    class Response:
        def __init__(self, body: object) -> None:
            self.body = json.dumps(body).encode()

        def __enter__(self) -> Response:
            return self

        def __exit__(self, *args: object) -> None:
            return None

        def read(self, *args: object) -> bytes:
            return self.body

    def urlopen(request: object, timeout: int) -> Response:
        url = request.full_url  # type: ignore[attr-defined]
        return Response(next(v for k, v in answers.items() if f"/{k}/" in url))

    monkeypatch.setattr(mv.urllib.request, "urlopen", urlopen)
    by_key = {(m.name, m.kind): m for m in ALL}
    assert mv.published(by_key["forms", "remote"], "1.0.0", "t") is True
    assert mv.published(by_key["forms", "remote"], "1.1.0", "t") is False
    assert mv.published(by_key["forms", "service"], "0.1.0", "t") is True
    assert mv.published(by_key["forms", "service"], "0.2.0", "t") is False
    assert mv.published(by_key["forms", "service"], "0.1.0", None) is None


def test_version_prints_one_module(capsys: pytest.CaptureFixture[str]) -> None:
    assert mv.main(["--version", "forms", "service"]) == 0
    assert mv.SEMVER.match(capsys.readouterr().out.strip())
    assert mv.main(["--version", "nothing", "service"]) == 2


def test_uv_lock_is_compared_with_the_fork_point() -> None:
    """Dependency changes on main after the branch forked are not this pull request's."""
    import inspect

    source = inspect.getsource(mv.run_check)
    assert '_show(merge_base, "uv.lock")' in source
    assert source.index("merge_base =") < source.index("lock_changed(")
