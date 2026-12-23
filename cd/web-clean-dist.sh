#!/usr/bin/env bash
# Makes a built web folder safe to publish or upload, then proves it (product owner rule,
# 22-12-2026): only minified JavaScript and CSS ship, never TypeScript source.
#   usage: bash cd/web-clean-dist.sh <folder>
# 1. Deletes every source map (*.map): each one holds the original TypeScript in sourcesContent.
#    CI keeps the maps of a build as a private artifact; they are never served.
# 2. Removes sourceMappingURL comments, which builds before this rule (sourcemap: true) left at
#    the end of each file, so a version published earlier is cleaned on its next deploy too.
# 3. Runs check-deploy-files, which fails on any TypeScript, map, map reference or unminified
#    file; a failure stops the publish or upload.
set -euo pipefail
dir=${1:?usage: cd/web-clean-dist.sh <folder>}
root="$(cd "$(dirname "$0")/.." && pwd)"
[ -d "$dir" ] || { echo "web-clean-dist: $dir is not a folder" >&2; exit 2; }

find "$dir" -type f -name '*.map' -delete
find "$dir" -type f \( -name '*.js' -o -name '*.mjs' \) \
  -exec sed -i -E '/^\/\/[#@] sourceMappingURL=[^ ]*$/d' {} +
find "$dir" -type f -name '*.css' \
  -exec sed -i -E 's#/\*[#@] sourceMappingURL=[^*]*\*/##' {} +

node "$root/web/tools/checks/bin/check-deploy-files.mjs" "$dir"
