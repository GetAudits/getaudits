"""Module versions: list them, and check a pull request raised every version it changed (012 T2).

A module is one service (`services/<m>`, version in its `pyproject.toml`), one remote
(`web/remotes/<m>`, version in its `package.json`) or the host (`web/host/package.json`)
(FR-012-01). Which files belong to a module is what `tools/ci_changes.py` groups under its area,
so shared code (`services/shared`, `web/packages`) counts for every module that builds it
(FR-012-02).

    python3 tools/module_versions.py                 # module, kind, version, published, live
    python3 tools/module_versions.py --json          # the same, for other tools
    python3 tools/module_versions.py --check <base>  # a changed module must raise its version
    python3 tools/module_versions.py --version forms service  # one version, for the deploy scripts

`published` asks GitHub Packages (needs GH_TOKEN or GITHUB_TOKEN; "?" without one). `live` is read
from the dev stage with the AWS CLI when `--live` is given and WEB_BUCKET is set ("?" on failure).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tomllib
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from ci_changes import AREAS, _matches

ROOT = Path(__file__).resolve().parents[1]
SEMVER = re.compile(r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$")
# uv.lock records each workspace member's own version; raising one is not a dependency change.
_MEMBER_VERSION = re.compile(r'(\nname = "getaudits-[\w-]+"\n)version = "[^"]*"\n')


@dataclass(frozen=True)
class Module:
    name: str
    kind: str  # service, remote or host
    manifest: str  # repository path of the file holding the version
    area: str  # the tools/ci_changes.py area whose files make up the module

    @property
    def package(self) -> str:
        """The package name on GitHub Packages (FR-012-03)."""
        if self.kind == "service":
            return f"{self.name}-service"
        return "host" if self.kind == "host" else f"remote-{self.name}"

    @property
    def tag_prefix(self) -> str:
        """Release tags name the kind (FR-012-07): forms-service/v1.2.3, forms-remote/v1.2.3."""
        return "host" if self.kind == "host" else f"{self.name}-{self.kind}"


def modules(root: Path = ROOT) -> list[Module]:
    found = [
        Module(p.name, "service", f"services/{p.name}/pyproject.toml", p.name)
        for p in sorted((root / "services").iterdir())
        if (p / "Dockerfile").exists() and not p.name.startswith("_")
    ]
    for p in sorted((root / "web" / "remotes").iterdir()):
        if (p / "remote.json").exists() and not p.name.startswith("_"):
            area = p.name if p.name == "configuration" else f"{p.name}_remote"
            found.append(Module(p.name, "remote", f"web/remotes/{p.name}/package.json", area))
    found.append(Module("host", "host", "web/host/package.json", "host"))
    for module in found:
        if module.area not in AREAS:
            raise SystemExit(f"{module.name}: no area {module.area} in tools/ci_changes.py")
    return found


def version_of(manifest: str, text: str) -> str:
    if manifest.endswith(".toml"):
        return str(tomllib.loads(text)["project"]["version"])
    return str(json.loads(text)["version"])


def parse(version: str) -> tuple[int, int, int]:
    found = SEMVER.match(version)
    if not found:
        raise ValueError(f"not MAJOR.MINOR.PATCH: {version!r}")
    return int(found[1]), int(found[2]), int(found[3])


def _git(*args: str) -> str:
    return subprocess.run(  # noqa: S603 (fixed git command; refs come from CI or the caller)
        ["git", *args],  # noqa: S607 (git on PATH)
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    ).stdout


def _show(ref: str, path: str) -> str | None:
    try:
        return _git("show", f"{ref}:{path}")
    except subprocess.CalledProcessError:
        return None


def lock_changed(base_lock: str | None, head_lock: str | None) -> bool:
    """Whether uv.lock changed beyond workspace members' own versions."""
    if base_lock is None or head_lock is None:
        return base_lock != head_lock
    return _MEMBER_VERSION.sub(r"\1", base_lock) != _MEMBER_VERSION.sub(r"\1", head_lock)


def changed_modules(all_modules: list[Module], paths: list[str], lock: bool) -> list[Module]:
    """Modules whose files are among `paths`; uv.lock counts only when `lock` is true."""
    counted = [p for p in paths if p != "uv.lock" or lock]
    return [
        m
        for m in all_modules
        if any(_matches(p, pattern) for p in counted for pattern in AREAS[m.area])
    ]


def check(
    all_modules: list[Module],
    paths: list[str],
    base_text: dict[str, str | None],
    head_text: dict[str, str],
    lock: bool,
) -> list[str]:
    """Problems with the versions of the changed modules; empty when every one was raised."""
    problems = []
    for m in changed_modules(all_modules, paths, lock):
        try:
            head = parse(version_of(m.manifest, head_text[m.manifest]))
        except (KeyError, ValueError) as error:
            problems.append(f"{m.name} {m.kind}: {error}")
            continue
        base = base_text.get(m.manifest)
        if base is None:
            continue  # a new module starts at any version
        before = version_of(m.manifest, base)
        if head <= parse(before):
            problems.append(
                f"{m.name} {m.kind} changed: raise its version in {m.manifest} above {before}"
            )
    return problems


