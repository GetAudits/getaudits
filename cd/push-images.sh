#!/usr/bin/env bash
# Builds the service images and pushes them to the dev account's ECR repositories (#458).
#   usage: GETAUDITS_DEV_ACCOUNT=<account id> bash cd/push-images.sh [tag] [service ...]
# The tag defaults to the first 12 characters of the checked-out commit; services default to all.
# 1. Exports short-lived credentials from the profile (default getaudits-dev) and stops unless
#    they belong to GETAUDITS_DEV_ACCOUNT.
# 2. Writes an ECR sign-in to a temporary Docker config (no credential helper involved), with the
#    buildx plugin copied in, and removes it on exit.
# 3. Builds each image without provenance (Lambda refuses image indexes) and pushes it.
# DOCKER overrides the docker binary. Nothing here prints or stores the account id.
set -euo pipefail
: "${GETAUDITS_DEV_ACCOUNT:?set GETAUDITS_DEV_ACCOUNT to the dev account id}"
profile=${GETAUDITS_DEV_PROFILE:-getaudits-dev}
region=${GETAUDITS_DEV_REGION:-ap-southeast-2}
docker=${DOCKER:-docker}
root="$(cd "$(dirname "$0")/.." && pwd)"
tag=${1:-$(git -C "$root" rev-parse HEAD | cut -c1-12)}
shift || true
services=("$@")
[ ${#services[@]} -gt 0 ] || services=(platform forms schedules audits actions reports notifications analytics workflows media copilot joining)

unset AWS_PROFILE AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY AWS_SESSION_TOKEN
eval "$(aws configure export-credentials --profile "$profile" --region "$region" --format env)"
export AWS_REGION=$region AWS_DEFAULT_REGION=$region
account=$(aws sts get-caller-identity --query Account --output text)
[ "$account" = "$GETAUDITS_DEV_ACCOUNT" ] || { echo "credentials are not the dev account: stopping" >&2; exit 1; }
registry="$account.dkr.ecr.$region.amazonaws.com"

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
export DOCKER_CONFIG="$work/docker"
mkdir -p "$DOCKER_CONFIG/cli-plugins"
for plugin in "${HOME:-}/.docker/cli-plugins/docker-buildx" "${HOME:-}/.docker/cli-plugins/docker-buildx.exe" "${USERPROFILE:-}/.docker/cli-plugins/docker-buildx.exe"; do
  [ -f "$plugin" ] && { cp "$plugin" "$DOCKER_CONFIG/cli-plugins/"; break; }
done
auth=$(printf "AWS:%s" "$(aws ecr get-login-password)" | base64 | tr -d '\n')
printf '{"auths":{"%s":{"auth":"%s"}}}' "$registry" "$auth" > "$DOCKER_CONFIG/config.json"

echo "dev account verified ($region), tag $tag"
failed=0
for s in "${services[@]}"; do
  image="$registry/getaudits-dev-$s:$tag"
  if "$docker" build --provenance=false -q --build-arg ADAPTER_IMAGE=public.ecr.aws/awsguru/aws-lambda-adapter:0.9.1 -f "$root/services/$s/Dockerfile" -t "$image" "$root" > /dev/null 2> "$work/$s.log" \
    && "$docker" push -q "$image" > /dev/null 2>> "$work/$s.log"; then
    echo "pushed $s"
  else
    echo "FAILED $s"; tail -5 "$work/$s.log" | sed 's/[0-9]\{12\}\.dkr/<account>.dkr/g'; failed=1
  fi
done
exit $failed
