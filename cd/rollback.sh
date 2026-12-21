#!/usr/bin/env bash
# Roll one service's Lambda functions back to an older image in its ECR repository.
#   usage: cd/rollback.sh <ecr repository> [image tag]
#   tag empty: the image pushed just before the one the functions run now
#   tag set:   that image (deploys tag images with the first 12 characters of the commit)
# Every image function of the stage that runs this repository's image moves, the public API
# functions included. The migration function is left alone: migrations are not reverted.
# Needs STAGE (default dev) and AWS credentials; uses only lambda get/list/update and ecr describe.
set -euo pipefail
repository=${1:?usage: cd/rollback.sh <ecr repository> [image tag]}
tag=${2:-}
stage=${STAGE:-dev}

functions=$(aws lambda list-functions \
  --query "Functions[?PackageType=='Image' && starts_with(FunctionName, 'getaudits-${stage}-')].FunctionName" \
  --output text)
targets=()
current=""
base=""
for fn in $functions; do
  case "$fn" in *-migrate) continue ;; esac
  uri=$(aws lambda get-function --function-name "$fn" --query Code.ImageUri --output text)
  name=${uri#*/}
  name=${name%%[:@]*}
  [ "$name" = "$repository" ] || continue
  targets+=("$fn")
  base=${uri%%[:@]*}
  this=${uri##*:}
  if [ -n "$current" ] && [ "$current" != "$this" ]; then
    echo "::warning::$fn runs $this, others run $current"
  fi
  current=$this
done
[ ${#targets[@]} -gt 0 ] || { echo "::error::no function runs an image from $repository"; exit 1; }

if [ -z "$tag" ]; then
  # Tagged images, oldest first; take the one pushed just before the current tag.
  tags=$(aws ecr describe-images --repository-name "$repository" --filter tagStatus=TAGGED \
    --query 'sort_by(imageDetails, &imagePushedAt)[].imageTags[0]' --output text)
  previous=""
  for t in $tags; do
    [ "$t" = "$current" ] && break
    previous=$t
  done
  [ -n "$previous" ] || { echo "::error::no image older than $current in $repository"; exit 1; }
  tag=$previous
else
  aws ecr describe-images --repository-name "$repository" --image-ids "imageTag=$tag" > /dev/null \
    || { echo "::error::image $repository:$tag does not exist"; exit 1; }
fi

echo "rolling ${targets[*]} from $current to $tag"
for fn in "${targets[@]}"; do
  aws lambda update-function-code --function-name "$fn" --image-uri "$base:$tag" > /dev/null
  aws lambda wait function-updated --function-name "$fn"
  echo "$fn now runs $tag"
done
