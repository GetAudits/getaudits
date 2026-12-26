#!/usr/bin/env bash
# After a deploy or a rollback: the site, the remotes list and every service's health check
# answer 200 through CloudFront. Health checks need no sign-in and touch no database.
#   usage: cd/smoke.sh <site url, for example https://d123.cloudfront.net>
set -euo pipefail
site=${1:?usage: cd/smoke.sh <site url>}
site=${site%/}
services="platform forms schedules audits actions reports notifications analytics workflows media copilot joining"
tries=${SMOKE_TRIES:-10}
wait_s=${SMOKE_WAIT:-3}
fail=0

check() {
  local path=$1 got=""
  for _ in $(seq 1 "$tries"); do
    got=$(curl -s -o /dev/null -w '%{http_code}' --max-time 15 "$site$path" || true)
    [ "$got" = 200 ] && { echo "ok   $path"; return; }
    sleep "$wait_s"
  done
  echo "FAIL $path answered $got"
  fail=1
}

check /
check /remotes.json
for s in $services; do check "/api/$s/health"; done
[ "$fail" = 0 ] || { echo "::error::smoke check failed"; exit 1; }
