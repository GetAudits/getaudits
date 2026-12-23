"""Deploy rule (product owner, 22-12-2026): only minified JavaScript and CSS ship.

No TypeScript source, source map, map reference or type declaration may reach the package, S3 or
CloudFront. cd/web-clean-dist.sh strips and then proves it; these tests pin that every path to a
deploy runs it and that the builds stop producing the files in the first place.
"""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
CD = ROOT / "cd"
CLEAN = CD / "web-clean-dist.sh"
WEB = (CD / "web-package.sh").read_text(encoding="utf-8")
ROLLBACK = (CD / "rollback-version.sh").read_text(encoding="utf-8")
VITE_CONFIGS = sorted((ROOT / "web").glob("host/vite.config.ts")) + sorted(
    (ROOT / "web" / "remotes").glob("*/vite.config.ts")
)
TOOLS = shutil.which("bash") is not None and shutil.which("node") is not None
MINIFIED = "const a=1;" + "x" * 6000 + "export{a};"


def run_clean(folder: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603 - fixed script and a temporary folder
        ["bash", str(CLEAN), folder.as_posix()],  # noqa: S607 - bash from PATH, as in CI
        capture_output=True,
        text=True,
        check=False,
    )


def write(folder: Path, files: dict[str, str]) -> None:
    for name, text in files.items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")


@pytest.mark.skipif(not TOOLS, reason="needs bash and node")
def test_an_old_build_is_stripped_of_maps_and_map_references(tmp_path: Path) -> None:
    write(
        tmp_path,
        {
            "index.html": "<html></html>",
            "assets/entry-a.js": MINIFIED + "\n//# sourceMappingURL=entry-a.js.map\n",
            "assets/entry-a.js.map": '{"sources":["../../src/App.tsx"],"sourcesContent":["x"]}',
            "assets/index-a.css": ".a{color:red}\n/*# sourceMappingURL=index-a.css.map */",
            "assets/index-a.css.map": "{}",
        },
    )
    result = run_clean(tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr
    assert not list(tmp_path.rglob("*.map"))
    assert "sourceMappingURL" not in (tmp_path / "assets/entry-a.js").read_text(encoding="utf-8")
    assert "sourceMappingURL" not in (tmp_path / "assets/index-a.css").read_text(encoding="utf-8")


@pytest.mark.skipif(not TOOLS, reason="needs bash and node")
def test_typescript_in_the_folder_stops_the_deploy(tmp_path: Path) -> None:
    write(tmp_path, {"remoteEntry.js": MINIFIED, "@mf-types/src/App.d.ts": "export {};"})
    result = run_clean(tmp_path)
    assert result.returncode == 1
    assert "TypeScript source must not be deployed" in result.stdout


@pytest.mark.skipif(shutil.which("bash") is None, reason="needs bash")
def test_the_script_parses() -> None:
    subprocess.run(["bash", "-n", str(CLEAN)], check=True)  # noqa: S603, S607


def test_web_package_cleans_a_new_build_before_publishing() -> None:
    assert WEB.index('web-clean-dist.sh" "$stage/dist"') < WEB.index("npm publish")


def test_web_package_cleans_a_published_version_before_any_upload() -> None:
    unpack = WEB.index('tar -xzf "$work"/*.tgz -C "$out"')
    assert WEB.index('web-clean-dist.sh" "$out/package/dist"') > unpack
    assert WEB.index('web-clean-dist.sh" "$out/package/dist"') < WEB.index('echo "publishing')


def test_rollback_cleans_before_the_upload() -> None:
    assert ROLLBACK.index('web-clean-dist.sh" "$work/package/dist"') < ROLLBACK.index("aws s3 sync")


def test_pull_requests_check_what_would_deploy() -> None:
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    web_job = ci.split("\n  web:\n", 1)[1].split("\n  infra:\n", 1)[0]
    assert 'bash cd/web-clean-dist.sh "$copy"' in web_job
    assert web_job.index("web-clean-dist.sh") > web_job.index("run build")


@pytest.mark.parametrize("config", VITE_CONFIGS, ids=lambda p: p.parent.name)
def test_builds_make_no_public_maps_or_type_files(config: Path) -> None:
    text = config.read_text(encoding="utf-8")
    assert re.search(r'sourcemap:\s*"hidden"', text)
    assert re.search(r"minify:\s*true", text)
    assert re.search(r"dts:\s*false", text)
