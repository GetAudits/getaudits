#!/usr/bin/env bash
# Tags the commit being deployed with a release tag named by kind (FR-012-07), for example
# forms-service/v0.2.0, forms-remote/v1.1.0 or host/v0.2.0.
#   usage: bash cd/tag-release.sh <tag>
# Needs GH_TOKEN (contents: write), GITHUB_REPOSITORY and GITHUB_SHA. A tag that already exists
# is left as it is: tags are never moved or deleted (BR-012-03).
set -euo pipefail
tag=${1:?usage: cd/tag-release.sh <tag>}
: "${GH_TOKEN:?}" "${GITHUB_REPOSITORY:?}" "${GITHUB_SHA:?}"
if gh api "repos/$GITHUB_REPOSITORY/git/ref/tags/$tag" > /dev/null 2>&1; then
  echo "tag $tag exists: left as it is"
else
  gh api "repos/$GITHUB_REPOSITORY/git/refs" -f "ref=refs/tags/$tag" -f "sha=$GITHUB_SHA" > /dev/null
  echo "tagged $tag"
fi
