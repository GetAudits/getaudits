#!/usr/bin/env bash
# Terraform for the dev stage, with the product owner's local AWS profile (#456).
#   usage: GETAUDITS_DEV_ACCOUNT=<account id> bash cd/tf-dev.sh plan|apply [extra plan options]
# 1. Exports short-lived credentials from the profile (default getaudits-dev) and stops unless
#    they belong to GETAUDITS_DEV_ACCOUNT, so nothing can land in another account.
# 2. Plans into a saved plan file and lists what it would create, change and delete.
# 3. apply: applies that saved plan only if it deletes or replaces nothing; a plan that deletes
#    anything is for the product owner to apply by hand.
# The account id comes from the environment and is never printed or written to the repository.
set -euo pipefail
mode=${1:?usage: cd/tf-dev.sh plan|apply [extra plan options]}
shift
case "$mode" in plan | apply) ;; *) echo "mode must be plan or apply" >&2; exit 2 ;; esac
: "${GETAUDITS_DEV_ACCOUNT:?set GETAUDITS_DEV_ACCOUNT to the dev account id}"
profile=${GETAUDITS_DEV_PROFILE:-getaudits-dev}
region=${GETAUDITS_DEV_REGION:-ap-southeast-2}
dir="$(cd "$(dirname "$0")/.." && pwd)/deploy/terraform/dev"
tf=${TERRAFORM:-terraform}
py=${PYTHON:-python3}

unset AWS_PROFILE AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY AWS_SESSION_TOKEN
eval "$(aws configure export-credentials --profile "$profile" --region "$region" --format env)"
export AWS_REGION=$region AWS_DEFAULT_REGION=$region
account=$(aws sts get-caller-identity --query Account --output text)
[ "$account" = "$GETAUDITS_DEV_ACCOUNT" ] || { echo "credentials are not the dev account: stopping" >&2; exit 1; }
echo "dev account verified ($region)"

"$tf" -chdir="$dir" init -input=false > /dev/null
"$tf" -chdir="$dir" plan -input=false -out=tfplan -var "region=$region" "$@" > /dev/null
"$tf" -chdir="$dir" show -json tfplan > "$dir/tfplan.json"
summary=$("$py" - "$dir/tfplan.json" <<'PY'
import json, sys
plan = json.load(open(sys.argv[1], encoding="utf-8"))
count = {"create": 0, "update": 0, "delete": 0}
deletes = []
for change in plan.get("resource_changes", []):
    actions = change["change"]["actions"]
    for action in ("create", "update", "delete"):
        if action in actions:
            count[action] += 1
    if "delete" in actions:
        deletes.append(change["address"])
print(f"create {count['create']}, change {count['update']}, delete {count['delete']}")
for address in deletes:
    print(f"  deletes or replaces {address}")
PY
)
rm -f "$dir/tfplan.json"
echo "$summary"
[ "$mode" = plan ] && exit 0
if ! grep -q ", delete 0$" <<< "$(head -1 <<< "$summary")"; then
  echo "the plan deletes or replaces resources: not applied (product owner applies it by hand)" >&2
  exit 1
fi
"$tf" -chdir="$dir" apply -input=false tfplan
