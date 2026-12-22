#!/usr/bin/env bash
# A service's image for its version: published to GitHub Packages once, then copied to ECR (012).
#   usage (in a CI deploy job): bash cd/service-image.sh <service>
# Needs REGISTRY (the ECR registry host), REPOSITORY (the service's ECR repository), GH_TOKEN with
# packages: write and contents: write, GITHUB_REPOSITORY, GITHUB_SHA, and docker signed in to
# ghcr.io and ECR. Writes IMAGE (the ECR image of the version) and VERSION to GITHUB_ENV.
# 1. Reads the version from the service's pyproject.toml (FR-012-01).
# 2. If ghcr.io/<owner>/<service>-service:<version> does not exist, builds it from this commit,
#    pushes it and tags the commit <service>-service/v<version> (FR-012-03, FR-012-07). A version
#    that exists is never rebuilt or overwritten (FR-012-04).
# 3. Copies that image to ECR under the version tag unless ECR has it (Lambda runs images from ECR
#    only, research R2), by pull, tag and push, so ECR gets a single image manifest.
set -euo pipefail
service=${1:?usage: cd/service-image.sh <service>}
: "${REGISTRY:?}" "${REPOSITORY:?}" "${GITHUB_REPOSITORY:?}" "${GITHUB_SHA:?}"
root="$(cd "$(dirname "$0")/.." && pwd)"
owner=$(echo "${GITHUB_REPOSITORY%%/*}" | tr '[:upper:]' '[:lower:]')
version=$(python3 "$root/tools/module_versions.py" --version "$service" service)
package="ghcr.io/$owner/$service-service:$version"
ecr="$REGISTRY/$REPOSITORY:$version"

if docker manifest inspect "$package" > /dev/null 2>&1; then
  echo "$package is published: using it"
  docker pull -q "$package"
else
  echo "publishing $package"
  docker build -f "$root/services/$service/Dockerfile" --provenance=false --sbom=false \
    --label "org.opencontainers.image.revision=$GITHUB_SHA" \
    --label "org.opencontainers.image.source=https://github.com/$GITHUB_REPOSITORY" \
    --label "org.opencontainers.image.version=$version" \
    -t "$package" "$root"
  docker push -q "$package"
fi
# Every run, so a tag missed after a publish (a failed run) is made on the next one.
bash "$root/cd/tag-release.sh" "$service-service/v$version"

if aws ecr describe-images --repository-name "$REPOSITORY" --image-ids "imageTag=$version" \
  > /dev/null 2>&1; then
  echo "ECR has $version"
else
  docker tag "$package" "$ecr"
  docker push -q "$ecr"
fi
{
  echo "VERSION=$version"
  echo "IMAGE=$ecr"
} >> "${GITHUB_ENV:-/dev/null}"
echo "image: $REPOSITORY:$version"
