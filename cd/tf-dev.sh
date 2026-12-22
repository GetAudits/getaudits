#!/usr/bin/env bash
# Terraform for the dev stage, with the product owner's local AWS profile (#456).
#   usage: GETAUDITS_DEV_ACCOUNT=<account id> bash cd/tf-dev.sh plan|apply [extra plan options]
# 1. Exports short-lived credentials from the profile (default getaudits-dev) and stops unless
#    they belong to GETAUDITS_DEV_ACCOUNT, so nothing can land in another account.
# 2. Plans into a saved plan file and lists what it would create, change and delete.
# 3. apply: applies that saved plan only if it deletes or replaces nothing; a plan that deletes
#    anything is for the product owner to apply by hand. One exception (product owner, 22-12-2026,
#    #490): an API Gateway deployment replaced create-before-destroy. A deployment is a snapshot of
#    the API's routes that holds no data, and every change to the routes needs a new one.
# State lives in the S3 bucket getaudits-dev-tfstate-<account>-<region> (013 T7): versioned,
# encrypted, private, with an S3 lock file per run. The first run creates the bucket and moves a
# local terraform.tfstate into it (the local file is kept as terraform.tfstate.migrated).
# The CloudFront API routes are fed back from the state's own api_domains output, so no local
# file is needed for them.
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
export AWS_REGION=$region AWS_DEFAULT_REGION=$region AWS_PAGER=""
account=$(aws sts get-caller-identity --query Account --output text)
[ "$account" = "$GETAUDITS_DEV_ACCOUNT" ] || { echo "credentials are not the dev account: stopping" >&2; exit 1; }
echo "dev account verified ($region)"

bucket="getaudits-dev-tfstate-$account-$region"
if ! aws s3api head-bucket --bucket "$bucket" > /dev/null 2>&1; then
  echo "creating the state bucket"
  aws s3api create-bucket --bucket "$bucket" --create-bucket-configuration "LocationConstraint=$region" > /dev/null
  aws s3api put-public-access-block --bucket "$bucket" --public-access-block-configuration \
    BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true
  aws s3api put-bucket-versioning --bucket "$bucket" --versioning-configuration Status=Enabled
  aws s3api put-bucket-encryption --bucket "$bucket" --server-side-encryption-configuration \
    '{"Rules":[{"ApplyServerSideEncryptionByDefault":{"SSEAlgorithm":"AES256"}}]}'
fi
backend=(-backend-config="bucket=$bucket" -backend-config="key=dev/terraform.tfstate"
  -backend-config="region=$region" -backend-config="encrypt=true" -backend-config="use_lockfile=true")
if [ -s "$dir/terraform.tfstate" ]; then
  echo "moving the local state to S3"
  "$tf" -chdir="$dir" init -input=false -migrate-state -force-copy "${backend[@]}" > /dev/null
  mv "$dir/terraform.tfstate" "$dir/terraform.tfstate.migrated"
else
  "$tf" -chdir="$dir" init -input=false -reconfigure "${backend[@]}" > /dev/null
fi

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
routes="$work/routes.tfvars.json"  # Terraform reads a var file as JSON only by this suffix
domains=$("$tf" -chdir="$dir" output -json api_domains 2> /dev/null || echo '{}')
case "$domains" in "{"*) ;; *) domains='{}' ;; esac
printf '{"api_domains": %s}\n' "$domains" > "$routes"
# Git Bash hands Windows programs a Windows path; elsewhere cygpath is absent and the path stays.
routes_file=$(cygpath -w "$routes" 2> /dev/null || echo "$routes")
"$tf" -chdir="$dir" plan -input=false -out=tfplan -var "region=$region" -var-file="$routes_file" "$@" > /dev/null
"$tf" -chdir="$dir" show -json tfplan > "$dir/tfplan.json"
summary=$("$py" - "$dir/tfplan.json" <<'PY'
import json, sys
plan = json.load(open(sys.argv[1], encoding="utf-8"))
# Replaced, new one first, and allowed: snapshots with no data (see the header).
ALLOWED = {"aws_api_gateway_deployment"}
count = {"create": 0, "update": 0, "delete": 0}
deletes, allowed = [], []
for change in plan.get("resource_changes", []):
    actions = change["change"]["actions"]
    for action in ("create", "update"):
        if action in actions:
            count[action] += 1
    if "delete" not in actions:
        continue
    if actions == ["create", "delete"] and change["type"] in ALLOWED:
        allowed.append(change["address"])
    else:
        count["delete"] += 1
        deletes.append(change["address"])
print(f"create {count['create']}, change {count['update']}, delete {count['delete']}")
for address in deletes:
    print(f"  deletes or replaces {address}")
for address in allowed:
    print(f"  replaces {address} (new one first; allowed)")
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
