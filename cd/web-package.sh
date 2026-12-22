#!/usr/bin/env bash
# A remote's or the host's built files for its version: published to GitHub Packages once, then
# taken from the package for every deploy (012).
#   usage (in a CI deploy job): bash cd/web-package.sh <remote> | host [<built dist>]
# Needs NODE_AUTH_TOKEN (packages: write), GH_TOKEN (contents: write), GITHUB_REPOSITORY and
# GITHUB_SHA; for a remote, `pnpm install` done. Writes VERSION and DIST (the folder of files to
# upload) to GITHUB_ENV.
# 1. Reads the version from the module's package.json (FR-012-01).
# 2. If @<owner>/remote-<m>@<version> (or @<owner>/host@<version>) is published, unpacks it.
# 3. Otherwise builds it (a remote with the base /remotes/<m>/<version>/, served from the site's
#    own origin on any stage, FR-012-05; the host from the given dist, which the web job built),
#    publishes it from a staged folder with its own package.json (the workspace manifests stay
#    private) and tags the commit <m>-remote/v<version> or host/v<version> (FR-012-07).
# A published version is never republished or overwritten (FR-012-04).
set -euo pipefail
module=${1:?usage: cd/web-package.sh <remote> | host [<built dist>]}
: "${NODE_AUTH_TOKEN:?}" "${GITHUB_REPOSITORY:?}" "${GITHUB_SHA:?}"
root="$(cd "$(dirname "$0")/.." && pwd)"
owner=$(echo "${GITHUB_REPOSITORY%%/*}" | tr '[:upper:]' '[:lower:]')
registry=https://npm.pkg.github.com
if [ "$module" = host ]; then
  kind=host
  name="@$owner/host"
  tag_prefix=host
else
  kind=remote
  name="@$owner/remote-$module"
  tag_prefix="$module-remote"
fi
version=$(python3 "$root/tools/module_versions.py" --version "$module" "$kind")

work=$(mktemp -d)
cat > "$work/.npmrc" <<EOF
@$owner:registry=$registry
//npm.pkg.github.com/:_authToken=\${NODE_AUTH_TOKEN}
EOF
export NPM_CONFIG_USERCONFIG="$work/.npmrc"
out="${RUNNER_TEMP:-$work}/package-$module"
rm -rf "$out" && mkdir -p "$out"

if npm view "$name@$version" version > /dev/null 2>&1; then
  echo "$name@$version is published: using it"
  (cd "$work" && npm pack -q "$name@$version" > /dev/null)
  tar -xzf "$work"/*.tgz -C "$out"
  # A version published before the deploy rule may hold maps: clean it before any upload.
  bash "$root/cd/web-clean-dist.sh" "$out/package/dist"
else
  echo "publishing $name@$version"
  stage="$out/package"
  mkdir -p "$stage"
  if [ "$kind" = remote ]; then
    (cd "$root" && REMOTE_BASE_URL="/remotes/$module/$version/" \
      pnpm --filter "@getaudits/remote-$module" build)
    cp -r "$root/web/remotes/$module/dist" "$stage/dist"
    cp "$root/web/remotes/$module/remote.json" "$stage/remote.json"
    files='["dist", "remote.json"]'
  else
    built=${2:?the host needs the dist the web job built}
    cp -r "$built" "$stage/dist"
    files='["dist"]'
  fi
  bash "$root/cd/web-clean-dist.sh" "$stage/dist"
  cat > "$stage/package.json" <<EOF
{
  "name": "$name",
  "version": "$version",
  "description": "GetAudits $module $kind, built files",
  "repository": "https://github.com/$GITHUB_REPOSITORY",
  "files": $files,
  "publishConfig": { "registry": "$registry" },
  "gitHead": "$GITHUB_SHA"
}
EOF
  (cd "$stage" && npm publish)
fi
# Every run, so a tag missed after a publish (a failed run) is made on the next one.
bash "$root/cd/tag-release.sh" "$tag_prefix/v$version"
{
  echo "VERSION=$version"
  echo "DIST=$out/package/dist"
} >> "${GITHUB_ENV:-/dev/null}"
echo "files: $name@$version"
