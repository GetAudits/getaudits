"""Deploys publish each module's version to GitHub Packages once and deploy from it (012 T3 to T5).

AC-012-02, 03 and 05 need a run on main; these tests pin what makes them hold: a published
version is used, never rebuilt (FR-012-04); tags name the kind (FR-012-07); remotes are built for
their version folder on the site's own origin (FR-012-05); functions run the ECR image tagged
with the version (FR-012-06).
"""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
CD = ROOT / "cd"
CI = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
SERVICE = (CD / "service-image.sh").read_text(encoding="utf-8")
WEB = (CD / "web-package.sh").read_text(encoding="utf-8")
TAG = (CD / "tag-release.sh").read_text(encoding="utf-8")


def jobs() -> dict[str, str]:
    parts = re.split(r"(?m)^  ([a-z0-9-]+):\n", CI.split("\njobs:\n", 1)[1])
    return dict(zip(parts[1::2], parts[2::2], strict=True))


@pytest.mark.skipif(shutil.which("bash") is None, reason="needs bash")
@pytest.mark.parametrize("script", ["service-image.sh", "web-package.sh", "tag-release.sh"])
def test_scripts_parse(script: str) -> None:
    subprocess.run(["bash", "-n", str(CD / script)], check=True)  # noqa: S603, S607


def test_a_published_image_is_used_not_rebuilt() -> None:
    check = SERVICE.index('docker manifest inspect "$package"')
    build = SERVICE.index("docker build")
    assert check < build
    assert "ghcr.io/$owner/$service-service:$version" in SERVICE
    assert '"$service-service/v$version"' in SERVICE


def test_ecr_gets_the_version_tag_once() -> None:
    assert 'ecr="$REGISTRY/$REPOSITORY:$version"' in SERVICE
    assert SERVICE.index("aws ecr describe-images") < SERVICE.index('docker push -q "$ecr"')
    assert "IMAGE=$ecr" in SERVICE


def test_a_published_web_package_is_unpacked_not_rebuilt() -> None:
    assert WEB.index('npm view "$name@$version"') < WEB.index("npm publish")
    assert 'npm pack -q "$name@$version"' in WEB


def test_remotes_are_built_for_their_version_folder_on_any_origin() -> None:
    assert 'REMOTE_BASE_URL="/remotes/$module/$version/"' in WEB
    assert "SITE_URL" not in WEB


def test_web_tags_and_packages_name_the_kind() -> None:
    assert 'name="@$owner/remote-$module"' in WEB and 'tag_prefix="$module-remote"' in WEB
    assert 'name="@$owner/host"' in WEB and "tag_prefix=host" in WEB


def test_the_workspace_manifests_stay_private() -> None:
    """Packages are published from a staged folder with its own package.json."""
    assert 'cat > "$stage/package.json"' in WEB
    assert '(cd "$stage" && npm publish)' in WEB


def test_tags_are_never_moved() -> None:
    assert TAG.index("git/ref/tags/$tag") < TAG.index("git/refs")
    assert "-f force" not in TAG and "PATCH" not in TAG


def test_every_publishing_job_may_write_packages_and_tags() -> None:
    publishing = {
        name: body
        for name, body in jobs().items()
        if "cd/service-image.sh" in body or "cd/web-package.sh" in body
    }
    assert len(publishing) == 23
    for name, body in publishing.items():
        assert "      packages: write\n" in body, name
        assert "      contents: write\n" in body, name
        assert "GH_TOKEN: ${{ github.token }}" in body, name


def test_remote_and_host_uploads_take_the_package_files() -> None:
    for name, body in jobs().items():
        if "cd/web-package.sh" in body:
            assert 'aws s3 sync "$DIST"' in body, name
            assert "web/remotes/" not in body.split("aws s3 sync", 1)[1].split("\n", 1)[0], name


@pytest.mark.parametrize(("script", "tag"), [(SERVICE, "service-service/v"), (WEB, "tag_prefix/v")])
def test_the_tag_is_made_on_every_run_not_only_after_a_publish(script: str, tag: str) -> None:
    """A run that published but failed to tag must not leave the version untagged for good."""
    call = next(line for line in script.splitlines() if "tag-release.sh" in line)
    assert tag in call
    assert script.index(call) > script.index("\nfi\n")
    assert not call.startswith(" ")