def run_check(base: str) -> int:
    all_modules = modules()
    paths = [line for line in _git("diff", "--name-only", f"{base}...HEAD").splitlines() if line]
    # Everything is compared with the fork point, as the three-dot diff above is.
    merge_base = _git("merge-base", base, "HEAD").strip()
    lock = "uv.lock" in paths and lock_changed(
        _show(merge_base, "uv.lock"), (ROOT / "uv.lock").read_text(encoding="utf-8")
    )
    base_text = {m.manifest: _show(merge_base, m.manifest) for m in all_modules}
    head_text = {m.manifest: (ROOT / m.manifest).read_text(encoding="utf-8") for m in all_modules}
    problems = check(all_modules, paths, base_text, head_text, lock)
    for problem in problems:
        print(f"::error::{problem}")
    changed = ", ".join(f"{m.name} {m.kind}" for m in changed_modules(all_modules, paths, lock))
    print(f"Changed modules: {changed or 'none'}")
    return 1 if problems else 0


def _owner() -> str:
    return os.environ.get("GITHUB_REPOSITORY_OWNER", "GetAudits")


def published(module: Module, version: str, token: str | None) -> bool | None:
    """Whether GitHub Packages holds this version; None when it cannot be asked."""
    if not token:
        return None
    kind = "container" if module.kind == "service" else "npm"
    url = (
        f"https://api.github.com/orgs/{_owner()}/packages/{kind}/{module.package}/versions"
        "?per_page=100"
    )
    request = urllib.request.Request(
        url, headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"}
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:  # noqa: S310 (https)
            versions = json.load(response)
    except urllib.error.HTTPError as error:
        return False if error.code == 404 else None
    except (urllib.error.URLError, TimeoutError, ValueError):
        return None
    for entry in versions:
        if kind == "npm" and entry.get("name") == version:
            return True
        if kind == "container" and version in entry.get("metadata", {}).get("container", {}).get(
            "tags", []
        ):
            return True
    return False


def _aws(*args: str) -> str | None:
    try:
        return subprocess.run(  # noqa: S603 (fixed aws read commands)
            ["aws", *args],  # noqa: S607 (aws on PATH)
            check=True,
            capture_output=True,
            text=True,
            env={**os.environ, "AWS_PAGER": ""},
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def live_versions(all_modules: list[Module], stage: str = "dev") -> dict[str, str]:
    """Module key (name/kind) to what runs on the stage; '?' when it cannot be read."""
    live: dict[str, str] = {}
    bucket = os.environ.get("WEB_BUCKET", "")
    manifest = _aws("s3", "cp", f"s3://{bucket}/remotes.json", "-") if bucket else None
    remotes = {}
    if manifest:
        try:
            remotes = {r["name"]: r["version"] for r in json.loads(manifest)["remotes"]}
        except (ValueError, KeyError, TypeError):
            remotes = {}
    for m in all_modules:
        key = f"{m.name}/{m.kind}"
        if m.kind == "service":
            uri = _aws(
                "lambda",
                "get-function",
                "--function-name",
                f"getaudits-{stage}-{m.name}-api",
                "--query",
                "Code.ImageUri",
                "--output",
                "text",
            )
            live[key] = uri.rsplit(":", 1)[-1] if uri and ":" in uri else "?"
        elif m.kind == "remote":
            live[key] = remotes.get(m.name, "?")
        else:
            live[key] = "?"
    return live


def rows(with_live: bool) -> list[dict[str, object]]:
    all_modules = modules()
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    live = live_versions(all_modules) if with_live else {}
    result = []
    for m in all_modules:
        version = version_of(m.manifest, (ROOT / m.manifest).read_text(encoding="utf-8"))
        result.append(
            {
                **asdict(m),
                "package": m.package,
                "tag": f"{m.tag_prefix}/v{version}",
                "version": version,
                "published": published(m, version, token),
                "live": live.get(f"{m.name}/{m.kind}", "-"),
            }
        )
    return result


def table(entries: list[dict[str, object]]) -> str:
    def shown(value: object) -> str:
        return {True: "yes", False: "no", None: "?"}.get(value, str(value))  # type: ignore[arg-type]

    head = ["module", "kind", "version", "published", "live"]
    lines = [[str(e["name"]), str(e["kind"]), str(e["version"])] for e in entries]
    for line, entry in zip(lines, entries, strict=True):
        line += [shown(entry["published"]), str(entry["live"])]
    widths = [max(len(r[i]) for r in [head, *lines]) for i in range(len(head))]
    return "\n".join(
        "  ".join(cell.ljust(width) for cell, width in zip(r, widths, strict=True)).rstrip()
        for r in [head, *lines]
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", metavar="BASE", help="fail a changed module not raised")
    parser.add_argument("--json", action="store_true", help="print JSON instead of a table")
    parser.add_argument("--live", action="store_true", help="read what runs on dev (AWS CLI)")
    parser.add_argument("--version", nargs=2, metavar=("NAME", "KIND"), help="print one version")
    args = parser.parse_args(argv)
    if args.check:
        return run_check(args.check)
    if args.version:
        name, kind = args.version
        found = [m for m in modules() if m.name == name and m.kind == kind]
        if not found:
            print(f"no {kind} module {name}", file=sys.stderr)
            return 2
        manifest = found[0].manifest
        print(version_of(manifest, (ROOT / manifest).read_text(encoding="utf-8")))
        return 0
    entries = rows(args.live)
    print(json.dumps(entries, indent=2) if args.json else table(entries))
    return 0


if __name__ == "__main__":
    sys.exit(main())
