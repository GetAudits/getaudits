#!/usr/bin/env bash
# Roll a service or a remote back to a version (FR-012-08). Run by the Rollback workflow.
#   usage: bash cd/rollback-version.sh service <name> [version]
#          bash cd/rollback-version.sh remote <name> [version]
# Empty version: the one before the current (a service: the image pushed before the one running;
# a remote: the one before it in remotes-history.json).
# A service needs REPOSITORY and REGISTRY (ECR), and docker signed in to ghcr.io and ECR: a version
# that ECR no longer holds is copied from ghcr.io/<owner>/<name>-service:<version> first, then
# cd/rollback.sh moves every function but the migration one (migrations are not reverted).
# A remote needs BUCKET, NODE_AUTH_TOKEN and the manifest tool built: a version folder missing from
# the bucket is unpacked from @<owner>/remote-<name>@<version> and uploaded first, then
# remotes.json points at the version.
# Nothing is deleted, republished or retagged.
set -euo pipefail
kind=${1:?usage: cd/rollback-version.sh service|remote <name> [version]}
name=${2:?usage: cd/rollback-version.sh service|remote <name> [version]}
version=${3:-}
root="$(cd "$(dirname "$0")/.." && pwd)"
owner=$(echo "${GITHUB_REPOSITORY:-GetAudits/getaudits}" | cut -d/ -f1 | tr '[:upper:]' '[:lower:]')

case "$kind" in
  service)
    : "${REPOSITORY:?}"
    if [ -n "$version" ] && ! aws ecr describe-images --repository-name "$REPOSITORY" \
      --image-ids "imageTag=$version" > /dev/null 2>&1; then
      : "${REGISTRY:?}"
      package="ghcr.io/$owner/$name-service:$version"
      echo "ECR has no $version: copying $package"
      docker pull -q "$package"
      docker tag "$package" "$REGISTRY/$REPOSITORY:$version"
      docker push -q "$REGISTRY/$REPOSITORY:$version"
    fi
    bash "$root/cd/rollback.sh" "$REPOSITORY" "$version"
    ;;
  remote)
    : "${BUCKET:?}"
    manifest=(node "$root/web/tools/manifest/bin/manifest.mjs")
    if [ -n "$version" ] && ! aws s3 ls "s3://$BUCKET/remotes/$name/$version/mf-manifest.json" \
      > /dev/null 2>&1; then
      : "${NODE_AUTH_TOKEN:?}"
      work=$(mktemp -d)
      cat > "$work/.npmrc" <<EOF
@$owner:registry=https://npm.pkg.github.com
//npm.pkg.github.com/:_authToken=\${NODE_AUTH_TOKEN}
EOF
      echo "the bucket has no $name $version: unpacking @$owner/remote-$name@$version"
      (cd "$work" && NPM_CONFIG_USERCONFIG="$work/.npmrc" npm pack -q "@$owner/remote-$name@$version" > /dev/null)
      tar -xzf "$work"/*.tgz -C "$work"
      bash "$root/cd/web-clean-dist.sh" "$work/package/dist"
      aws s3 sync "$work/package/dist" "s3://$BUCKET/remotes/$name/$version/" \
        --cache-control "public, max-age=31536000, immutable"
    fi
    if [ -n "$version" ]; then
      "${manifest[@]}" rollback "$name" "$version" --store "s3://$BUCKET"
    else
      "${manifest[@]}" rollback "$name" --store "s3://$BUCKET"
    fi
    ;;
  *)
    echo "kind must be service or remote" >&2
    exit 2
    ;;
esac
